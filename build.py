"""Build the UE8 native library from the included sources."""
import os
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    Path("build").mkdir(exist_ok=True)
    target = "build/ue8.dll" if sys.platform == "win32" else "build/libue8.so"
    flags = ["-static"] if sys.platform == "win32" else ["-fPIC", "-pthread"]
    subprocess.run([os.environ.get("CXX", "g++"), "-fopenmp", "-O3", "-fno-math-errno", "-ffp-contract=off", "-std=gnu++17",
                    "-shared", *flags, "-Ivendor", "joint.cc", "vendor/unpack.cc",
                    "-o", target], check=True)
    print("Built", target)
