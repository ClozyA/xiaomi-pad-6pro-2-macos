"""Exercise the liuqin PAN, AUX, DP link and external scanout on a simulated bus."""
import os
from pathlib import Path
import subprocess
import tempfile

package = Path(__file__).resolve().parents[1] / "package"
with tempfile.TemporaryDirectory() as folder:
    binary = Path(folder) / ("dp.exe" if os.name == "nt" else "dp")
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-O2", "-I", package, package / "tests/liuqin_dp_host.cpp", "-o", binary], check=True)
    subprocess.run([binary], check=True, timeout=30)
