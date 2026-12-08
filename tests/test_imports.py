import ast
import os
import warnings

from panelyze import default_settings, download_from_mangadex, magi

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Folders that aren't Panelyze's own code (the venvs, the copied Magi code, builds, downloads, and the output folders .gitignore lists).
SKIPPED_FOLDERS = {
    "magi_model",
    "test-chapter-cache",
    "dist",
    "build",
    "build-assets",
    "node_modules",
    "__pycache__",
    "outputs",
    "testing-output",
    "storage",
}


def test_the_modules_in_the_panelyze_folder_are_imported_from_it():
    # The app's modules and "gui_classes" are in "panelyze/" (spec 14), so "import magi" or "from gui_classes import Nord" would fail, but only when that line runs (often inside a function), and Pyright doesn't catch it (it also looks next to the importing file). Code from before the move (another worktree's) can bring one back.
    panelyze_folder = os.path.join(REPO_DIR, "panelyze")
    modules = {
        name[:-3] if name.endswith(".py") else name
        for name in os.listdir(panelyze_folder)
        if (name.endswith(".py") or os.path.isdir(os.path.join(panelyze_folder, name)))
        and name not in ("__init__.py", "__pycache__")
    }
    old_imports = []
    for folder, subfolders, files in os.walk(REPO_DIR):
        subfolders[:] = [
            name
            for name in subfolders
            if not name.startswith((".", "venv")) and name not in SKIPPED_FOLDERS
        ]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            # Only reading the code: its own warnings (like an old "\m" in a docstring) aren't this test's.
            with open(path, encoding="utf-8") as file, warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(file.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names = [node.module or ""]
                else:
                    continue
                if any(name.split(".")[0] in modules for name in names):
                    old_imports.append(
                        f"{os.path.relpath(path, REPO_DIR)}:{node.lineno}"
                    )
    assert not old_imports, f"Import these from panelyze: {old_imports}"


def test_the_code_finds_the_folders_next_to_it():
    # The repo's folder, one up from "panelyze/": the per-worktree output folder ("get_dev_output_folder" looks for ".git" there), assets and the help pictures. No other fast test loads Magi from "magi_model/", or checks the files run on their own from source (the MangaDex downloader, and gui.py's splash with its picture).
    assert default_settings.CODE_FOLDER == REPO_DIR
    assert os.path.isfile(
        os.path.join(magi.MAGI_MODEL_DIRECTORY, "modelling_magiv2.py")
    )
    assert os.path.isfile(download_from_mangadex.get_mangadex_downloader_command()[1])
    assert os.path.isfile(os.path.join(REPO_DIR, "panelyze", "source_splash.py"))
    assert os.path.isfile(os.path.join(REPO_DIR, "assets", "splash.png"))
