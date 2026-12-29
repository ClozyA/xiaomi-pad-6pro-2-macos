"""Compile the production USB role policy and UCSI state machine against a mock PPM."""
import os
from pathlib import Path
import subprocess
import tempfile

driver = Path(__file__).resolve().parents[1] / "drivers/QcomDwc3"
with tempfile.TemporaryDirectory() as folder:
    binary = Path(folder) / ("ucsi.exe" if os.name == "nt" else "ucsi")
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", driver, driver / "tests/ucsi_host.cpp", "-o", binary], check=True)
    subprocess.run([binary], check=True)
