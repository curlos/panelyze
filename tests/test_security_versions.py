import PIL
import requests
from packaging.version import Version


# Pillow and requests come from requirements-overrides.txt, installed after requirements.txt (mangadex-downloader and moviepy ask for older ones). This fails when that step was missed, e.g. a venv set up before spec 71: run
#   pip install --no-deps -r requirements-overrides.txt
def test_pillow_has_its_security_fixes():
    # Pillow 11.1.0 had over 100 known security problems (10 critical): a booby-trapped image could crash the app or worse.
    assert Version(PIL.__version__) >= Version("13.0.0")


def test_requests_has_its_security_fixes():
    assert Version(requests.__version__) >= Version("2.34.2")
