# Account Organizer

Account Organizer is a powerful tool to help you manage your finances, analyze your spending, and keep your data safe.

---

## 1. Aggregate Your Income & Expenses

Easily add and organize your income and expenses in one place.

![Aggregate Incomes and Expenses](Images/Preview/Agreggate%20Incomes%20and%20Expenses.png)

---

## 2. Analyze Statistics

View detailed statistics for your finances: monthly, quarterly, yearly, or for any custom range.

![Analyze statistics](Images/Preview/Analyze%20statistics.png)

---

## 3. Tune the App to Your Needs

Customize the application to fit your workflow and preferences.

![Tune app to your needs](Images/Preview/Tune%20app%20to%20your%20needs.png)

---

## 4. Create Backups

Easily create backups to protect your data in case you accidentally delete a category or account.

![Create backups](Images/Preview/Create%20backups.png)

---

Start organizing your accounts today!

---

## Installation

### Windows

Download `Account_Organizer_windows_setup.exe` from the [Releases](https://github.com/OstapTelychko/Account-Organizer/releases/latest) page and run it. After that the app installs new versions itself.

### Linux

**Requirements**

- A 64-bit x86 computer (`x86_64`).
- glibc 2.38 or newer, check it with `ldd --version` (Ubuntu 24.04, Linux Mint 22, Debian 13, Fedora 39 or newer).
- An X11 or Wayland desktop session.
- Bash, GNU command-line tools and `flock` (the `util-linux` package), normally already installed.
- These system libraries. Almost every desktop system already has them; all other libraries are included in the app.

  | Library | Debian / Ubuntu / Linux Mint package |
  | --- | --- |
  | `libGL.so.1`, `libGLX.so.0`, `libGLdispatch.so.0` | `libgl1` |
  | `libEGL.so.1` | `libegl1` |
  | `libxcb.so.1` | `libxcb1` |
  | `libwayland-client.so.0`, `libwayland-cursor.so.0`, `libwayland-egl.so.1` | `libwayland-client0`, `libwayland-cursor0`, `libwayland-egl1` |

  ```bash
  sudo apt install libgl1 libegl1 libxcb1 libwayland-client0 libwayland-cursor0 libwayland-egl1
  ```
  On other distributions install the packages that contain the library files from the first column. The install script checks the libraries and lists the missing ones.

**Already running the app from an extracted ZIP?**

Your accounts are stored in that existing folder, not in the new default location. Close the app and back up that folder first. Download the same or a newer release and extract it into a **separate setup folder**. From that new setup folder, run:

```bash
bash install.sh --prefix "/absolute/path/to/your/existing/Account Organizer"
```

Use the existing folder containing `main` and `_internal`. This replaces its program files, keeps your accounts, settings and `DB Backups`, and points the menu entry there. **Keep that existing folder:** it is now your installed app. Only the separate setup folder can be deleted. A plain `bash install.sh` would instead create a fresh default install without importing your old data.

**Fresh install**

1. Download `Account_Organizer_linux_setup.zip` from the [Releases](https://github.com/OstapTelychko/Account-Organizer/releases/latest) page.
2. Extract it and open a terminal in the extracted folder.
3. Run:
   ```bash
   bash install.sh
   ```
4. Start **Account Organizer** from the applications menu or with the `account-organizer` command.

The app is installed for your user only, without root or `sudo`, into `~/.local/share/account-organizer` (`$XDG_DATA_HOME/account-organizer` if it's set). After that the app installs new versions itself and the extracted folder can be deleted. `bash install.sh --help` shows all options, e.g. `--prefix DIR` to install into another folder.

**Your data** is stored in the install folder: accounts in `_internal/Accounts.sqlite`, settings in `_internal/User_configuration.toml` and backups in `DB Backups`. Copy them to keep an extra backup.

**Reinstall or repair:** run `bash install.sh` from the zip of the same or a newer release. Your data is kept. Installing an older version over a newer one is refused, because the newer version may have already changed the database. Interrupted installs are recovered on the next run; unrelated folders beside the install are left untouched.

**Uninstall:**
```bash
bash ~/.local/share/account-organizer/install.sh --uninstall          # keeps your data
bash ~/.local/share/account-organizer/install.sh --uninstall --purge  # also deletes your data
```

For a custom location, run the `install.sh` inside that installed folder. It targets its own installation even if the launcher points elsewhere or has been removed; an explicit `--prefix DIR` overrides this. After a data-preserving uninstall, reinstall from a separate setup folder with `--prefix "/path/to/the/kept/folder"` to reuse the data.

---

## Development

1. Install **Python 3.13** and the dependencies in a virtual environment:
   ```bash
   python3.13 -m venv .venv
   source .venv/bin/activate      # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. **Linux only:** the PySide6 package from pip doesn't include the X11 libraries that Qt needs. Install them (Debian / Ubuntu / Linux Mint package names):
   ```bash
   sudo apt install libxcb-cursor0 libxkbcommon0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-image0 \
       libxcb-keysyms1 libxcb-randr0 libxcb-render0 libxcb-render-util0 libxcb-shape0 libxcb-shm0 \
       libxcb-sync1 libxcb-xfixes0 libxcb-xkb1 libxcb1 libx11-6 libx11-xcb1 libgl1
   ```
   On other distributions install the packages that contain these files: `libxcb-cursor.so.0`, `libxkbcommon.so.0`, `libxkbcommon-x11.so.0`, `libxcb-icccm.so.4`, `libxcb-image.so.0`, `libxcb-keysyms.so.1`, `libxcb-randr.so.0`, `libxcb-render.so.0`, `libxcb-render-util.so.0`, `libxcb-shape.so.0`, `libxcb-shm.so.0`, `libxcb-sync.so.1`, `libxcb-xfixes.so.0`, `libxcb-xkb.so.1`, `libxcb.so.1`, `libX11.so.6`, `libX11-xcb.so.1`, `libGL.so.1`.
3. Run the app:
   ```bash
   python main.py
   ```
4. Run the tests (run the app once before the first test run, it creates `User_configuration.toml`). Close the app first: only one instance can run at a time.
   ```bash
   python main.py --test
   ```
5. Type check:
   ```bash
   pip install mypy
   python -m mypy .
   ```

### Build

Run the block for your OS from `pyinstaller commands.txt` in the project root. Linux also needs the `zip` command (`sudo apt install zip`). The Windows installer is built with [Inno Setup](https://jrsoftware.org/isinfo.php) from `windows_setup_inno_setup.iss`. The release steps are described in `wiki/Release process.txt`.

---

## License

This project is licensed under the MIT License.  
See the [LICENSE.md](LICENSE.md) file for details.