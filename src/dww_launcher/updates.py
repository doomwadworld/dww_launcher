"""Check GitHub for a newer release of the launcher."""

from __future__ import annotations

import json
import re

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from dww_launcher import __version__

REPO = "doomwadworld/dww_launcher"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases"
TIMEOUT_MS = 30_000


def parse_version(text: str) -> tuple[int, ...] | None:
    """'v0.3.0' / '0.3' -> (0, 3, 0) / (0, 3). None if it doesn't start with a version number."""
    match = re.match(r"\s*v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(p) for p in match.group(1).split(".")) if match else None


def is_newer(candidate: str, current: str = __version__) -> bool:
    new, old = parse_version(candidate), parse_version(current)
    if new is None or old is None:
        return False
    length = max(len(new), len(old))
    return new + (0,) * (length - len(new)) > old + (0,) * (length - len(old))


class UpdateChecker(QObject):
    """Ask GitHub for the latest release; emit ``finished(info)``.

    ``info`` has ``version`` (the release's tag), ``url`` (its page), ``notes`` and ``error``
    (empty on success).
    """

    finished = Signal(dict)

    def __init__(self, url: str = LATEST_RELEASE_API, parent=None):
        super().__init__(parent)
        self.url = url
        self._manager = QNetworkAccessManager(self)
        self._reply: QNetworkReply | None = None

    @property
    def running(self) -> bool:
        return self._reply is not None

    def start(self) -> None:
        if self.running:
            return
        request = QNetworkRequest(QUrl(self.url))
        request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, f"DWW-Launcher/{__version__}")
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(TIMEOUT_MS)
        self._reply = reply = self._manager.get(request)
        reply.finished.connect(lambda: self._on_reply(reply))

    def _on_reply(self, reply: QNetworkReply) -> None:
        self._reply = None
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.finished.emit({"version": "", "url": "", "notes": "", "error": reply.errorString()})
            return
        self.finished.emit(parse_release(bytes(reply.readAll())))


def parse_release(data: bytes) -> dict:
    try:
        release = json.loads(data.decode("utf-8"))
        version = str(release["tag_name"])
    except (UnicodeDecodeError, ValueError, KeyError, TypeError):
        return {"version": "", "url": "", "notes": "", "error": "Unexpected reply from GitHub"}
    return {"version": version, "url": str(release.get("html_url") or RELEASES_URL),
            "notes": str(release.get("body") or ""), "error": ""}
