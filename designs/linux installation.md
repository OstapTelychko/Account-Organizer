
# Implementation Plan: Linux Installation Script

This document describes how Linux users install Account Organizer without root (menu entry, launcher, repair, uninstall) and how the README documents it. It follows the structure of `designs/investments.md`.

## 1. Concept

Windows: Inno Setup (`windows_setup_inno_setup.iss`) packs `dist/main` into `Account_Organizer_windows_setup.exe` (per-user: `PrivilegesRequired=lowest`, `{autopf}` = `%LOCALAPPDATA%\Programs`). The `.exe` is used **only for the first install**; every later version comes from the app's own updater (`windows_update.zip`).

Linux gets the same model:

1. The user downloads `Account_Organizer_linux_setup.zip` from the GitHub release (the same asset that exists today).
2. The zip now also contains `install.sh` (see 4.1).
3. The user extracts it and runs `bash install.sh`. The script copies the app to `~/.local/share/account-organizer`, adds a menu entry and a launcher, and can uninstall them.

**The script is a thin integration layer.** It does not download, verify hashes, pick versions, migrate databases or replace files of a running app. All of that stays in the Python updater (`AppManagement/AppUpdate/`) which keeps updating the installed app exactly as today (see 5).

Everything is per-user: nothing needs root and nothing is written outside `$HOME`.

---

## 2. Why the Install Location Is Not a Free Choice (verified)

The app derives every path from where its own files are (`project_configuration.py`: `APP_DIRECTORY` = folder of the module, `ROOT_DIRECTORY` = its parent when the path contains `_internal`) and keeps **user data inside the install folder**:

| Path | Content |
| --- | --- |
| `<root>/main` | executable |
| `<root>/_internal/` | libraries, `Images`, `alembic`, `app version.txt` **and** `Accounts.sqlite`, `User_configuration.toml`, `App Hashes/` |
| `<root>/DB Backups`, `Logs`, `Cache` | backups, logs, cache |
| `<root>/Temp Update`, `Previous Version` | created by the updater |

Experiments with the built `dist/main` copied to `/tmp` and started headless (`QT_QPA_PLATFORM=offscreen timeout 15 ./main`):

| Experiment | Result |
| --- | --- |
| Writable folder with spaces in the path | starts, waits on "Add account"; `Cache`, `DB Backups`, `Logs` appear next to `main`, `Accounts.sqlite`, `User_configuration.toml`, `App Hashes` in `_internal` |
| Same copy after `chmod -R a-w` (what a root-owned `/opt` or `/usr/lib` looks like) | exit code 1: `PermissionError: [Errno 13] Permission denied: '/tmp/ao-exp/readonly/Logs'` from `AppObjects/logger.py`, raised during import, before any window |
| Writable install launched through a symlink from another directory (cwd `/`) | all data is still created in the real install folder, nothing next to the symlink or in `/` |
| X11 window class (`xprop`) | `WM_CLASS = "main", "Account Organizer"` (class comes from `QApplication.setApplicationName(APP_NAME)` in `GUI/gui_constants.py`) |

Conclusion: the install folder must be owned by the user who runs the app, for data and for the updater. Hence `~/.local/share/account-organizer` (honours `XDG_DATA_HOME`), never `/opt` or `/usr`.

---

## 3. Options Considered

| Option | Works with self-update | Needs root | Verdict |
| --- | --- | --- | --- |
| **A. Per-user `install.sh` shipped in the setup zip** | Yes, unchanged | No | **Chosen** |
| B. `.deb` installing to `/opt` / `/usr/lib` | No: crash on start (see 2), updater cannot replace `_internal`/`main`; files changed by the updater stop matching `dpkg` records | Yes | Rejected |
| C. `.deb` bootstrapper: read-only copy of the bundle in the package, launcher copies it to `~/.local/share/account-organizer` on first run | Yes (the user copy updates itself) | Yes (dpkg) | Possible later, see 6 |
| D. AppImage / Flatpak / Snap | No: read-only application image | No | Rejected |
| E. Install logic inside the app (`main --install`, Python) | Yes | No | Rejected: `main.py` imports PySide6, `DBController` and the GUI at module level before `ArgumentParser` runs, so the binary cannot even start in the two situations where an installer helps most: glibc too old and missing system libraries. The pre-flight check has to be a script anyway |

