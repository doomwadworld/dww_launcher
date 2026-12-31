"""Demo submissions: matching an idgames entry in the spreadsheet, and building the files."""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from dww_launcher.sheets import SHEETS, SheetData, SheetDef

COMMENT_LIMIT = 4500
YOUTUBE_LIMIT = 5000

OVER_LIMIT_WARNING = (
    f"Over {COMMENT_LIMIT} characters. YouTube video descriptions are limited to "
    f"{YOUTUBE_LIMIT} characters, so your comments may be hosted outside of YouTube."
)
BRACKET_WARNING = "YouTube does not allow angle brackets (< or >) in video descriptions."

_DEATHMATCH_RE = re.compile(r"levels/doom2?/deathmatch/")


# ---------------------------------------------------------------- matching


@dataclass
class Entry:
    """One spreadsheet entry: all rows for one idgames upload (one row per WAD in the zip)."""

    sheet: SheetDef
    rows: list[dict[str, str]]

    @property
    def zip_name(self) -> str:
        return self.rows[0].get("zip file name", "")

    @property
    def entry_id(self) -> str:
        return self.rows[0].get("id", "")

    @property
    def played_by(self) -> list[str]:
        return list(dict.fromkeys(r["played by"] for r in self.rows if r.get("played by")))

    @property
    def wad_files(self) -> list[str]:
        return [r["WAD file name"] for r in self.rows if r.get("WAD file name")]

    def describe(self) -> str:
        parts = [self.zip_name]
        if self.wad_files:
            wads = ", ".join(self.wad_files[:3]) + (", …" if len(self.wad_files) > 3 else "")
            parts.append(f"({wads})")
        parts.append(f"- {self.sheet.title}")
        if self.entry_id:
            parts.append(f"ID {self.entry_id}")
        if self.rows[0].get("maps"):
            parts.append(f"- {self.rows[0]['maps']} map(s)")
        return " ".join(parts)


@dataclass
class Lookup:
    entries: list[Entry] = field(default_factory=list)
    message: str = ""  # explanation when there is no single match
    blocked: bool = False  # submission not allowed for this entry

    @property
    def entry(self) -> Entry | None:
        return self.entries[0] if len(self.entries) == 1 else None

    @property
    def warnings(self) -> list[str]:
        warnings = []
        if self.entry and self.entry.played_by:
            warnings.append("Already played by " + ", ".join(self.entry.played_by) + ".")
        return warnings


def idgames_path(text: str) -> str:
    """Normalise a Doomworld URL or idgames path to e.g. ``levels/doom2/Ports/a-c/foo``."""
    t = text.strip()
    if "://" in t:
        t = re.split(r"[?#]", t, maxsplit=1)[0]
    if t.lower().startswith("idgames://"):
        t = t[len("idgames://"):]
    if "/idgames/" in t:
        t = t.split("/idgames/", 1)[1]
    t = t.strip().strip("/")
    if t.lower().endswith(".zip"):
        t = t[:-4]
    return t


def _group(sheet: SheetDef, rows: list[dict[str, str]], key) -> list[Entry]:
    groups: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        groups.setdefault(key(r), []).append(r)
    return [Entry(sheet, g) for g in groups.values()]


def _find_by_id(entry_id: str, data: SheetData) -> list[Entry]:
    entries = []
    for key in ("doom2_wads", "doom2_ports"):
        rows = [r for r in data.get(key, []) if r.get("id") == entry_id]
        if rows:
            entries.append(Entry(SHEETS[key], rows))
    return entries


def _find_by_path(path: str, sheet: SheetDef, data: SheetData) -> list[Entry]:
    rows = data.get(sheet.key, [])
    if sheet.link_column:  # Doom 1 tabs: compare the full idgames path
        wanted = path.lower()
        matches = [r for r in rows if idgames_path(r.get(sheet.link_column, "")).lower() == wanted]
        return _group(sheet, matches, lambda r: idgames_path(r[sheet.link_column]).lower())
    # Doom 2 tabs have no URLs: compare the zip name (last path component)
    name = path.rsplit("/", 1)[-1].lower()
    matches = [r for r in rows if r.get("zip file name", "").lower() == name]
    return _group(sheet, matches, lambda r: r.get("id", ""))


def lookup(text: str, data: SheetData) -> Lookup:
    """Find the spreadsheet entry for a spreadsheet ID, Doomworld URL or idgames path."""
    text = text.strip()
    if not text:
        return Lookup()

    if text.isdigit():
        if not any(data.get(k) for k in ("doom2_wads", "doom2_ports")):
            return Lookup(message="Spreadsheet data hasn't been downloaded yet.")
        entries = _find_by_id(text, data)
        if not entries:
            return Lookup(message=f"No entry with ID {text} in the DOOM 2 WAD or Ports lists.")
        return Lookup(entries=entries)

    path = idgames_path(text)
    if "/" not in path:
        return Lookup(message="Enter a spreadsheet ID (DOOM 2 only), a Doomworld URL or an idgames path.")
    if _DEATHMATCH_RE.search(path):
        return Lookup(message="Deathmatch maps can't be submitted.", blocked=True)

    segments = path.split("/")
    if "Themes" in path:
        candidates = [SHEETS["doom2_ports"]]
    else:
        game = "doom2" if "doom2" in segments else "doom" if "doom" in segments else None
        if game is None:
            return Lookup(message="Couldn't tell from the path whether this is Doom or Doom II.")
        kind = "ports" if "Ports" in path else "wads"
        candidates = [s for s in SHEETS.values() if s.game == game and s.kind == kind]

    missing = [s.title for s in candidates if s.key not in data]
    if missing:
        return Lookup(message=f"Spreadsheet data hasn't been downloaded yet ({', '.join(missing)}).")

    entries = [e for s in candidates for e in _find_by_path(path, s, data)]
    if not entries:
        where = " / ".join(s.title for s in candidates)
        return Lookup(message=f"No match found in the {where}.")
    if len(entries) > 1:
        ids = ", ".join(e.entry_id or e.zip_name for e in entries)
        return Lookup(entries=entries,
                      message=f"{len(entries)} entries match this name (IDs {ids}). "
                              "Enter the spreadsheet ID instead.")
    return Lookup(entries=entries)


