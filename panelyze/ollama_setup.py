"""
Starts Ollama when it's installed but closed, and installs it when it isn't, so Translate's free translators work without leaving Panelyze (spec 01, steps 43 and 44).

Installing does what Ollama's own install scripts do (https://ollama.com/install.ps1 and https://ollama.com/install.sh, read on 2026-11-30): download Ollama's installer from ollama.com, check it's signed by Ollama, and run it quietly. On Windows it installs for this user only (no administrator), into %LOCALAPPDATA%\\Programs\\Ollama, and starts at login from then on. On a Mac, Ollama.app goes into Applications. It's only done after the user says yes (Translate asks; in Storage and "Manage Ollama models" it's their "Install Ollama" button).
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

from panelyze.ollama_gpu import (
    OLLAMA_FOLDER,
    TRAY_APP,
    close_tray_app,
    get_ollama_environment,
    is_ollama_answering,
    open_tray_app,
    restart_ollama,
    wait_for_ollama,
)
from panelyze.utils import DownloadCancelled, check_free_space, download_file

INSTALLER_URLS = {
    "win32": "https://ollama.com/download/OllamaSetup.exe",
    "darwin": "https://ollama.com/download/Ollama-darwin.zip",
}
# The downloads' sizes on 2026-11-30 (Ollama 0.40.19), said before installing and checked against the free space.
INSTALLER_SIZES = {"win32": 1_953_925_384, "darwin": 232_385_746}
MAC_APP_FOLDERS = ["/Applications", os.path.expanduser("~/Applications")]
# Homebrew's "ollama" command: an app opened from the Finder doesn't have these on its PATH.
MAC_COMMANDS = ["/opt/homebrew/bin/ollama", "/usr/local/bin/ollama"]
# How long Ollama gets to answer after it's opened, and after it's installed (its first start takes longer).
START_SECONDS = 30
INSTALLED_START_SECONDS = 120
# How long the installer may take (it usually takes under a minute).
INSTALLER_SECONDS = 600


def can_install():
    # Windows and Macs: Ollama's installers. Elsewhere (Linux), people install it themselves.
    return sys.platform in INSTALLER_URLS


def find_ollama_app():
    """
    Where Ollama is installed (its Windows tray app, or Ollama.app on a Mac), or None.
    """
    if sys.platform == "win32":
        # Its usual folder, or the folder of an "ollama" command installed elsewhere.
        command = shutil.which("ollama")
        for folder in [OLLAMA_FOLDER] + ([os.path.dirname(command)] if command else []):
            app = os.path.join(folder, TRAY_APP)
            if os.path.exists(app):
                return app
        return None
    if sys.platform == "darwin":
        for folder in MAC_APP_FOLDERS:
            app = os.path.join(folder, "Ollama.app")
            if os.path.isdir(app):
                return app
    return None


def find_ollama_command():
    # Ollama installed some other way (another folder, Homebrew, a service): its "ollama" command.
    found = shutil.which("ollama")
    if not found and sys.platform == "darwin":
        found = next(
            (command for command in MAC_COMMANDS if os.path.exists(command)), None
        )
    return found


def is_ollama_installed():
    """
    Whether Ollama is on this computer, its app or only its command: Panelyze never offers to install it again over one.
    """
    return bool(find_ollama_app() or find_ollama_command())


def find_ollama_uninstaller():
    """
    Ollama's own uninstaller (Windows, from Ollama's installer), or None (a Mac, or an Ollama installed some other way).
    """
    if sys.platform != "win32":
        return None
    app = find_ollama_app()
    uninstaller = app and os.path.join(os.path.dirname(app), "unins000.exe")
    return uninstaller if uninstaller and os.path.exists(uninstaller) else None


def open_ollama_uninstaller():
    """
    Opens Ollama's uninstaller (Storage's Uninstall button). It asks first, and whether to remove the downloaded models too (ticked by default; its quiet mode would always keep them). It isn't waited for: it hands over to a copy of itself and quits at once.
    """
    uninstaller = find_ollama_uninstaller()
    if not uninstaller:
        raise RuntimeError("Ollama's uninstaller wasn't found.")
    subprocess.Popen([uninstaller])


def open_ollama(app):
    if sys.platform == "win32":
        open_tray_app(folder=os.path.dirname(app))
    else:
        # "hidden": in the menu bar only, as Ollama's own install script opens it. Not tried on a Mac yet.
        subprocess.run(
            ["open", "-a", app, "--args", "hidden"],
            env=get_ollama_environment(),
            check=False,
        )


def wait_or_cancel(seconds, is_cancelled):
    """
    Whether Ollama answers within "seconds". Cancel stops the wait with "DownloadCancelled".
    """
    if wait_for_ollama(seconds, is_cancelled):
        return True
    if is_cancelled():
        raise DownloadCancelled("Stopped.")
    return False


def start_ollama(report=print, is_cancelled=lambda: False):
    """
    Whether Ollama answers, after opening it if it's installed but closed.
    """
    if is_ollama_answering():
        return True
    app = find_ollama_app()
    if not app:
        return False
    report("Starting Ollama...")
    open_ollama(app)
    if wait_or_cancel(START_SECONDS, is_cancelled):
        return True
    # Its tray app can be running without its server answering (seen on Windows, 2026-12-06: opening it again does nothing then). Closed with everything it started and opened again, once, so nobody has to quit it from the tray by hand.
    if sys.platform != "win32":
        return False
    report("Ollama didn't answer. Restarting it...")
    # From where it was found; waited for here, so Cancel stops the wait.
    restart_ollama(wait_seconds=0, folder=os.path.dirname(app))
    return wait_or_cancel(START_SECONDS, is_cancelled)


def get_reinstall_question():
    from panelyze.gui_classes.ProgressPanel import format_size

    return f"Ollama is installed, but it won't start, even after restarting it (an update of its own may have broken it). Panelyze can download it again from ollama.com ({format_size(INSTALLER_SIZES[sys.platform])}) and install it over the broken one. Your downloaded models are kept."


def get_install_question():
    from panelyze.gui_classes.ProgressPanel import format_size

    return f"Ollama isn't installed. Panelyze can download it from ollama.com ({format_size(INSTALLER_SIZES[sys.platform])}) and install it for you. It runs the free translators on this computer."


def is_signed_by_ollama(path):
    """
    Whether the downloaded installer (Windows) or app (Mac) is really Ollama's: a valid signature from Ollama Inc., checked the way Ollama's install script checks it.
    """
    if sys.platform == "win32":
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "$s = Get-AuthenticodeSignature -LiteralPath $env:PANELYZE_FILE; "
                "$s.Status; $s.SignerCertificate.Subject",
            ],
            env={**os.environ, "PANELYZE_FILE": path},
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,  # pyright: ignore[reportAttributeAccessIssue]
        )
        status, _, subject = result.stdout.strip().partition("\n")
        # The organization exactly ("O=Not Ollama Inc." doesn't count).
        return status.strip() == "Valid" and bool(
            re.search(r"(^|, )O=Ollama Inc\.(,|$)", subject.strip())
        )
    # Mac (not tried on a Mac yet): the app's signature is whole, and from Ollama's Apple developer account.
    verified = subprocess.run(
        ["codesign", "--verify", "--deep", "--strict", path], capture_output=True
    )
    details = subprocess.run(
        ["codesign", "-dv", "--verbose=2", path], capture_output=True, text=True
    )
    # Ollama's team ID isn't published (its install script doesn't check the signature), so the certificate's name is checked exactly: "Ollama Inc.", with its team ID in brackets, if any. Not checked against a real Ollama.app yet.
    return verified.returncode == 0 and bool(
        re.search(
            r"^Authority=Developer ID Application: Ollama Inc\.( \(\w+\))?$",
            details.stderr,
            re.MULTILINE,
        )
    )


def install_ollama(is_cancelled=lambda: False, report=print):
    """
    Download Ollama's installer, check it's Ollama's, install it and wait for Ollama to answer. Cancel ("is_cancelled") stops the download with "DownloadCancelled"; the download is always deleted afterwards.
    """
    size = INSTALLER_SIZES[sys.platform]
    folder = tempfile.mkdtemp(prefix="panelyze-ollama-")
    try:
        # The download, and about as much again for what's installed.
        check_free_space(folder, 2 * size, "Ollama")
        download = os.path.join(folder, os.path.basename(INSTALLER_URLS[sys.platform]))
        download_file(INSTALLER_URLS[sys.platform], download, "Ollama", is_cancelled)
        if sys.platform == "win32":
            if not is_signed_by_ollama(download):
                raise RuntimeError(
                    "The downloaded Ollama installer isn't signed by Ollama, so it wasn't run. Install Ollama from https://ollama.com yourself."
                )
            report("Installing Ollama...")
            run_windows_installer(download)
        else:
            report("Installing Ollama...")
            # "ditto" keeps the app's signature intact, which "unzip" may not.
            subprocess.run(["ditto", "-x", "-k", download, folder], check=True)
            app = os.path.join(folder, "Ollama.app")
            if not is_signed_by_ollama(app):
                raise RuntimeError(
                    "The downloaded Ollama app isn't signed by Ollama, so it wasn't installed. Install Ollama from https://ollama.com yourself."
                )
            install_mac_app(app)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    # The Windows installer starts Ollama itself. The Mac app is opened here. Its first start can take a while.
    if sys.platform != "win32" and not is_ollama_answering():
        app = find_ollama_app()
        if app:
            open_ollama(app)
    if not wait_or_cancel(INSTALLED_START_SECONDS, is_cancelled):
        raise RuntimeError(
            "Ollama was installed, but it didn't start. Open Ollama, then try again."
        )
    report("Ollama is installed and running.")


def run_windows_installer(installer):
    """
    Run Ollama's Windows installer quietly and wait for it (not for the Ollama it starts). Its app then starts hidden, as Ollama's install script makes it ("upgraded"). The marker is removed again if the installer fails.
    """
    marker = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Ollama", "upgraded")
    os.makedirs(os.path.dirname(marker), exist_ok=True)
    open(marker, "w").close()
    try:
        finished = subprocess.run(
            [installer, "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"],
            # Panelyze's API keys and GPU choice stay out of the Ollama it starts. Run outside Panelyze's folder too: the Ollama it starts keeps running in it (see "open_tray_app").
            env=get_ollama_environment(),
            cwd=os.path.dirname(installer),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=INSTALLER_SECONDS,
        )
    except subprocess.TimeoutExpired:
        os.remove(marker)
        raise RuntimeError(
            "Ollama's installer didn't finish in 10 minutes. Install Ollama from https://ollama.com yourself."
        ) from None
    except BaseException:
        os.remove(marker)
        raise
    if finished.returncode != 0:
        os.remove(marker)
        raise RuntimeError(
            f"Ollama's installer stopped with code {finished.returncode}. Install Ollama from https://ollama.com yourself."
        )


def install_mac_app(app):
    """
    Move Ollama.app into Applications (or ~/Applications when Applications can't be written to without an administrator).
    """
    for folder in MAC_APP_FOLDERS:
        try:
            os.makedirs(folder, exist_ok=True)
            shutil.move(app, os.path.join(folder, "Ollama.app"))
            return
        except OSError:
            continue
    raise RuntimeError(
        "Ollama couldn't be put in Applications. Install Ollama from https://ollama.com yourself."
    )


def make_sure_ollama_runs(ask, report=print, is_cancelled=lambda: False):
    """
    Before Ollama is used: whether it answers, after starting it if it's installed but closed (and restarting it once if it doesn't answer), or installing it if it isn't, or again if it won't start (only when "ask" with the question returns True). False leaves the usual "Ollama isn't running" message to the caller.
    """
    if start_ollama(report, is_cancelled):
        return True
    if not can_install():
        return False
    # The usual Windows install that won't start even after a restart: installed again over it (seen 2026-12-06: Ollama's own update left an "ollama.exe" that crashes at once). Not on a Mac (not tried there), nor an Ollama installed some other way (only its "ollama" command is found).
    app = find_ollama_app()
    if app:
        # Only the usual install: the installer puts it there, not over one in another folder.
        if sys.platform != "win32" or os.path.normcase(
            os.path.dirname(app)
        ) != os.path.normcase(OLLAMA_FOLDER):
            return False
        question = get_reinstall_question()
    elif is_ollama_installed():
        return False
    else:
        question = get_install_question()
    if not ask(question):
        return False
    if app:
        # The broken one still running would keep its files in use.
        close_tray_app()
    install_ollama(is_cancelled, report)
    return True
