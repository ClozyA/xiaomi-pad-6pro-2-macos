"""Import verified UniXNU artifacts from a trusted local build, never its writable tree."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def copy_private(source, destination):
    # cp -c uses clonefile on APFS. A different volume can require a regular copy.
    if sys.platform == "darwin":
        result = subprocess.run(["/bin/cp", "-c", source, destination],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode == 0:
            return
        destination.unlink(missing_ok=True)
    shutil.copyfile(source, destination)


def restore(root, artifact, metadata, field, inputs, label):
    """Called only after UniXNU has computed its native cache key and missed locally."""
    donor = os.environ.get("LIUQIN_CACHE_TREE")
    if not donor:
        return False
    try:
        donor = Path(donor).resolve(strict=True)
        if donor == root:
            return False
        binary = donor / artifact.relative_to(root)
        record = donor / metadata.relative_to(root)
        for path in (binary, record):
            if path.resolve(strict=True) != path or not path.is_file():
                raise ValueError("unsafe cache path")
        saved = json.loads(record.read_text(encoding="utf-8"))
        if not isinstance(saved, dict) or saved.get(field) != inputs:
            raise ValueError("inputs changed")
        # Hash the private copy, so a concurrent rebuild of the donor cannot
        # change the file between validation and use. Never copy its build paths.
        if artifact.parent.resolve() != artifact.parent:
            raise ValueError("unsafe destination path")
        artifact.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=artifact.parent, prefix=".import-") as scratch:
            local = Path(scratch) / artifact.name
            copy_private(binary, local)
            with local.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if saved.get("sha256") != digest:
                raise ValueError("SHA-256 mismatch")
            info = Path(scratch) / metadata.name
            info.write_text(json.dumps({field: inputs, "sha256": digest}, indent=2) + "\n")
            os.replace(local, artifact)
            os.replace(info, metadata)
    except (OSError, ValueError) as error:
        reason = type(error).__name__ if isinstance(error, (OSError, json.JSONDecodeError)) else str(error)
        print(f"cache miss: {label} ({reason}), building locally", flush=True)
        return False
    print(f"cache hit: {label} (inputs and SHA-256 verified)", flush=True)
    return True
