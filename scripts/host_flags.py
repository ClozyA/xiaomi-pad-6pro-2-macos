"""Keep sanitizer coverage on Unix. Windows MinGW lacks these runtimes."""
import os

ASAN = [] if os.name == "nt" else ["-fsanitize=address,undefined"]
UBSAN = [] if os.name == "nt" else ["-fsanitize=undefined"]
