import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import proton_photo_fetch as app


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.parser = app.create_parser()

    def parse(self, *arguments):
        return self.parser.parse_args(list(arguments))

    def test_auth_commands(self):
        self.assertEqual(app.command_for(self.parse("login")), ["auth", "login"])
        self.assertEqual(app.command_for(self.parse("logout")), ["auth", "logout"])

    def test_album_list_commands(self):
        self.assertEqual(app.command_for(self.parse("albums")), ["album", "list"])
        self.assertEqual(
            app.command_for(self.parse("albums", "--json")),
            ["album", "list", "--json"],
        )

    def test_photo_timeline_commands(self):
        self.assertEqual(
            app.command_for(self.parse("photos")), ["photo", "timeline"]
        )
        self.assertEqual(
            app.command_for(self.parse("photos", "--details", "--json")),
            ["photo", "timeline", "--load-details", "--json"],
        )

    def test_default_download_uses_timeline_and_rename(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "photos"
            args = self.parse("download", str(output))
            self.assertEqual(
                app.command_for(args),
                [
                    "photo",
                    "download",
                    "--conflict-strategy",
                    "rename",
                    "/photos",
                    str(output.resolve()),
                ],
            )

    def test_default_output_is_proton_photos_in_home(self):
        args = self.parse("download")
        expected = Path("~/ProtonPhotos").expanduser().resolve()
        self.assertEqual(app.command_for(args)[-1], str(expected))

    def test_download_options_are_forwarded(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "photos"
            args = self.parse(
                "download",
                str(output),
                "--conflict-strategy",
                "skip",
                "--json",
            )
            self.assertEqual(
                app.command_for(args),
                [
                    "photo",
                    "download",
                    "--conflict-strategy",
                    "skip",
                    "--json",
                    "/photos",
                    str(output.resolve()),
                ],
            )

    def test_album_name_with_spaces_remains_one_argument(self):
        args = self.parse("download", "output", "--album", "Holiday 2026")
        command = app.command_for(args)
        self.assertEqual(command[-2], "/albums/Holiday 2026")

    def test_single_photo_and_shared_album_paths(self):
        photo = self.parse("download", "output", "--photo", "IMG_0042.HEIC")
        self.assertEqual(app.command_for(photo)[-2], "/photos/IMG_0042.HEIC")

        shared = self.parse(
            "download",
            "output",
            "--remote-path",
            "/photos-shared-with-me/Holiday 2026",
        )
        self.assertEqual(
            app.command_for(shared)[-2],
            "/photos-shared-with-me/Holiday 2026",
        )

    def test_slashes_in_names_are_escaped_for_official_cli(self):
        album = self.parse("download", "--album", "Holiday/2026")
        self.assertEqual(app.command_for(album)[-2], "/albums/Holiday\\/2026")

        photo = self.parse("download", "--photo", "triptych/IMG_0042.HEIC")
        self.assertEqual(
            app.command_for(photo)[-2], "/photos/triptych\\/IMG_0042.HEIC"
        )

    def test_source_options_are_mutually_exclusive(self):
        option_pairs = [
            ("--album", "Holiday", "--photo", "IMG_1.jpg"),
            ("--album", "Holiday", "--remote-path", "/photos"),
            ("--photo", "IMG_1.jpg", "--remote-path", "/photos"),
        ]
        for options in option_pairs:
            with self.subTest(options=options):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as raised:
                        self.parse("download", *options)
                self.assertEqual(raised.exception.code, 2)

    def test_blank_names_are_rejected(self):
        for option in ("--album", "--photo"):
            for value in ("", " ", "\t"):
                with self.subTest(option=option, value=value):
                    args = self.parse("download", option, value)
                    with self.assertRaisesRegex(ValueError, "must not be empty"):
                        app.command_for(args)

    def test_names_with_control_characters_are_rejected(self):
        for value in ("bad\0name", "bad\nname", "bad\rname"):
            with self.subTest(value=value):
                args = self.parse("download", "--album", value)
                with self.assertRaisesRegex(ValueError, "NUL or newlines"):
                    app.command_for(args)

    def test_invalid_remote_paths_are_rejected(self):
        values = (
            "",
            "photos",
            "relative/path",
            "/bad\0path",
            "/bad\npath",
            "/bad\rpath",
        )
        for value in values:
            with self.subTest(value=value):
                args = self.parse("download", "--remote-path", value)
                with self.assertRaisesRegex(ValueError, "absolute Proton Drive path"):
                    app.command_for(args)

    def test_empty_destination_is_rejected(self):
        args = self.parse("download", "")
        with self.assertRaisesRegex(ValueError, "destination folder"):
            app.command_for(args)

    def test_filesystem_root_destination_is_rejected(self):
        root = Path(Path.cwd().anchor)
        args = self.parse("download", str(root))
        with self.assertRaisesRegex(ValueError, "filesystem root"):
            app.command_for(args)

    def test_unknown_command_is_rejected(self):
        args = argparse.Namespace(command="unknown")
        with self.assertRaisesRegex(ValueError, "Unknown command"):
            app.command_for(args)


class CommonOptionTests(unittest.TestCase):
    def setUp(self):
        self.parser = app.create_parser()

    def test_common_option_defaults(self):
        args = self.parser.parse_args(["albums"])
        self.assertIsNone(args.cli)
        self.assertFalse(args.dry_run)

    def test_common_options_after_command(self):
        args = self.parser.parse_args(
            ["download", "--cli", "/tmp/proton-drive", "--dry-run"]
        )
        self.assertEqual(args.cli, "/tmp/proton-drive")
        self.assertTrue(args.dry_run)

    def test_common_options_before_command(self):
        args = self.parser.parse_args(
            ["--cli", "/tmp/proton-drive", "--dry-run", "download"]
        )
        self.assertEqual(args.cli, "/tmp/proton-drive")
        self.assertTrue(args.dry_run)
        self.assertEqual(args.command, "download")

    def test_command_cli_option_overrides_global_value(self):
        args = self.parser.parse_args(
            [
                "--cli",
                "/global/proton-drive",
                "download",
                "--cli",
                "/local/proton-drive",
            ]
        )
        self.assertEqual(args.cli, "/local/proton-drive")


class ResolveCliTests(unittest.TestCase):
    def test_environment_variable_is_used(self):
        with mock.patch.dict(os.environ, {"PROTON_DRIVE_CLI": "env-cli"}):
            with mock.patch.object(
                app.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"
            ):
                self.assertEqual(app.resolve_cli(None), "/usr/bin/env-cli")

    def test_explicit_cli_overrides_environment(self):
        with mock.patch.dict(os.environ, {"PROTON_DRIVE_CLI": "env-cli"}):
            with mock.patch.object(
                app.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"
            ):
                self.assertEqual(
                    app.resolve_cli("explicit-cli"), "/usr/bin/explicit-cli"
                )

    def test_explicit_path_is_resolved(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            candidate = str(Path(temporary_directory) / "proton-drive")
            self.assertEqual(app.resolve_cli(candidate), str(Path(candidate).resolve()))

    def test_default_cli_is_used_without_configuration(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(app.shutil, "which", return_value=None):
                self.assertEqual(app.resolve_cli(None), app.DEFAULT_CLI)


class FormatCommandTests(unittest.TestCase):
    def test_posix_command_is_shell_escaped_for_display(self):
        with mock.patch.object(app.os, "name", "posix"):
            self.assertEqual(
                app.format_command(["proton-drive", "download", "/tmp/my photos"]),
                "proton-drive download '/tmp/my photos'",
            )

    def test_windows_command_uses_windows_quoting(self):
        command = ["proton-drive", "download", "C:\\my photos"]
        with mock.patch.object(app.os, "name", "nt"):
            self.assertEqual(
                app.format_command(command), subprocess.list2cmdline(command)
            )


class RunnerTests(unittest.TestCase):
    def test_runner_uses_executable_without_shell(self):
        with mock.patch.object(
            app, "resolve_cli", return_value="/usr/bin/proton-drive"
        ):
            with mock.patch.object(app.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0)
                status = app.run_cli(["album", "list"])
        self.assertEqual(status, 0)
        run.assert_called_once_with(
            ["/usr/bin/proton-drive", "album", "list"], check=False
        )

    def test_dry_run_does_not_start_cli(self):
        output = io.StringIO()
        with mock.patch.object(app, "resolve_cli", return_value="proton-drive"):
            with mock.patch.object(app.subprocess, "run") as run:
                with contextlib.redirect_stdout(output):
                    status = app.run_cli(
                        ["photo", "download", "/photos", "/tmp/my photos"],
                        dry_run=True,
                    )
        self.assertEqual(status, 0)
        run.assert_not_called()
        self.assertIn("my photos", output.getvalue())

    def test_missing_cli_has_helpful_error(self):
        errors = io.StringIO()
        with mock.patch.object(app, "resolve_cli", return_value="missing-cli"):
            with mock.patch.object(
                app.subprocess, "run", side_effect=FileNotFoundError
            ):
                with contextlib.redirect_stderr(errors):
                    status = app.run_cli(["album", "list"])
        self.assertEqual(status, 127)
        self.assertIn("--cli /path/to/proton-drive", errors.getvalue())
        self.assertIn(app.CLI_DOWNLOAD_URL, errors.getvalue())

    def test_permission_error_has_helpful_error(self):
        errors = io.StringIO()
        with mock.patch.object(app, "resolve_cli", return_value="proton-drive"):
            with mock.patch.object(
                app.subprocess, "run", side_effect=PermissionError
            ):
                with contextlib.redirect_stderr(errors):
                    status = app.run_cli(["album", "list"])
        self.assertEqual(status, 126)
        self.assertIn("chmod +x", errors.getvalue())

    def test_other_os_error_returns_one(self):
        errors = io.StringIO()
        with mock.patch.object(app, "resolve_cli", return_value="proton-drive"):
            with mock.patch.object(
                app.subprocess, "run", side_effect=OSError("invalid executable")
            ):
                with contextlib.redirect_stderr(errors):
                    status = app.run_cli(["album", "list"])
        self.assertEqual(status, 1)
        self.assertIn("invalid executable", errors.getvalue())

    def test_cli_failure_code_is_propagated(self):
        errors = io.StringIO()
        with mock.patch.object(app, "resolve_cli", return_value="proton-drive"):
            with mock.patch.object(app.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 7)
                with contextlib.redirect_stderr(errors):
                    status = app.run_cli(["album", "list"])
        self.assertEqual(status, 7)
        self.assertIn("exit code 7", errors.getvalue())

    def test_signal_termination_returns_one(self):
        with mock.patch.object(app, "resolve_cli", return_value="proton-drive"):
            with mock.patch.object(app.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], -9)
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(app.run_cli(["album", "list"]), 1)


class MainTests(unittest.TestCase):
    def test_main_returns_cli_status(self):
        with mock.patch.object(app, "run_cli", return_value=5) as run_cli:
            status = app.main(["albums"])
        self.assertEqual(status, 5)
        run_cli.assert_called_once_with(
            ["album", "list"], cli=None, dry_run=False
        )

    def test_main_rejects_invalid_remote_path(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            with self.assertRaises(SystemExit) as raised:
                app.main(["download", "--remote-path", "photos"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("absolute Proton Drive path", errors.getvalue())

    def test_main_handles_keyboard_interrupt(self):
        errors = io.StringIO()
        with mock.patch.object(app, "run_cli", side_effect=KeyboardInterrupt):
            with contextlib.redirect_stderr(errors):
                status = app.main(["albums"])
        self.assertEqual(status, 130)
        self.assertIn("Interrupted", errors.getvalue())


@unittest.skipIf(os.name == "nt", "the fake CLI uses a POSIX shebang")
class EndToEndWithFakeCliTests(unittest.TestCase):
    def test_actual_program_downloads_through_fake_cli(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            fake_cli = root / "fake-proton-drive"
            log_path = root / "arguments.json"
            destination = root / "destination"
            fake_cli.write_text(
                textwrap.dedent(
                    """\
                    #!/usr/bin/env python3
                    import json
                    import os
                    import sys
                    from pathlib import Path

                    arguments = sys.argv[1:]
                    Path(os.environ["FAKE_CLI_LOG"]).write_text(
                        json.dumps(arguments), encoding="utf-8"
                    )
                    if arguments[:2] == ["photo", "download"]:
                        folder = Path(arguments[-1]) / "Holiday 2026"
                        folder.mkdir(parents=True, exist_ok=True)
                        (folder / "photo.jpg").write_bytes(b"fake photo")
                    print("fake CLI summary")
                    """
                ),
                encoding="utf-8",
            )
            fake_cli.chmod(0o755)
            environment = os.environ.copy()
            environment["FAKE_CLI_LOG"] = str(log_path)

            result = subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_DIR / "proton_photo_fetch.py"),
                    "--cli",
                    str(fake_cli),
                    "download",
                    str(destination),
                    "--album",
                    "Holiday 2026",
                ],
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "fake CLI summary\n")
            arguments = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertEqual(
                arguments,
                [
                    "photo",
                    "download",
                    "--conflict-strategy",
                    "rename",
                    "/albums/Holiday 2026",
                    str(destination.resolve()),
                ],
            )
            self.assertEqual(
                (destination / "Holiday 2026" / "photo.jpg").read_bytes(),
                b"fake photo",
            )


if __name__ == "__main__":
    unittest.main()