The script is bash (not Python) for the same reason as E: it must run when the bundled interpreter cannot.

---

## 4. Script Design

### 4.1 Distribution: inside the setup zip

The repository file is **not** in the zip automatically: the zip is built from PyInstaller's `dist/main` (`pyinstaller commands.txt`), and today it contains only `main` and `_internal/` (verified with `unzip -Z1`). One line is added to the Linux block of `pyinstaller commands.txt`, right after the existing setup-zip line:

```
(cd "./dist/main" && zip -r "../Account_Organizer_linux_setup.zip" .) && \
zip -j "./dist/Account_Organizer_linux_setup.zip" linux_install/install.sh && \
```

Verified on a copy of a release zip: `zip -j` appends `install.sh` at the zip root with its execute bit and `main`/`_internal` stay untouched. Because the script is appended to the **zip only** (not copied into `dist/main`), it does **not** end up in `linux_update.zip`, which is built from `dist/main` afterwards, so the update asset stays identical. The README tells users to run `bash install.sh`, so it works even if their archive tool dropped the execute bit.

### 4.2 Files and layout

```
linux_install/
    install.sh                     # install / uninstall (bash)
```

Installed result (`XDG_DATA_HOME` defaults to `~/.local/share`):

```
$XDG_DATA_HOME/account-organizer/        # INSTALL_DIR (= <root>), same content as dist/main
    main
    _internal/
    install.sh                           # copy made at install time, used for uninstall
    .account-organizer-install            # identifies an installed copy, contains account-organizer
~/.local/bin/account-organizer           # symlink -> INSTALL_DIR/main
$XDG_DATA_HOME/applications/account-organizer.desktop
```

The folder name has no spaces, so `Exec=` needs no escaping (a `--prefix` with spaces still works, the script quotes it). The extracted setup folder can be deleted after installing.

The copy of the script and its installation marker inside `INSTALL_DIR` are from install time and are not replaced by app updates (the updater only moves `_internal`, backups and `main`). That is acceptable because uninstall depends only on paths created by the script. Inno Setup's `unins000.exe` has the same property.

### 4.3 Command line

```
bash install.sh                  install, or reinstall over an existing install (asks first)
bash install.sh --prefix DIR     install into DIR instead of the default INSTALL_DIR
bash install.sh --yes            no prompts
bash install.sh --uninstall      remove launcher, menu entry and program files, keep user data
bash install.sh --uninstall --purge   also remove user data (whole INSTALL_DIR)
```

No `--version`, `--zip` or download options exist on purpose: choosing and fetching a version is the user's step (download the zip of the wanted release) and the updater's job afterwards.

An explicit `--prefix` always takes priority. A literal `~/` is expanded to the current user's home even when the shell has not expanded it; an empty prefix is rejected. Without `--prefix`, uninstall run through a marked installed copy targets that copy, not another install referenced by the shared launcher.

### 4.4 Install steps

