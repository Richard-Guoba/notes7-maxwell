"""Preload the rootless OpenGL runtime required by the Linux Gmsh wheel."""

from __future__ import annotations

import ctypes
from pathlib import Path
import sys


_RUNTIME_LIBRARY_DIRECTORY = (
    Path(sys.prefix) / ".runtime" / "usr" / "lib" / "x86_64-linux-gnu"
)
for _library_name in ("libOpenGL.so.0", "libGLU.so.1"):
    _library_path = _RUNTIME_LIBRARY_DIRECTORY / _library_name
    if _library_path.is_file():
        ctypes.CDLL(str(_library_path), mode=ctypes.RTLD_GLOBAL)
