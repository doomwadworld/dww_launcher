"""Persistent settings stored as JSON in the OS-appropriate config directory."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir

APP_NAME = "dww_launcher"


def config_path() -> Path:
    return Path(user_config_dir(APP_NAME, appauthor=False)) / "settings.json"


def default_demo_dir() -> str:
    return str(Path(user_data_dir(APP_NAME, appauthor=False)) / "demos")


@dataclass
class Settings:
    ports: list[str] = field(default_factory=list)
    iwads: list[str] = field(default_factory=list)
    demo_dir: str = field(default_factory=default_demo_dir)
    last_port: str = ""
    last_iwad: str = ""
    last_pwads: list[str] = field(default_factory=list)
    last_extra_args: str = ""
    auto_sequence: bool = True
    keep_latest_attempt: bool = False
    txt_dir: str = ""  # folder for the submission text file
    txt_dir_same_as_demo: bool = True
    file_browser_dir: str = ""
    file_browser_visible: bool = False
    file_browser_width: int = 640  # panel width in pixels
    file_browser_floating: bool = False  # detached into its own window
    file_browser_float_geometry: list = field(default_factory=list)  # [x, y, width, height]
    mod_maps_only: bool = False  # map list shows only levels from the loaded mods
    ignore_demo_file_warning: bool = False  # don't warn when a demo's recorded files aren't loaded
    log_visible: bool = True  # View → Console Log
    remember_window: bool = True  # View → Remember Window Size & Position
    window_geometry: list = field(default_factory=list)  # [x, y, width, height, maximized] (width without the docked browser)
    remember_layout: bool = True  # View → Remember Layout
    layout_state: dict = field(default_factory=dict)  # main window divider positions (hex)
    file_browser_state: dict = field(default_factory=dict)  # splitter positions, column widths
    map_layers: dict = field(default_factory=dict)  # map preview toggles: things/keys/weapons/secrets
    auto_download: bool | None = None  # None = never asked
    sheets_downloaded_at: str = ""  # ISO timestamp (UTC) of the last successful download
    check_updates: bool = True  # Options → Check for Updates Automatically
    updates_checked_at: str = ""  # ISO timestamp (UTC) of the last successful update check
    skipped_version: str = ""  # a release the user chose to skip
    gangsta_unlocked: bool = False
    gangsta_mode: bool = False

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or config_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: Path | None = None) -> None:
        path = path or config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