1. **Refuse to run as root** (`id -u` = 0): the install folder would belong to root and the app would need root for its own data. The script never calls `sudo`.
2. **Locate the source:** the folder of the script must contain `main` and `_internal/app version.txt`, otherwise stop with "run it from the extracted Account_Organizer_linux_setup.zip". Resolve `INSTALL_DIR` in this order: explicit `--prefix`; for **uninstall only**, the running script's folder if it contains a regular, non-symlink `.account-organizer-install` marker with content `account-organizer`; the folder of a valid existing `~/.local/bin/account-organizer` symlink; otherwise `$XDG_DATA_HOME/account-organizer`. This keeps uninstall local even after installing another copy or removing the launcher, while setup-folder reinstalls still discover the launcher target. The script refuses `/`, `$HOME`, `~/.local`, `$XDG_DATA_HOME` itself, paths with characters that would need escaping in `Exec=` (`"`, `$`, `` ` ``, `\`, newline), running the copy inside `INSTALL_DIR` for an install, a non-empty `INSTALL_DIR` that is not an Account Organizer folder, and an `INSTALL_DIR` whose `main` is running (checked through `/proc/*/exe`, the updater cannot replace a running app either). `flock` on the parent directory serializes installer operations before recovery, so one run cannot clean up another active run.
3. **Pre-flight on the source folder, before copying anything:**
    * `uname -m` is `x86_64` (the only architecture built).
    * glibc >= **2.38** (`getconf GNU_LIBC_VERSION`). Measured with `objdump -T` over every ELF in `dist/main`: the highest symbol is `GLIBC_2.38` (`_internal/libk5crypto.so.3`); the build machine is Linux Mint 22.3 (glibc 2.39). Older systems (for example Ubuntu 22.04, glibc 2.35) cannot run the build, and the loader error is unreadable, so the script states it clearly.
    * system libraries: `LD_LIBRARY_PATH=<source>/_internal ldd` on `libQt6Gui.so.6` and the `xcb`, `wayland-generic` and `wayland-egl` platform plugins; every `not found` line is printed. Known Debian/Ubuntu/Mint packages are deduplicated and joined with spaces; unmapped libraries are listed separately so a partial package hint is not mistaken for a complete solution. The script only prints the command, it does not run it (no root). Missing-library failures are covered with fake `ldd` commands in `PATH`; clean-machine dependency resolution still needs distro testing.
    * free space >= 600 MB (install ~170 MB; the updater later needs `Temp Update` + `Previous Version` beside it).
4. **Existing install** (`INSTALL_DIR/main` exists): compare `_internal/app version.txt` of both sides with `sort -V`.
    * source older than installed: refuse (a downgrade would run old code on a database the newer app already migrated; the app migrates forward only: `db_controller.py` runs `command.upgrade(..., "head")` when `db_up_to_date` is false).
    * same or newer: ask "Replace program files, your data is kept?" (skip with `--yes`; without a terminal and without `--yes` the script stops and says to add `--yes`). This is the **repair/reinstall** path.
5. **Copy** the source (`main`, `_internal`, `install.sh`) to `new/` inside a private staging directory allocated with `mktemp -d INSTALL_DIR.install.XXXXXXXX` (`cp -a`, same filesystem as the target so the final rename is atomic), `chmod 755 main`, write the installation marker `.account-organizer-install` beside `main`, and remove `_internal/App Hashes` if the source has it. Separately, the staging root has a `.account-organizer-installer` marker containing the canonical `INSTALL_DIR`; this recovery marker is never copied into the installed app.
6. **Swap:** for an existing install **copy** the user data (4.6) from the old folder into the new one (the old install stays complete until the rename), rename the installed folder to staging `old/`, and rename staging `new/` to `INSTALL_DIR`. Cleanup deletes only installer-owned staging (with the old `Previous Version`, `Temp Update`, `Cache` and `App Hashes`). On failure the exit trap restores `old/` if the target is missing; after an uncatchable interruption the next run performs the same recovery. Recovery accepts only real, user-owned staging directories with a regular, non-symlink marker matching this target, and refuses symlinked `new/` or `old/`. Unmarked siblings, symlinks, and legacy `INSTALL_DIR.new`/`.old` folders are never renamed or deleted just because they look like app folders.
7. **Integration:** symlink `~/.local/bin/account-organizer -> INSTALL_DIR/main` (a regular file with that name is not replaced, only reported); write the desktop entry (4.5) and run `desktop-file-validate` when it exists. `update-desktop-database` is not run: it only builds the MIME cache and the entry has no `MimeType`.
8. **Summary:** where it was installed, how to start and uninstall, a warning if `~/.local/bin` is not in `PATH` (the menu entry works without it), and "the app updates itself from now on".

### 4.5 Desktop entry

The installer sets the generated `.desktop` file to mode `0755` on every install and reinstall, so the user does not have to grant execute permission manually. The template below passes `desktop-file-validate`:

```ini
[Desktop Entry]
Type=Application
Name=Account Organizer
GenericName=Finance Organizer
Comment=Handle your incomes and expenses
Exec="<INSTALL_DIR>/main"
Icon=<INSTALL_DIR>/_internal/Images/General Icons/App icon.png
Terminal=false
Categories=Office;Finance;
Keywords=account;organizer;income;expense;budget;
StartupWMClass=Account Organizer
```

