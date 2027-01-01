# DWW Launcher

**DOOM WAD World Launcher** is a cross-platform (Windows, macOS, Linux) GUI for launching
classic Doom engine games with any source port, IWAD and set of mods, and for recording,
playing back and packaging demos.

> Status: early prototype.

![DWW Launcher: the Game tab with a source port, IWAD and mods set up for demo recording, and the file browser previewing a map from the selected mod](docs/screenshot.png)

<sub>Shown with [Freedoom](https://freedoom.github.io/) as the IWAD; the mod is built from Freedoom maps.</sub>

## Features (prototype)

- Keep a list of source ports and IWADs. macOS `.app` bundles are supported.
- IWAD detection: Doom, Ultimate Doom, Doom II, Final Doom (TNT/Plutonia), Freedoom.
- Mod list with drag-and-drop and load ordering. It shows how many levels each WAD contains and
  the folder it's in. Right-click a mod to show it in the file browser, open its folder in the
  system file manager, copy its path or remove it.
  `.deh`/`.bex` files go to `-deh`, everything else to `-file`.
- Map picker built from the IWAD and mods (tick **Mod maps only** to list just the mods' levels). Maps a mod replaces or adds are labelled, and adding
  a mod selects its first level.
- Skill, `-complevel` (0-4, 9, 11, 21), `-fast` / `-respawn` / `-nomonsters` / `-tas` / `-dsdademo`,
  and free-form extra arguments.
- **Complevel 0 auto-selection:** with a Doom 1 IWAD, adding a mod whose file date falls between
  1993-12-10 and 1994-09-01 (the Doom v1.2 era) selects complevel 0 and says why.
- A live command-line preview you can copy.
- **Demo recording** with automatic names:
  - No mod with levels: `<iwad>-<map>` (e.g. `doom2-map07`).
  - Mod with levels: `<mod>` (e.g. `onemap`).
  - Multi-level mod with numbering on: `<mod>_<N>` (e.g. `zzsketch_3`), where N is one past the
    highest number already in the demo folder.
  - Type your own name to override; **Auto** goes back to the generated name.
- **Delete unsuccessful attempts:** after the game exits, keep only the newest
  `<name>-NNNNN.lmp` attempt file and rename it to `<name>.lmp`.
- **Demo playback** with `-playdemo` or `-timedemo`, plus optional `-skipsec <seconds>`. Before a
  demo plays, the launcher reads the files it was recorded with from its footer (written by
  DSDA-Doom, PrBoom+ and other modern ports) and warns if any aren't loaded, listing them. The
  warning offers **Play anyway** / **Cancel**, plus **Never ask again** and **Ignore for this
  session**; **Options → Ignore Missing Demo Files Warning** switches it off or back on.
- Source port output is shown in the launcher. Settings are saved between sessions.
- **Profiles** (toolbar): save every setting (except auto-download) as a named profile and load it
  back later: port, IWAD, mods, map, skill, complevel, flags, extra args, demo options and
  folders. Profiles are JSON files in a `profiles` folder inside the config directory.
- **View** (toolbar):
  - Show or hide the **Console Log** under the tabs (Ctrl+L) and the **File Browser** (Ctrl+B).
    Both are remembered.
  - **Remember Window Size & Position** (on by default): the window reopens where and how big it
    was when you closed it (maximized too), as does the detached file browser. If that spot is no
    longer on a screen, it opens on the current one. On Wayland only the size is restored:
    Wayland doesn't let programs know or choose where their windows go, so the desktop places it
    (on KDE Plasma, a Window Rule can remember the position).
  - **Remember Layout** (on by default): keeps the positions of every movable divider (console
    log, Demo Submission columns and boxes, the file browser's width, its table/tabs and map
    panes, the pop-out map window's list) and the file table's column widths.
  - **Reset Window Size & Position** and **Reset Layout** put these back to their defaults.
- **Options → Open Config Folder** opens the folder with the settings file, profiles and
  spreadsheet data in your file manager.
- **About** (toolbar): version and links to the YouTube channel, Discord and GitHub.
- Press **Ctrl+C** in the terminal you started it from to quit (settings are saved).

### File browser

**File Browser ▸** on the right of the toolbar (or **Ctrl+B**) slides out a panel on the right;
the button then reads **◂ File Browser** and slides it back in.
**⧉ Detach** moves it into a window of its own (**⇤ Attach** puts it back); it reopens the way
you left it.

- **File table** of files and folders. Columns: type, number of levels (or a demo's starting map
  and skill), game or IWAD, demo length, size and date. Click a heading to sort.
- **Filters ▾** (under the table, on the left) picks which files are listed, like the map preview's Things
  filter: tick or untick a category (WADs, PK3s, Demos, DeHackEd patches, Text files, Images,
  Other files), or expand it to switch single extensions (e.g. `.pwd`, `.txt`) on or off. Counts
  show how many of each are in the folder, hidden ones included. **Show all**, **Hide all** and
  **Defaults** (everything except Other files) are at the top. Folders are always shown; the
  status line says how many files the filter hides, and the choice is remembered.
  - Text files are `.txt`, `.md`, `.nfo`, `.diz`, `.cfg`, `.ini` and `.log`; images are `.png`,
    `.jpg`, `.jpeg`, `.gif`, `.bmp` and `.webp`. Extensions are matched in any letter case.
  - Showing a hidden file from elsewhere in the launcher (e.g. **Show in File Browser**) switches
    its extension back on.
- **Double-click:** a PWAD/PK3/DEH is added to the mods list, an IWAD becomes the IWAD, a demo is
  played with the current settings, and a folder is opened. On the Demo Submission tab, files that
  can be submitted (demos, WADs, text files, images) are added to the files to zip instead. Right-click for the same actions on
  several files at once, plus Copy Path and **Add to Submission Zip** (demos and WADs).
- **Drag** files from the table onto the mods list (WADs, PK3s and DeHackEd files are taken) or the
  files to zip on the Demo Submission tab (the zip rules apply), or out to other programs.
- **Details tab:** file properties (size, dates, permissions) plus Doom details:
  - WADs: type, game, lumps, levels, map formats, sprite/flat/patch/music/sound counts, and
    notable lumps such as DEHACKED, UMAPINFO, MAPINFO, DECORATE and ZSCRIPT.
  - Level totals for WADs and PK3s with maps: things, monsters on UV, secrets, linedefs,
    sidedefs, vertices and sectors across all maps, plus the largest map.
  - Demos: format (vanilla, longtics, Boom, MBF, MBF21, DSDA-Doom), starting map, skill,
    players, length, flags, and, when the port wrote one, the port and command line used.
  - Text files: line and character counts. Images: format and dimensions.
- **Contents tab** shows text files (and DeHackEd patches) in a fixed-width font, with optional
  line wrapping, and images scaled to fit (small images are enlarged in whole steps so pixel art
  stays sharp). Selecting a text file or image switches to it. Text is read as UTF-8, or as the DOS
  character set (code page 437) used by many old Doom text files; only the first 1 MB is shown.
  With **Other files** ticked, other files that look like text are shown too.
- **Maps tab** (WADs and PK3s with levels): an automap-style preview with exits highlighted, and
  statistics: things, monsters on UV, secrets, exit and secret-exit lines, keys, weapons, player
  starts, line/side/vertex/sector counts and map size. Doom, Hexen and UDMF maps are supported.
  For files with several levels, a list of maps (with titles from UMAPINFO/MAPINFO) sits above
  the statistics.
  - **Zoom** with the scroll wheel (around the cursor), **pan** by dragging with the left button,
    **double-click** or **Fit** to see the whole map. When zoomed in, **middle-click** starts
    autoscroll: move away from the marker to scroll that way, faster the further you go. Click
    again, or release after holding, to stop.
  - **Things ▾** opens a filter with every thing category (monsters, player starts, keys,
    weapons, ammo, health, armor, power-ups, obstacles, decorations, teleport destinations,
    other). Each category expands to the thing types on the current map, with their sprites and
    counts, and every category and type can be switched on or off. Settings carry over to other
    maps; **Defaults** restores the starting set. Things shown are those present on
    Ultra-Violence in single player; keys are always included.
  - **Key doors** draws doors and switches that need a key in that key's colour (Doom, Boom
    generalised, Hexen-format and UDMF locks).
  - **Secrets** fills secret sectors in purple; **Exits** highlights exit lines (orange) and
    secret exit lines (violet).
  - The in-map legend lists the exits. **Click it** to glide to the exit line, which is briefly
    outlined; with several exits, click again for the next one.
  - **Sprites:** things are drawn with their own pictures, read from your IWAD (the selected
    one first, then your other IWADs for anything missing) and from the WAD being previewed, so
    custom sprites show up too. Nothing is bundled with the launcher. Every icon sits on a
    translucent tile in its category's colour so it stands out from the map; monsters and player
    starts appear as face close-ups. Without an IWAD, coloured shapes are used instead.
  - **Hover** over a thing to highlight it and see a tooltip with its name, category and type
    number, the skill levels it appears on, ambush/multiplayer-only flags, its position and
    which way it faces. Things stacked on the same spot are listed together.
  - **⧉ Pop out** opens the preview in its own resizable window, with its own list of the file's
    maps (kept in step with the panel). While it's open the panel shows a note instead of a
    second copy of the map; closing the window brings the docked preview back.
- The panel remembers its width, internal layout, column widths and layer toggles.

### Demo Submission tab

- **Entry lookup:** enter a spreadsheet ID (DOOM 2 lists only), a Doomworld URL or an idgames path.
  The launcher finds the matching row in the DWW spreadsheet:
  - Paths containing `Ports` are looked up in the Ports lists, paths containing `Themes` in the
    DOOM 2 Ports list, and everything else in the WAD lists. `doom` or `doom2` in the path picks the game.
  - Deathmatch paths (`levels/doom/deathmatch/`, `levels/doom2/deathmatch/`) can't be submitted.
  - Warnings for entries that have already been played and for paths with no match.
  - DOOM 1 entries are matched on their full Doomworld link. DOOM 2 entries are matched on the zip
    name, because the DOOM 2 tabs have no URLs in their CSV export. If a zip name matches more than
    one entry, you're asked for the spreadsheet ID instead.
- **Hall of Fame/Shame:** HoF / HoS checkboxes (mutually exclusive) and a "Why?" box. Required if
  either box is checked.
- **Comments** box. Both boxes share one `[characters]/4500` counter and warn about YouTube's
  5000-character description limit and its ban on angle brackets.
- **Notes for DWW:** notes for the channel owner. They go into the text file but not the video
  description, so they don't count towards the limit.
The tab has two columns: the entry, Hall of Fame/Shame, Comments and Notes for DWW on the left,
and the text file and the files to zip on the right.

- **Create Text File** needs something written in Why?, Comments or Notes for DWW. It writes `[zip file name].txt` to the text file folder, which can follow
  the demo folder or be set separately, and adds it to the files to zip (replacing any other text
  file there). Each section starts with a label:

  ```
  Entry: 12493 | levels/doom2/v-z/zzsketch
  HoF/HoS: HoF
  Why: Great use of the sketch theme.
  Comments: UV max, no saves.
  DWW Notes: Please credit me as Andy.
  ```

  The Why, Comments and DWW Notes lines appear only when filled in.
- **Files to Zip:** the files that go into the submission. Add them with **Add Files…** (the file
  picker shows all files by default), by dropping them on the list, or from the file browser's
  right-click menu. Allowed: demos (`.lmp`), WADs (`.wad`, `.pwd`, `.pk3`), one text file (`.txt`)
  and one image for a custom YouTube thumbnail (`.png`, `.jpg`, `.gif`, `.bmp`, `.webp`). Other
  files, a second text file or image, and duplicate file names are refused with a note under the
  list. WADs only need to be included if the mod needs files it doesn't contain itself (e.g.
  custom textures or sounds from another release).
- **Create Zip File…** asks where to save the zip (named after the entry, or the demos) and zips
  the listed files. It needs at least one demo in the list.
- **Submit → Go to Discord** opens the DWW Discord server (the same link as in About).

### Spreadsheet data

- The four DWW spreadsheet tabs (DOOM 1/2 WAD and Ports lists) are downloaded as CSV from Google
  Sheets' "Publish to web" links. No account or API key is needed.
- Files are cached in a `sheets` folder inside the config directory, so lookups also work offline.
- **Options → Auto-Download Spreadsheet Data:** download on startup, at most once every 12 hours.
  You're asked about this on first launch.
- **Options → Re-download Spreadsheet Data Now** for a manual refresh.

## Downloads

Standalone builds (no Python needed) are produced by GitHub Actions for:

| Platform | File | How to run |
|---|---|---|
| Windows 10/11 (x64) | `dww-launcher-<version>-windows-x64.zip` | Extract, run `dww-launcher.exe` |
| macOS 11+ (Apple Silicon) | `dww-launcher-<version>-macos-arm64.zip` | Extract, open `DWW Launcher.app` |
| Linux (x86_64, glibc 2.35+) | `dww-launcher-<version>-linux-x86_64.tar.gz` | Extract, run `dww-launcher/dww-launcher` |

- Tagged versions are on the [Releases](../../releases) page. Builds of every push are attached to
  the workflow runs on the [Actions](../../actions) tab.
- The builds are not code-signed yet. Windows SmartScreen may warn ("More info → Run anyway").
  macOS will refuse to open the app the first time: right-click it and choose **Open**, or allow
  it in **System Settings → Privacy & Security**.
- On Linux, Qt needs `libxcb-cursor0` (Debian/Ubuntu: `sudo apt install libxcb-cursor0`), which
  some distributions don't install by default.

### Making a release

1. Bump `__version__` in `src/dww_launcher/__init__.py` and commit.
2. Tag and push: `git tag v0.3.0 && git push origin v0.3.0`.
   The tag must match `__version__`, or the build fails.

### Building locally

```bash
pip install . pyinstaller
pyinstaller packaging/dww-launcher.spec
```

The result is in `dist/`. Run it with `--smoke-test` to check that it starts.

## Running from source

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m dww_launcher           # or: dww-launcher
```

## Tests

```bash
pytest
```

The GUI tests run headless (`QT_QPA_PLATFORM=offscreen`) and use a fake source port and a local HTTP server.

## Project layout

```
src/dww_launcher/
  app.py              entry point
  wad.py              WAD reader: IWAD/PWAD, lump list, maps, game detection
  command.py          LaunchOptions -> source port command line
  demo.py             demo naming, sequence numbers, attempt cleanup
  sheets.py           spreadsheet tab definitions, CSV cache, 12-hour refresh check
  sheet_download.py   background CSV download (Qt networking)
  submission.py       spreadsheet lookup, comment checks, submission text/zip
  config.py           persistent settings (JSON in the OS config dir)
  icons.py            application icon (resources/)
  desktop.py          starting other programs with a clean environment (file manager, browser)
  profiles.py         named configuration profiles
  lmp.py              demo (.lmp) parsing: formats, length, port footer
  mapdata.py          map geometry and statistics (Doom/Hexen/UDMF)
  sprites.py          Doom picture decoding and thing sprites from the user's WADs
  fileinfo.py         file summaries and properties for the file browser
  ui/file_browser.py  the file browser panel
  ui/map_view.py      interactive map preview (zoom, pan, layers, pop-out window)
  ui/main_window.py   the main window
packaging/            PyInstaller spec and entry point
scripts/make_icons.py regenerates the icon files from resources/icon_source.png
.github/workflows/    CI: tests on all platforms, builds executables, publishes releases
docs/                 README screenshot
tests/                test suite (tests/data/demos: real demo files, see its README)
```
