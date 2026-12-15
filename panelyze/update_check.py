"""
Asks GitHub for Panelyze's newest published release when the app opens, so it can say when a newer version is out (the bar under the tabs, see NewVersionBar.py).

GitHub's "latest release" leaves out drafts and pre-releases, and needs no account: up to 60 requests an hour from one computer, far more than one per launch.
"""

import requests
from packaging.version import Version

LATEST_RELEASE_URL = "https://api.github.com/repos/curlos/panelyze/releases/latest"
# Long enough for a slow connection; it runs in the background, so the app never waits for it.
TIMEOUT_SECONDS = 5


def get_newer_version(current_version):
    """
    The newest release's version (e.g. "0.1.1", from its tag "v0.1.1") and its page on GitHub, when it's newer than "current_version". None when it isn't, and when GitHub can't be reached or answers something unexpected (only a line in the log).
    """
    try:
        response = requests.get(
            LATEST_RELEASE_URL,
            timeout=TIMEOUT_SECONDS,
            headers={"Accept": "application/vnd.github+json"},
        )
        response.raise_for_status()
        release = response.json()
        latest_version = release["tag_name"].removeprefix("v")
        # As versions, not text: 0.10.0 is newer than 0.9.0.
        if Version(latest_version) > Version(current_version):
            return latest_version, release["html_url"]
    # Anything at all (e.g. a missing certificate file is an OSError, not a requests error): it's only a check in the background.
    except Exception as error:
        print(f"Couldn't check for a new version of Panelyze: {error}")
    return None