* `Icon` is an absolute path to the PNG shipped in the bundle: no icon cache to refresh, and the updater replaces `_internal` at the same path. (`App icon.png` is 87x88, so it is not a crisp `hicolor` icon; a 256x256 icon is a later improvement.)
* `StartupWMClass=Account Organizer` matches the measured X11 class, so the running window groups with the menu entry.
* On Wayland the app id was the executable name `main` (verified with `WAYLAND_DEBUG=1` on a headless `mutter --wayland` session: the release bundle sent `xdg_toplevel.set_app_id("main")`), so the window did not match the menu entry. `app.setDesktopFileName("account-organizer")` was added next to `app.setApplicationName(APP_NAME)` in `GUI/gui_constants.py`; with it Qt sends `set_app_id("account-organizer")`, the file name of the desktop entry.
* The developer's hand-made `~/.local/share/applications/Account Organizer.desktop` has `Categories=Others;` (rejected by `desktop-file-validate`) and another file name; delete it after switching, otherwise two menu entries appear.

### 4.6 User data vs. program files

* **User data (kept by reinstall and by uninstall, deleted only with `--purge`):** `_internal/Accounts.sqlite`, `_internal/User_configuration.toml`, `DB Backups/`, `Logs/`. The first two are exactly `MOVE_FILES_TO_UPDATE_INTERNAL` in `project_configuration.py`; backups are carried by `prepare_update.py`; `Logs/` stays in `<root>` during updates.
* **Program files:** everything else, including `App Hashes/` (deleted on reinstall so the first update re-validates the GUI library exactly as after a fresh install: `download_update.py` downloads PySide6 when the hash file is missing), `Cache/`, `Previous Version/`, `Temp Update/`.

**Existing users running from an extracted ZIP:** first close the app and back up its existing folder. Extract the same or a newer release into a separate setup folder and run its `bash install.sh --prefix "/absolute/path/to/the/existing/folder"` (the folder containing `main` and `_internal`). This adopts that location, preserves its accounts, settings and backups, and points the launcher there. The existing folder must remain; only the new setup folder can be deleted. Installing into the default location without `--prefix` does not import data from arbitrary extracted folders and opens a fresh app.

After `--uninstall` (without `--purge`) `INSTALL_DIR` contains only user data; reinstalling from a setup folder with `--prefix "INSTALL_DIR"` copies that data into the new program files. The uninstall message prints this exact command rather than implying a plain default install will find a custom data folder. Uninstall removes the shared launcher and desktop entry only when they point at the selected installation. It reports "was uninstalled" only after actually removing files or integration; unrelated installations and no-op attempts are not reported as removals.

The list in the script is the only knowledge shared with the updater. To keep it from drifting, a test (see 10) fails if a file from `MOVE_FILES_TO_UPDATE_INTERNAL` is not preserved by a reinstall.

---

## 5. Relation to the Update Process

**No change in `AppManagement/AppUpdate/`, in the release assets or in how updates are built. The script neither replaces nor duplicates updater logic.**

| Concern | Script | Python updater |
| --- | --- | --- |
| First install, menu entry, launcher | yes | no |
| Pre-flight (arch, glibc, libraries) | yes (runs even when the binary cannot) | no |
| Check for a new version, download, SHA-256, retries | **no** | yes (`download_update.py`) |
| Migrate backups, copy data into the new version | **no** | yes (`prepare_update.py`) |
| Replace `_internal` and `main`, restart | **no** | yes (`apply_update.py`, `AppCore.restart_app`) |
| Reinstall of a broken install, uninstall | yes | no |

Traced through the Linux path of the updater:

