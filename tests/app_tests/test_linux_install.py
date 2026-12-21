"""Tests for the per-user Linux installer shipped in the setup ZIP."""

from __future__ import annotations
import os
import shutil
import subprocess
import tempfile

from pathlib import Path
from sys import platform
from unittest import TestCase, skipUnless

from GUI.gui_constants import app
from project_configuration import (
    APP_HASHES_DIRECTORY_NAME,
    APP_NAME,
    BACKUPS_DIRECTORY_NAME,
    DB_FILE_PATH,
    LOGS_DIRECTORY,
    MOVE_FILES_TO_UPDATE_INTERNAL,
    PREVIOUS_VERSION_COPY_DIRECTORY,
    ROOT_DIRECTORY,
    VERSION_FILE_NAME,
)



INSTALL_SCRIPT: str = os.path.join(
    ROOT_DIRECTORY, "linux_install", "install.sh"
)
FAKE_APP_EXECUTABLE: str = shutil.which("sleep") or "/bin/sleep"


@skipUnless(
    platform == "linux" and os.path.isfile(INSTALL_SCRIPT),
    "Linux only, the built app doesn't contain the install script",
)
class TestLinuxInstall(TestCase):
    """Test the Linux install, reinstall and uninstall workflows."""

    def setUp(self) -> None:
        """Create isolated home, data and install paths for each test."""

        self.temp_directory: Path = Path(
            tempfile.mkdtemp(prefix="Account Organizer ")
        )
        self.home: Path = self.temp_directory / "home"
        self.home.mkdir()
        self.data_home: Path = self.temp_directory / "data home"
        self.install_directory: Path = self.data_home / "account-organizer"
        self.launcher: Path = self.home / ".local/bin/account-organizer"
        self.applications_directory: Path = self.data_home / "applications"


    def tearDown(self) -> None:
        """Remove only the temporary files created by this test."""

        shutil.rmtree(self.temp_directory)


    def create_setup(self, version: str) -> Path:
        """Create a folder matching the extracted Linux setup ZIP.

            Arguments
            ---------
                `version` : (str) - Version stored in the setup.

            Returns
            -------
                `Path` - Path to `install.sh` in the created folder.
        """

        setup_directory: Path = self.temp_directory / f"setup {version}"
        icons_directory: Path = (
            setup_directory / "_internal" / "Images" / "General Icons"
        )
        icons_directory.mkdir(parents=True)
        (icons_directory / "App icon.png").touch()
        (setup_directory / "_internal" / VERSION_FILE_NAME).write_text(version)

        shutil.copy(FAKE_APP_EXECUTABLE, setup_directory / "main")
        # Some archive tools drop the execute bit
        (setup_directory / "main").chmod(0o644)
        shutil.copy(INSTALL_SCRIPT, setup_directory / "install.sh")
        return setup_directory / "install.sh"


    def run_install_script(
        self, script: Path, *arguments: str, path_prefix: Path | None = None,
        command_prefix: tuple[str, ...] = (),
    ) -> subprocess.CompletedProcess[str]:
        """Run the script in the temporary home without a terminal.

            Arguments
            ---------
                `script` : (Path) - Path to install.sh.
                `arguments` : (str) - Command line arguments of the script.
                `path_prefix` : (Path | None) - Folder prepended to PATH.
                `command_prefix` : (tuple[str, ...]) - Command wrapping bash.

            Returns
            -------
                `subprocess.CompletedProcess[str]` - Captured process result.
        """

        environment: dict[str, str] = {
            **os.environ, "HOME": str(self.home),
            "XDG_DATA_HOME": str(self.data_home),
        }
        if path_prefix is not None:
            environment["PATH"] = os.pathsep.join(
                (str(path_prefix), environment["PATH"])
            )

        return subprocess.run(
            [*command_prefix, "bash", str(script), *arguments],
            env=environment, cwd=self.temp_directory, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=60
        )


    def test_01_install(self) -> None:
        """Check the executable, launcher and matching desktop entry."""

        result: subprocess.CompletedProcess[str] = self.run_install_script(
            self.create_setup("1.4.0")
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        main_executable: Path = self.install_directory / "main"
        self.assertTrue(
            os.access(main_executable, os.X_OK),
            "Installed main isn't executable",
        )
        self.assertTrue(
            (self.install_directory / "install.sh").is_file(),
            "Install script isn't copied for uninstall",
        )
        self.assertEqual(os.readlink(self.launcher), str(main_executable))

        desktop_files: list[Path] = list(
            self.applications_directory.glob("*.desktop")
        )
        self.assertEqual(
            [file.stem for file in desktop_files], [app.desktopFileName()],
            "Menu entry name differs from the Wayland app id",
        )
        self.assertTrue(
            os.access(desktop_files[0], os.X_OK),
            "Installed desktop entry isn't executable",
        )
        desktop_entry: list[str] = desktop_files[0].read_text().splitlines()
        self.assertIn(f'Exec="{main_executable}"', desktop_entry)
        self.assertIn(
            f"Icon={self.install_directory}"
            "/_internal/Images/General Icons/App icon.png",
            desktop_entry,
        )
        self.assertIn(f"StartupWMClass={APP_NAME}", desktop_entry)

        if shutil.which("desktop-file-validate"):
            validation: subprocess.CompletedProcess[str] = subprocess.run(
                ["desktop-file-validate", str(desktop_files[0])],
                capture_output=True, text=True,
            )
            self.assertEqual(
                (validation.returncode, validation.stdout),
                (0, ""), validation.stdout,
            )


    def test_02_reinstall_keeps_user_data(self) -> None:
        """Keep updater-managed data on same-version and newer reinstalls."""

        setup_script: Path = self.create_setup("1.4.0")
        result: subprocess.CompletedProcess[str] = self.run_install_script(
            setup_script
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        user_files: list[Path] = [
            self.install_directory / "_internal" / os.path.basename(path)
            for path in MOVE_FILES_TO_UPDATE_INTERNAL
        ]
        user_files.append(
            self.install_directory / BACKUPS_DIRECTORY_NAME / "backup.sqlite"
        )
        user_files.append(
            self.install_directory / Path(LOGS_DIRECTORY).name / "App.log"
        )
        user_file: Path
        for user_file in user_files:
            user_file.parent.mkdir(exist_ok=True)
            user_file.write_text(user_file.name)
        update_leftovers: list[Path] = [
            self.install_directory / "_internal" / APP_HASHES_DIRECTORY_NAME,
            self.install_directory / Path(PREVIOUS_VERSION_COPY_DIRECTORY).name
        ]
        desktop_file: Path = next(self.applications_directory.glob("*.desktop"))
        version: str
        leftover: Path
        for version in ("1.4.0", "1.10.0"):
            with self.subTest(version=version):
                desktop_file.chmod(0o644)
                for leftover in update_leftovers:
                    leftover.mkdir()
                if version != "1.4.0":
                    setup_script = self.create_setup(version)
                result = self.run_install_script(setup_script, "--yes")
                self.assertEqual(result.returncode, 0, result.stderr)

                version_file: Path = (
                    self.install_directory / "_internal" / VERSION_FILE_NAME
                )
                self.assertEqual(version_file.read_text(), version)
                for user_file in user_files:
                    self.assertEqual(
                        user_file.read_text(), user_file.name,
                        f"{user_file} wasn't kept",
                    )
                for leftover in update_leftovers:
                    self.assertFalse(
                        leftover.exists(), f"{leftover} wasn't removed"
                    )
                self.assertEqual(
                    sorted(path.name for path in self.data_home.iterdir()),
                    ["account-organizer", "applications"],
                )
                self.assertTrue(
                    os.access(desktop_file, os.X_OK),
                    "Reinstall didn't restore desktop entry execute permission",
                )


    def test_03_older_version_is_refused(self) -> None:
        """Test that an older version isn't installed over a newer one."""

        result: subprocess.CompletedProcess[str] = self.run_install_script(
            self.create_setup("1.10.0")
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        result = self.run_install_script(self.create_setup("1.9.0"), "--yes")

        self.assertEqual(result.returncode, 1)
        self.assertIn("Downgrading is not supported", result.stderr)
        version_file: Path = (
            self.install_directory / "_internal" / VERSION_FILE_NAME
        )
        self.assertEqual(version_file.read_text(), "1.10.0")


    def test_04_uninstall(self) -> None:
        """Keep user data on uninstall and remove it only with --purge."""

        setup_script: Path = self.create_setup("1.4.0")
        self.assertEqual(self.run_install_script(setup_script).returncode, 0)
        database: Path = (
            self.install_directory / "_internal" / Path(DB_FILE_PATH).name
        )
        database.write_text("accounts")

        result: subprocess.CompletedProcess[str] = self.run_install_script(
            self.install_directory / "install.sh", "--uninstall", "--yes"
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertFalse(
            os.path.lexists(self.launcher), "Launcher wasn't removed"
        )
        self.assertEqual(
            list(self.applications_directory.glob("*.desktop")),
            [], "Menu entry wasn't removed",
        )
        self.assertEqual(
            sorted(
                str(path.relative_to(self.install_directory))
                for path in self.install_directory.rglob("*")
            ),
            ["_internal", f"_internal/{database.name}"],
        )

        result = self.run_install_script(
            setup_script, "--uninstall", "--purge", "--yes"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(
            self.install_directory.exists(),
            "User data wasn't removed by --purge",
        )


    def test_05_root_is_refused(self) -> None:
        """Refuse running the installer as root."""

        fake_commands_directory: Path = self.temp_directory / "fake commands"
        fake_commands_directory.mkdir()
        fake_id: Path = fake_commands_directory / "id"
        fake_id.write_text("#!/bin/sh\necho 0\n")
        fake_id.chmod(0o755)

        result: subprocess.CompletedProcess[str] = self.run_install_script(
            self.create_setup("1.4.0"), path_prefix=fake_commands_directory
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("don't run this script as root", result.stderr)
        self.assertFalse(self.data_home.exists())


    def test_06_running_app_is_not_replaced(self) -> None:
        """Refuse replacing or removing a running installed app."""

        result: subprocess.CompletedProcess[str] = self.run_install_script(
            self.create_setup("1.4.0")
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        # Multicall coreutils binaries select their applet using argv[0].
        running_app: subprocess.Popen[bytes] = subprocess.Popen(
            ["sleep", "30"], executable=str(self.install_directory / "main")
        )
        try:
            try:
                running_app.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                pass
            else:
                self.fail("The fake app exited instead of waiting")
            reinstall: subprocess.CompletedProcess[str] = (
                self.run_install_script(self.create_setup("1.10.0"), "--yes")
            )
            uninstall: subprocess.CompletedProcess[str] = (
                self.run_install_script(
                    self.install_directory / "install.sh",
                    "--uninstall", "--yes",
                )
            )
        finally:
            running_app.kill()
            running_app.wait()

        for result in (reinstall, uninstall):
            self.assertEqual(result.returncode, 1)
            self.assertIn("is running", result.stderr)
        version_file: Path = (
            self.install_directory / "_internal" / VERSION_FILE_NAME
        )
        self.assertEqual(version_file.read_text(), "1.4.0")


    def test_07_unrelated_siblings_are_preserved(self) -> None:
        """Preserve unrelated sibling directories and symlink targets."""

        setup_script: Path = self.create_setup("1.4.0")
        sibling_files: list[Path] = []
        suffix: str
        name: str
        for suffix in (".new", ".old", ".install.unrelated"):
            sibling: Path = self.install_directory.with_name(
                self.install_directory.name + suffix
            )
            (sibling / "_internal").mkdir(parents=True)
            for name in ("main", "_internal/keep.txt"):
                sentinel: Path = sibling / name
                sentinel.write_text("unrelated data")
                sibling_files.append(sentinel)

        external: Path = self.temp_directory / "external"
        external.mkdir()
        (external / ".account-organizer-installer").write_text(
            f"{self.install_directory}\n"
        )
        sentinel = external / "keep.txt"
        sentinel.write_text("unrelated data")
        sibling_files.append(sentinel)
        sibling_link: Path = self.install_directory.with_name(
            self.install_directory.name + ".install.link"
        )
        sibling_link.symlink_to(external, target_is_directory=True)

        arguments: tuple[str, ...]
        for arguments in (
            ("--yes",),
            ("--yes",),
            ("--uninstall", "--yes"),
            ("--uninstall", "--purge", "--yes"),
        ):
            with self.subTest(arguments=arguments):
                result: subprocess.CompletedProcess[str] = (
                    self.run_install_script(setup_script, *arguments)
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                for sentinel in sibling_files:
                    self.assertTrue(
                        sentinel.is_file(), f"{sentinel} was removed"
                    )
                    self.assertEqual(sentinel.read_text(), "unrelated data")
                self.assertTrue(sibling_link.is_symlink())


    def test_08_failed_swap_restores_previous_install(self) -> None:
        """Restore the previous program and data if the final rename fails."""

        setup_script: Path = self.create_setup("1.4.0")
        initial: subprocess.CompletedProcess[str] = self.run_install_script(
            setup_script
        )
        self.assertEqual(initial.returncode, 0, initial.stderr)
        database: Path = (
            self.install_directory / "_internal" / Path(DB_FILE_PATH).name
        )
        database.write_text("accounts")
        fake_commands: Path = self.temp_directory / "fake commands"
        fake_commands.mkdir()
        fake_mv: Path = fake_commands / "mv"
        fake_mv.write_text(
            "#!/bin/sh\n"
            'case "$3" in\n'
            "  */new) echo 'Simulated swap failure' >&2; exit 1 ;;\n"
            "esac\n"
            'exec /bin/mv "$@"\n'
        )
        fake_mv.chmod(0o755)
        newer_script: Path = self.create_setup("1.10.0")

        result: subprocess.CompletedProcess[str] = self.run_install_script(
            newer_script, "--yes", path_prefix=fake_commands
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Simulated swap failure", result.stderr)
        self.assertEqual(database.read_text(), "accounts")
        installed_version: Path = (
            self.install_directory / "_internal" / VERSION_FILE_NAME
        )
        self.assertEqual(installed_version.read_text(), "1.4.0")
        self.assertEqual(
            list(self.data_home.glob("account-organizer.install.*")), []
        )
        result = self.run_install_script(newer_script, "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(database.read_text(), "accounts")


    def test_09_interrupted_staging_is_recovered(self) -> None:
        """Recover owned staging before, during or after the directory swap."""

        setup_script: Path = self.create_setup("1.4.0")
        result: subprocess.CompletedProcess[str] = self.run_install_script(
            setup_script
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        database: Path = (
            self.install_directory / "_internal" / Path(DB_FILE_PATH).name
        )
        database.write_text("accounts")

        phase: str
        for phase in ("copying", "old-moved", "new-promoted"):
            with self.subTest(phase=phase):
                staging: Path = Path(tempfile.mkdtemp(
                    prefix="account-organizer.install.", dir=self.data_home
                ))
                (staging / ".account-organizer-installer").write_text(
                    f"{self.install_directory}\n"
                )
                (staging / "new").mkdir()
                (staging / "new" / "partial-copy").touch()
                if phase != "copying":
                    self.install_directory.rename(staging / "old")
                if phase == "new-promoted":
                    shutil.copytree(staging / "old", self.install_directory)

                result = self.run_install_script(setup_script, "--yes")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue((self.install_directory / "main").is_file())
                self.assertEqual(database.read_text(), "accounts")
                self.assertFalse(staging.exists())


    def test_10_active_staging_is_not_recovered(self) -> None:
        """Refuse another install while its parent directory lock is held."""

        setup_script: Path = self.create_setup("1.4.0")
        self.data_home.mkdir()
        staging: Path = Path(tempfile.mkdtemp(
            prefix="account-organizer.install.", dir=self.data_home
        ))
        (staging / ".account-organizer-installer").write_text(
            f"{self.install_directory}\n"
        )
        sentinel: Path = staging / "partial-copy"
        sentinel.write_text("active copy")
        result: subprocess.CompletedProcess[str] = self.run_install_script(
            setup_script, "--yes",
            command_prefix=("flock", "--exclusive", str(self.data_home)),
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("another installer", result.stderr)
        self.assertEqual(sentinel.read_text(), "active copy")
        self.assertFalse(self.install_directory.exists())


    def test_11_uninstall_targets_the_running_copy(self) -> None:
        """Uninstall only the selected copy, with another or no launcher."""

        setup_script: Path = self.create_setup("1.4.0")
        purge: bool
        remove_launcher: bool
        for purge in (False, True):
            for remove_launcher in (False, True):
                with self.subTest(purge=purge, no_link=remove_launcher):
                    first: Path = self.temp_directory / (
                        f"first {purge} {remove_launcher}"
                    )
                    second: Path = self.temp_directory / (
                        f"second {purge} {remove_launcher}"
                    )
                    folder: Path
                    for folder in (first, second):
                        result: subprocess.CompletedProcess[str] = (
                            self.run_install_script(
                                setup_script, "--prefix", str(folder), "--yes"
                            )
                        )
                        self.assertEqual(result.returncode, 0, result.stderr)
                        database: Path = (
                            folder / "_internal" / Path(DB_FILE_PATH).name
                        )
                        database.write_text(folder.name)
                        backup: Path = (
                            folder / BACKUPS_DIRECTORY_NAME / "backup.sqlite"
                        )
                        backup.parent.mkdir()
                        backup.write_text(folder.name)
                    desktop_file: Path = next(
                        self.applications_directory.glob("*.desktop")
                    )
                    desktop_before: str = desktop_file.read_text()
                    if remove_launcher:
                        self.launcher.unlink()
                    arguments: list[str] = ["--uninstall", "--yes"]
                    if purge:
                        arguments.append("--purge")

                    result = self.run_install_script(
                        first / "install.sh", *arguments
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertFalse((first / "main").exists())
                    self.assertEqual(first.exists(), not purge)
                    self.assertTrue((second / "main").is_file())
                    self.assertEqual(database.read_text(), second.name)
                    self.assertEqual(backup.read_text(), second.name)
                    self.assertEqual(desktop_file.read_text(), desktop_before)
                    if remove_launcher:
                        self.assertFalse(os.path.lexists(self.launcher))
                    else:
                        self.assertEqual(
                            os.readlink(self.launcher), str(second / "main")
                        )


    def test_12_uninstall_reports_no_changes_truthfully(self) -> None:
        """Do not claim removal for another install or already-kept data."""

        setup_script: Path = self.create_setup("1.4.0")
        custom_folder: Path = self.temp_directory / "custom install"
        result: subprocess.CompletedProcess[str] = self.run_install_script(
            setup_script, "--prefix", str(custom_folder)
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        result = self.run_install_script(
            setup_script, "--uninstall", "--yes",
            "--prefix", str(self.temp_directory / "not installed"),
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("was uninstalled", result.stdout)
        self.assertTrue((custom_folder / "main").is_file())
        self.assertEqual(
            os.readlink(self.launcher), str(custom_folder / "main")
        )

        database: Path = (
            custom_folder / "_internal" / Path(DB_FILE_PATH).name
        )
        database.write_text("accounts")
        result = self.run_install_script(
            custom_folder / "install.sh", "--uninstall", "--yes",
            "--prefix", str(custom_folder),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'--prefix "{custom_folder}"', result.stdout)
        result = self.run_install_script(
            setup_script, "--uninstall", "--yes",
            "--prefix", str(custom_folder),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("was uninstalled", result.stdout)
        self.assertEqual(database.read_text(), "accounts")


    def test_13_prefix_expands_home_without_shell_expansion(self) -> None:
        """Expand a literal ~/ prefix and reject an explicitly empty prefix."""

        setup_script: Path = self.create_setup("1.4.0")
        result: subprocess.CompletedProcess[str] = self.run_install_script(
            setup_script, "--prefix=~/custom install", "--yes"
        )
        custom_folder: Path = self.home / "custom install"

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((custom_folder / "main").is_file())
        self.assertEqual(
            os.readlink(self.launcher), str(custom_folder / "main")
        )
        result = self.run_install_script(
            setup_script, "--uninstall", "--purge", "--prefix=", "--yes"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("non-empty folder", result.stderr)
        self.assertTrue((custom_folder / "main").is_file())


    def test_14_preflight_failures_leave_install_untouched(self) -> None:
        """Check architecture, libc, disk space and library failures."""

        cases: tuple[tuple[str, str, str], ...] = (
            ("uname", "printf 'aarch64\\n'", "x86_64 only"),
            ("getconf", "printf 'glibc 2.35\\n'", "needs glibc 2.38"),
            ("getconf", "exit 1", "glibc was not found"),
            (
                "df",
                "printf 'Filesystem Blocks Used Available Capacity Mount\\n"
                "test 1000 401 599 41%% /\\n'",
                "only 599 MB are free",
            ),
            (
                "ldd",
                "printf '%s\\n' 'libGL.so.1 => not found' "
                "'libxcb-cursor.so.0 => not found' "
                "'libGL.so.1 => not found' 'libexample.so.1 => not found'",
                "install the missing libraries",
            ),
        )
        index: int
        command: str
        body: str
        error: str
        for index, (command, body, error) in enumerate(cases):
            with self.subTest(command=command, error=error):
                setup_script: Path = self.create_setup(f"1.4.{index}")
                fake_commands: Path = self.temp_directory / f"commands {index}"
                fake_commands.mkdir()
                shim: Path = fake_commands / command
                shim.write_text(f"#!/bin/sh\n{body}\n")
                shim.chmod(0o755)
                if command == "ldd":
                    qt_library: Path = (
                        setup_script.parent
                        / "_internal/PySide6/Qt/lib/libQt6Gui.so.6"
                    )
                    qt_library.parent.mkdir(parents=True)
                    qt_library.touch()

                result: subprocess.CompletedProcess[str] = (
                    self.run_install_script(
                        setup_script, path_prefix=fake_commands
                    )
                )

                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(error, result.stderr)
                self.assertFalse(self.install_directory.exists())
                self.assertFalse(os.path.lexists(self.launcher))
                if command == "ldd":
                    self.assertIn(
                        "  sudo apt install libgl1 libxcb-cursor0",
                        result.stderr.splitlines(),
                    )
                    self.assertIn(
                        "No Debian/Ubuntu package hint for these libraries; "
                        "find them with your package manager:\n"
                        "  libexample.so.1\n",
                        result.stderr,
                    )

        fake_commands = self.temp_directory / "space boundary"
        fake_commands.mkdir()
        shim = fake_commands / "df"
        shim.write_text(
            "#!/bin/sh\n"
            "printf 'Filesystem 1024-blocks Used Available Capacity Mount\\n"
            "test 1000 400 600 40%% /\\n'\n"
        )
        shim.chmod(0o755)
        result = self.run_install_script(
            self.create_setup("1.4.99"), path_prefix=fake_commands
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.install_directory / "main").is_file())
