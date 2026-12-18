"""
PyInstaller's own hook for transformers (from pyinstaller-hooks-contrib), with one change: transformers is collected as plain .py files, loaded from them. transformers 4.57 lists the folder its "__init__.py" is in to find its models, which fails when its code is in PyInstaller's archive ("cannot find the path ...\transformers\models\__init__.pyc"). Used by build_windows_app.ps1 and build_mac_app.sh.
"""

import os

import _pyinstaller_hooks_contrib

contrib_hook = os.path.join(
    os.path.dirname(_pyinstaller_hooks_contrib.__file__),
    "stdhooks",
    "hook-transformers.py",
)
with open(contrib_hook, encoding="utf-8") as hook_file:
    exec(hook_file.read())

module_collection_mode = "py"