| Updater step | What it touches | Result with the script install |
| --- | --- | --- |
| Pick assets (`get_platform_assets`) | `linux_update.zip`, `Linux_PySide6.zip` | The setup zip is a different asset; the updater never reads it |
| Download + extract | `<root>/Temp Update` | Writable (user-owned) |
| `prepare_update` | copies `Accounts.sqlite`, `User_configuration.toml`, `App Hashes`, backups into the update; `os.chmod(<root>/Temp Update/main, 0o755)` | Same layout as the installed copy |
| `apply_update` (Linux branch) | `shutil.move` of `_internal` to `Previous Version/_internal`, new `_internal` -> `<root>`, old `main` -> `Previous Version/main`, new `main` -> `<root>/main` | All inside `<root>` on one filesystem. The symlink target and the `.desktop` `Exec`/`Icon` paths do not change, so they keep working |
| `restart_app` | `QProcess.startDetached(sys.executable, sys.argv[1:])` | Same binary from the menu, the symlink or a terminal |
| Files the updater does not know (`install.sh` copy) | not moved, not deleted | Survive updates |

Rules the script must respect so the updater keeps working:

1. Install into a folder owned by the user (violating this = experiment 2 in section 2).
2. Never **copy** `main` elsewhere (a copy would stay on the old version because the updater replaces only `<root>/main`); use a symlink or an absolute `Exec`.
3. Keep `main` and `_internal` side by side (`ROOT_DIRECTORY` detection relies on `_internal` in the module path).
4. Never put `Accounts.sqlite`, `User_configuration.toml` or `App Hashes` into the setup zip.

---

## 6. `.deb` Compared With the Script (user's perspective)

| | `.deb` (double-click / Software Center) | `install.sh` from the zip |
| --- | --- | --- |
| Steps for the user | open file, press Install | download zip, extract, `bash install.sh` in a terminal |
| Missing system libraries | `apt` installs them automatically | printed as a command to copy, not installed |
| Uninstall | "Uninstall" button, `apt remove` | `bash install.sh --uninstall` |
| Repair / reinstall | `apt reinstall` | re-run the script from a newer zip |
| Distros | Debian, Ubuntu, Mint and derivatives only | any x86_64 distro with glibc >= 2.38 |
| Root | required | not required |
| Works with the in-app updater | only as bootstrapper (C) | yes |
| Release cost | new `.deb` per release (version in `control`, ~170 MB payload) | none (script is version-independent) |

A `.deb` is clearly nicer for the first install on Debian-family systems. It loses for this app because the app updates itself **inside its install folder** (verified in 2):

* A plain package (B) cannot start or update. The bootstrapper (C) works, but then "Uninstall" in the software center removes only the stub and the menu entry; the user copy (~170 MB) and the data stay in `~/.local/share/account-organizer`, i.e. the uninstall is incomplete. The version shown by the package manager also stops matching the self-updated app, and a package upgrade would either do nothing or fight the user copy.
* A package that really owns the files needs (a) user data moved out of the install folder (XDG folders: `project_configuration.py` paths, `prepare_update.py`, tests, a migration for existing users) and (b) the in-app updater disabled when installed by a package manager, with updates delivered through an APT repository the project would have to host and sign.

**Decision:** script now. Reconsider a `.deb` only after (a) and (b); the script's layout and `Exec` path do not conflict with option C if it is wanted earlier (`dpkg-deb` and `fakeroot` already exist on the dev machine).

---

## 7. Required Libraries

Measured with `ldd` / `readelf -d` and mapped with `dpkg -S` on Linux Mint 22.3 (Ubuntu 24.04 based). Names for other package managers are **not verified**; the README lists the library file names so any distro can search for them.

**Running the released app** (PyInstaller already ships `libxcb-*`, `libxkbcommon*`, ICU, fontconfig, GTK pieces and Qt inside `_internal`; verified `ldd` shows only these as host-resolved):

| Library (soname) | Debian / Ubuntu / Mint package |
| --- | --- |
| glibc >= 2.38 | `libc6` |
| `libGL.so.1`, `libGLX.so.0`, `libGLdispatch.so.0` | `libgl1` |
| `libEGL.so.1` | `libegl1` |
| `libxcb.so.1` | `libxcb1` |
| `libwayland-client.so.0`, `libwayland-cursor.so.0`, `libwayland-egl.so.1` | `libwayland-client0`, `libwayland-cursor0`, `libwayland-egl1` (the Wayland plugin links them; not tested on a system without them) |

```
sudo apt install libgl1 libegl1 libxcb1 libwayland-client0 libwayland-cursor0 libwayland-egl1
```

