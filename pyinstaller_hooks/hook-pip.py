"""
pip is collected as plain .py files, loaded from them. "Use my GPU" runs the bundled pip (see gpu_detection.py), and pip's distlib reads files next to its own code, which it can't do when the code is in PyInstaller's archive ("Unable to locate finder for 'pip._vendor.distlib'"). Used by build_windows_app.ps1.
"""

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("pip")
module_collection_mode = "py"
