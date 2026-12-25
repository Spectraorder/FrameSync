"""Provides libmpv-2.dll when running from source.

The DLL itself is over GitHub's 100 MB file limit, so the repository carries the upstream archive in
vendor/ and the DLL is unpacked into lib/ the first time it is needed.
"""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DLL = ROOT / "lib" / "libmpv-2.dll"


def ensure() -> Path:
    """Path of lib/libmpv-2.dll, unpacking it from vendor/ if it is not there yet."""
    if DLL.exists():
        return DLL
    archive = next((ROOT / "vendor").glob("mpv-dev-x86_64-*.7z"), None)
    if archive is None:
        raise FileNotFoundError(f"{DLL} is missing and there is no mpv archive in {ROOT / 'vendor'}")
    DLL.parent.mkdir(exist_ok=True)
    # Windows' own tar reads .7z; other tools named tar on PATH may not
    tar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
    try:
        subprocess.run([str(tar), "-xf", str(archive), DLL.name], cwd=DLL.parent, check=True)
    except subprocess.CalledProcessError:
        DLL.unlink(missing_ok=True)  # never leave a half-written DLL behind
        raise
    return DLL