# ------------------------------------------------------------ text checks


def text_warnings(text: str, combined_length: int) -> list[str]:
    warnings = []
    if combined_length > COMMENT_LIMIT:
        warnings.append(OVER_LIMIT_WARNING)
    if "<" in text or ">" in text:
        warnings.append(BRACKET_WARNING)
    return warnings


# ----------------------------------------------------------------- output


def identifier_line(text: str, result: Lookup) -> str:
    """Spreadsheet ID and/or idgames path for the submission, e.g. ``12493 | levels/doom2/v-z/foo``.

    The ID comes from the matched entry (DOOM 2 lists only); the path from what the user
    entered, or from the matched DOOM 1 entry's link. ``N/A`` if neither is known.
    """
    text = text.strip()
    entry = result.entry
    parts = []
    if entry and entry.entry_id:
        parts.append(entry.entry_id)
    elif text.isdigit():
        parts.append(text)
    if text and not text.isdigit():
        parts.append(idgames_path(text))
    elif entry and entry.sheet.link_column and entry.rows[0].get(entry.sheet.link_column):
        parts.append(idgames_path(entry.rows[0][entry.sheet.link_column]))
    return " | ".join(parts) or "N/A"


def submission_text(identifier: str, hall: str | None, why: str, comments: str, notes: str = "") -> str:
    """The submission text file. Each section starts with a label:

        Entry: <spreadsheet ID and/or idgames path>
        HoF/HoS: <HoF, HoS or N/A>
        Why: <reason>            (only if given)
        Comments: <comments>     (only if given)
        DWW Notes: <notes>       (only if given; not for the video description)
    """
    parts = [f"Entry: {identifier or 'N/A'}", f"HoF/HoS: {hall or 'N/A'}"]
    for label, text in (("Why", why), ("Comments", comments), ("DWW Notes", notes)):
        if text.strip():
            parts.append(f"{label}: {text.strip()}")
    return "\n".join(parts) + "\n"


def ensure_suffix(name: str, suffix: str) -> str:
    return name if name.lower().endswith(suffix) else name + suffix


# What can go into a submission zip, by file extension (matched case-insensitively).
SUBMISSION_KINDS = {
    ".lmp": "demo",
    ".txt": "text",
    ".wad": "wad", ".pwd": "wad", ".pk3": "wad",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".gif": "image", ".bmp": "image", ".webp": "image",
}
KIND_LABELS = {"demo": "Demo", "text": "Text", "wad": "WAD", "image": "Thumbnail"}
SINGLE_KINDS = {"text": "text file", "image": "image (thumbnail)"}  # at most one of each


def submission_kind(path: str | Path) -> str | None:
    """``demo``, ``text``, ``wad`` or ``image``; None for files that can't be submitted."""
    return SUBMISSION_KINDS.get(Path(path).suffix.lower())


def submission_refusal(existing: list[str | Path], path: str | Path) -> str | None:
    """Why ``path`` can't join the files already in the submission, or None if it can."""
    path = Path(path)
    kind = submission_kind(path)
    if kind is None:
        return (f"{path.name}: only demo (.lmp), text (.txt), WAD (.wad, .pk3) and image "
                "(.png, .jpg, .gif, .bmp, .webp) files can be submitted")
    if path.is_dir() or not path.exists():
        return f"{path.name}: file not found"
    if any(Path(p) == path for p in existing):
        return f"{path.name} is already in the list"
    if any(Path(p).name.lower() == path.name.lower() for p in existing):
        return f"{path.name}: a file with the same name is already in the list"
    if kind in SINGLE_KINDS and any(submission_kind(p) == kind for p in existing):
        return f"{path.name}: only one {SINGLE_KINDS[kind]} can be included; remove the other one first"
    return None


def create_submission_zip(files: list[str | Path], out_path: str | Path) -> Path:
    """Zip the submission files (at least one demo; at most one text file and one image)."""
    paths = [Path(p) for p in files]
    kinds = [submission_kind(p) for p in paths]
    if "demo" not in kinds:
        raise ValueError("Add at least one demo (.lmp) file")
    for p, kind in zip(paths, kinds):
        if kind is None:
            raise ValueError(f"{p.name} can't be submitted (not a demo, text, WAD or image file)")
        if not p.is_file():
            raise FileNotFoundError(p)
    for kind, label in SINGLE_KINDS.items():
        if kinds.count(kind) > 1:
            raise ValueError(f"Only one {label} can be included")
    names = [p.name.lower() for p in paths]
    if len(set(names)) != len(names):
        raise ValueError("Two of the files to be zipped have the same name")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            zf.write(p, p.name)
    return out_path
