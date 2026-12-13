import contextlib
import hashlib
import os
import zipfile

import pytest

from panelyze import waifu2x

PROGRAM = b"the tested waifu2x"


def make_waifu2x_zip(path, program=PROGRAM):
    folder = f"waifu2x-ncnn-vulkan-{waifu2x.WAIFU2X_VERSION}-windows"
    with zipfile.ZipFile(path, "w") as waifu2x_zip:
        waifu2x_zip.writestr(f"{folder}/waifu2x-ncnn-vulkan.exe", program)
        waifu2x_zip.writestr(f"{folder}/README.md", "readme")
    return path


@pytest.fixture
def fake_download(tmp_path, monkeypatch):
    """
    "download_missing_waifu2x" on Windows, with the zip from "tmp_path/waifu2x.zip" instead of GitHub, and the tested program's fingerprint being PROGRAM's.
    """
    installed_folder = str(tmp_path / "Panelyze" / "waifu2x")
    monkeypatch.setattr(waifu2x, "DOWNLOADED_WAIFU2X_FOLDER", installed_folder)
    monkeypatch.setattr(waifu2x.sys, "platform", "win32")
    monkeypatch.setattr(waifu2x, "check_free_space", lambda *args: None)
    monkeypatch.setattr(
        waifu2x,
        "WAIFU2X_FINGERPRINTS",
        {"windows": {"waifu2x-ncnn-vulkan.exe": hashlib.sha256(PROGRAM).hexdigest()}},
    )
    monkeypatch.setattr(
        waifu2x,
        "get_waifu2x_path",
        lambda: (
            os.path.join(installed_folder, "waifu2x-ncnn-vulkan.exe")
            if os.path.isdir(installed_folder)
            else None
        ),
    )

    @contextlib.contextmanager
    def open_zip(url):
        with zipfile.ZipFile(tmp_path / "waifu2x.zip") as waifu2x_zip:
            yield waifu2x_zip

    monkeypatch.setattr(waifu2x, "open_remote_zip", open_zip)
    return installed_folder


def test_the_tested_waifu2x_is_used(tmp_path, fake_download):
    make_waifu2x_zip(tmp_path / "waifu2x.zip")

    path = waifu2x.download_missing_waifu2x(report=lambda text: None)

    assert path == os.path.join(fake_download, "waifu2x-ncnn-vulkan.exe")
    assert os.path.isfile(path)


def test_a_swapped_waifu2x_is_refused_and_deleted(tmp_path, fake_download):
    make_waifu2x_zip(tmp_path / "waifu2x.zip", program=b"something else")

    with pytest.raises(RuntimeError, match="isn't the one Panelyze was tested with"):
        waifu2x.download_missing_waifu2x(report=lambda text: None)

    # Neither in place nor left in the ".tmp" folder.
    assert not os.path.exists(fake_download)
    assert not os.path.exists(f"{fake_download}.tmp")


def test_an_added_library_is_refused(tmp_path, fake_download):
    # The tested program, with a library it would load from its own folder.
    make_waifu2x_zip(tmp_path / "waifu2x.zip")
    with zipfile.ZipFile(tmp_path / "waifu2x.zip", "a") as waifu2x_zip:
        folder = f"waifu2x-ncnn-vulkan-{waifu2x.WAIFU2X_VERSION}-windows"
        waifu2x_zip.writestr(f"{folder}/vulkan-1.dll", b"not tested")
        waifu2x_zip.writestr(f"{folder}/models-cunet/model.bin", b"a model")

    with pytest.raises(RuntimeError, match="isn't the one Panelyze was tested with"):
        waifu2x.download_missing_waifu2x(report=lambda text: None)

    assert not os.path.exists(fake_download)


def test_a_missing_program_file_is_refused(tmp_path):
    with pytest.raises(RuntimeError):
        waifu2x.check_waifu2x_files(str(tmp_path), system="windows")


def test_linux_is_not_checked(tmp_path):
    waifu2x.check_waifu2x_files(str(tmp_path), system="linux")


def test_every_system_with_a_download_has_fingerprints():
    # Changing WAIFU2X_VERSION needs the new zips' fingerprints too.
    for system in ("windows", "macos"):
        fingerprints = waifu2x.WAIFU2X_FINGERPRINTS[system]
        assert fingerprints
        assert all(len(value) == 64 for value in fingerprints.values())