Normally already installed on any desktop system. The script also uses Bash, GNU command-line tools and `flock` from `util-linux` to serialize install/uninstall and staging recovery.

**Running from source on Linux** (pip `PySide6` wheel does not ship the X11 helper libraries; direct dependencies of `libqxcb.so`/`libQt6XcbQpa.so.6`):

| Library | Debian / Ubuntu / Mint package |
| --- | --- |
| `libxcb-cursor.so.0` (needed since Qt 6.5) | `libxcb-cursor0` |
| `libxkbcommon.so.0`, `libxkbcommon-x11.so.0` | `libxkbcommon0`, `libxkbcommon-x11-0` |
| `libxcb-icccm.so.4`, `-image.so.0`, `-keysyms.so.1`, `-randr.so.0`, `-render.so.0`, `-render-util.so.0`, `-shape.so.0`, `-shm.so.0`, `-sync.so.1`, `-xfixes.so.0`, `-xkb.so.1` | `libxcb-icccm4`, `libxcb-image0`, `libxcb-keysyms1`, `libxcb-randr0`, `libxcb-render0`, `libxcb-render-util0`, `libxcb-shape0`, `libxcb-shm0`, `libxcb-sync1`, `libxcb-xfixes0`, `libxcb-xkb1` |
| `libxcb.so.1`, `libX11.so.6`, `libX11-xcb.so.1`, `libGL.so.1` | `libxcb1`, `libx11-6`, `libx11-xcb1`, `libgl1` |

Building the Linux release additionally needs `zip` (used by `pyinstaller commands.txt`).

---

## 8. README Changes

`README.md` currently has one section, "For Advanced Users: Build Your Own Version", which says "Install Python 3.11.4 (required for compatibility)" although the project is developed and tested on Python 3.13 (`.venv1` is 3.13.12; TODO item "test project on python3.13" is done). New structure, all in the same README:

1. **Installation**
    * **Windows:** download `Account_Organizer_windows_setup.exe` from the Releases page and run it.
    * **Linux:**
        * Requirements: x86_64, glibc 2.38 or newer (`ldd --version`; e.g. Ubuntu 24.04 / Linux Mint 22 or newer), the libraries from 7 (soname table + the `apt` command), a desktop session (X11 or Wayland).
        * Steps: download `Account_Organizer_linux_setup.zip` from Releases, extract it, run `bash install.sh` inside the folder, start "Account Organizer" from the menu or run `account-organizer`.
        * Existing extracted-ZIP users: close and back up the old app, extract the same or a newer release separately, and run its script with `--prefix "/path/to/the/existing/folder"`. Keep that folder because its data and installed app remain there; a fresh default installation does not import the old data.
        * Installed to `~/.local/share/account-organizer` (no root). Updates are installed by the app itself. Reinstall: run the script from the same or a newer zip (your data is kept). Uninstall: run the copy inside the installed folder (`--purge` removes the data too); it targets that marked copy even if the launcher is missing or points elsewhere. After keeping data in a custom folder, pass its path with `--prefix` on reinstall.
        * Where your data lives (`Accounts.sqlite` in `_internal`, `DB Backups`) so users can back it up.
2. **Development** (replaces the build section):
    * Python 3.13 and `pip install -r requirements.txt` in a virtual environment.
    * Linux only: the libraries from 7 ("running from source").
    * Run: `python main.py`. Tests: `python main.py --test` (a test account is used; do not run two sessions at once, the app has a single-instance guard). Type check: `python -m mypy .`.
    * Build: `pip install pyinstaller` (already in `requirements.txt`), run the block for your OS from `pyinstaller commands.txt` from the project root; Linux also needs `zip`.
3. License (unchanged).

The Python version was confirmed by the user: 3.13.

---

## 9. Project Structure and Release Process Changes

