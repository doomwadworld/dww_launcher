import json

import pytest

from dww_launcher.updates import is_newer, parse_release, parse_version


@pytest.mark.parametrize("text, expected", [
    ("v0.3.0", (0, 3, 0)), ("0.3", (0, 3)), ("v1.10.2-beta", (1, 10, 2)), ("", None), ("latest", None)])
def test_parse_version(text, expected):
    assert parse_version(text) == expected


@pytest.mark.parametrize("candidate, current, newer", [
    ("v0.3.1", "0.3.0", True), ("v0.10.0", "0.9.9", True), ("v1.0", "0.9.9", True),
    ("v0.3.0", "0.3.0", False), ("v0.3", "0.3.0", False), ("v0.2.9", "0.3.0", False), ("junk", "0.3.0", False)])
def test_is_newer(candidate, current, newer):
    assert is_newer(candidate, current) is newer


def test_parse_release():
    info = parse_release(json.dumps({"tag_name": "v9.0.0", "html_url": "https://x/r", "body": "notes"}).encode())
    assert info == {"version": "v9.0.0", "url": "https://x/r", "notes": "notes", "error": ""}
    assert parse_release(b"not json")["error"]
    assert parse_release(b"{}")["error"]
