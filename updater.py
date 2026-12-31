"""Is there a newer SMSBridge release on GitHub?"""
import json
import urllib.request

from version import GITHUB_REPO, __version__

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"


def _parts(tag: str) -> tuple:
    try:
        return tuple(int(x) for x in tag.lstrip("v").split("."))
    except ValueError:
        return (0,)


def check_for_update() -> tuple[bool, str, str]:
    """(update available, latest version, download page). Raises on network errors."""
    request = urllib.request.Request(API_URL, headers={"User-Agent": "SMSBridge-updater"})
    with urllib.request.urlopen(request, timeout=8) as response:
        tag = json.loads(response.read().decode()).get("tag_name", "")
    return _parts(tag) > _parts(__version__), tag.lstrip("v"), RELEASES_URL