* New `linux_install/install.sh`, committed with the execute bit (`git update-index --chmod=+x`).
* `pyinstaller commands.txt`: the one `zip -j` line from 4.1 in the Linux block.
* `README.md`: section 8.
* `wiki/Release process.txt`: in step 4.2 note that `Account_Organizer_linux_setup.zip` contains `install.sh`, and add a pre-release check after the rebuild: extract the new zip into a temp folder, allocate a temporary home and set both `HOME` and `XDG_DATA_HOME` inside it before running `bash install.sh --yes`, then start the installed `main` once. Repeat the update check of step 5 once against that installed copy (step 5 itself runs `./dist/main`, so this is a new check).
* `GUI/gui_constants.py`: `app.setDesktopFileName("account-organizer")` (4.5), needed on Wayland.
* No change in `AppManagement/`, `AppObjects/`, `backend/`, `alembic/`, `languages.json`; the script has no GUI and adds no translated texts.

The script is version-independent, so unlike the `.iss` (`#define MyAppVersion`) it never needs a per-release edit.

---

## 10. Testing

* **Automated** (`tests/app_tests/test_linux_install.py`, skipped outside Linux and in the built app, which does not contain the script), a plain `unittest.TestCase` registered with `loader.loadTestsFromTestCase(...)` in `tests/init_tests.py` (no GUI needed). It builds a fake setup folder (`main` copied from `sleep` without the execute bit, `_internal/app version.txt`, `_internal/Images/General Icons/App icon.png`, a copy of `install.sh`) in a temp folder with a space in its name and runs `bash install.sh --yes` with `HOME` and `XDG_DATA_HOME` pointing into it. The fake executable is launched with `argv[0]="sleep"` so multicall coreutils binaries work too. Assertions:
    * layout: `main` and the desktop entry are executable, reinstall restores missing execute permission, symlink target, desktop entry content (`Exec`, `Icon`, `StartupWMClass` = `APP_NAME`, file name = `app.desktopFileName()`), `desktop-file-validate`, copy of the script exists;
    * reinstall with the same or a newer version replaces program files and keeps every file of `MOVE_FILES_TO_UPDATE_INTERNAL`, `DB Backups/` and `Logs/`, and removes `App Hashes`; an older version is refused and leaves the install untouched;
    * `--uninstall` removes launcher, desktop entry and program files but keeps user data; `--purge` removes everything;
    * running as root is refused (a fake `id` in `PATH`);
    * a running installed `main` blocks reinstall and uninstall;
    * with two installs, running the first copy's uninstall removes only that copy, both with and without `--purge`, and with a launcher pointing at the second copy or no launcher; no-op attempts do not claim success;
    * literal `~/` prefixes expand correctly, empty explicit prefixes are rejected, and custom-location uninstall prints a usable reinstall command;
    * fake `uname`, `getconf`, `df` and `ldd` commands cover unsupported architecture, old or absent glibc, the 599/600 MB free-space boundary, and complete/partial package hints without trailing spaces;
    * unrelated `.new`, `.old`, unmarked staging-like directories and symlink targets survive install, reinstall, uninstall and purge;
    * a failed final rename restores the old program and data, interrupted owned staging is recovered before, during and after the swap, and an active install's lock prevents recovery by a concurrent run.
* **Manual, once per script change:** install from the real `dist/Account_Organizer_linux_setup.zip` and start the app; Release process steps 3.1 and 5.5 (update flow from the installed copy).
* **Done during implementation:** install, reinstall over a running and a closed app, uninstall and purge with the real 1.4.0 bundle (the installed app starts from the launcher and keeps its data in `INSTALL_DIR`); the Wayland app id on a headless `mutter` session.
* **Not covered and untested so far:** actual dependency resolution on a clean Ubuntu 24.04 / Fedora machine (needs a VM or container; none is available on the dev machine), and an update from an installed copy (1.4.0 is the newest release, so there is nothing to update to yet; the updater code and its paths are the same as for `dist/main`). Pre-flight failure messages are tested with command shims.

---

## 11. Open Points

* **Python version for the README:** 3.13, confirmed by the user.
* **Other distros:** package names for Fedora / Arch / openSUSE are not verified; the script prints a command only for `apt`-based systems and the soname list for the rest.
* **Wider support:** building the release on an older distro lowers the glibc floor (currently 2.38).
* **One-line installer** (`curl | bash`) is intentionally left out of v1: it would add download logic to the script. It can be added later as a wrapper that fetches the zip and runs `install.sh`.
