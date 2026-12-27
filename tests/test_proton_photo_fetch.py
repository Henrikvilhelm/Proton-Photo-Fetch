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

import proton_photo_fetch as app  # noqa: E402


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.parser = app.create_parser()

    def test_default_download_isWholeTimelineAndDoesNotOverwrite(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "billeder"
            args = self.parser.parse_args(["download", str(output)])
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

    def test_album_name_with_spaces_remainsOneArgument(self):
        args = self.parser.parse_args(
            ["download", "output", "--album", "Ferie 2026"]
        )
        command = app.command_for(args)
        self.assertIn("/albums/Ferie 2026", command)
        self.assertEqual(command[-2], "/albums/Ferie 2026")

    def test_singlePhotoAndSharedAlbumPaths(self):
        photo = self.parser.parse_args(
            ["download", "output", "--photo", "IMG_0042.HEIC"]
        )
        self.assertEqual(app.command_for(photo)[-2], "/photos/IMG_0042.HEIC")

        shared = self.parser.parse_args(
            [
                "download",
                "output",
                "--remote-path",
                "/photos-shared-with-me/Ferie 2026",
            ]
        )
        self.assertEqual(
            app.command_for(shared)[-2], "/photos-shared-with-me/Ferie 2026"
        )

    def test_albumAndPhotoAreMutuallyExclusive(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.parser.parse_args(
                    ["download", "--album", "Ferie", "--photo", "IMG_1.jpg"]
                )

    def test_slashesInNamesAreEscapedForOfficialCli(self):
        args = self.parser.parse_args(["download", "--album", "Ferie/2026"])
        self.assertEqual(app.command_for(args)[-2], "/albums/Ferie\\/2026")

    def test_invalidNamesAndRemotePathsAreRejected(self):
        invalid_album = self.parser.parse_args(["download", "--album", ""])
        with self.assertRaises(ValueError):
            app.command_for(invalid_album)

        invalid_path = self.parser.parse_args(
            ["download", "--remote-path", "photos"]
        )
        with self.assertRaises(ValueError):
            app.command_for(invalid_path)

    def test_listCommands(self):
        albums = self.parser.parse_args(["albums", "--json"])
        self.assertEqual(app.command_for(albums), ["album", "list", "--json"])

        photos = self.parser.parse_args(["photos", "--details", "--json"])
        self.assertEqual(
            app.command_for(photos),
            ["photo", "timeline", "--load-details", "--json"],
        )


class RunnerTests(unittest.TestCase):
    @mock.patch.object(app.shutil, "which", return_value="/usr/bin/proton-drive")
    @mock.patch.object(app.subprocess, "run")
    def test_runnerUsesExecutableWithoutShell(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0)
        status = app.run_cli(["album", "list"], cli="proton-drive")
        self.assertEqual(status, 0)
        run.assert_called_once_with(
            ["/usr/bin/proton-drive", "album", "list"], check=False
        )

    @mock.patch.object(app.shutil, "which", return_value=None)
    @mock.patch.object(app.subprocess, "run", side_effect=FileNotFoundError)
    def test_missingCliHasHelpfulError(self, run, which):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            status = app.run_cli(["albums"], cli="missing-cli")
        self.assertEqual(status, 127)
        self.assertIn("--cli /sti/til/proton-drive", errors.getvalue())
        self.assertIn(
            "https://proton.me/download/drive/cli/index.html",
            errors.getvalue(),
        )

    @mock.patch.object(app.subprocess, "run")
    def test_dryRunDoesNotStartCli(self, run):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = app.run_cli(
                ["photo", "download", "/photos", "/tmp/min mappe"],
                cli="proton-drive",
                dry_run=True,
            )
        self.assertEqual(status, 0)
        run.assert_not_called()
        self.assertIn("'/tmp/min mappe'", output.getvalue())

    @mock.patch.object(app.shutil, "which", return_value="/usr/bin/proton-drive")
    @mock.patch.object(app.subprocess, "run")
    def test_cliFailureCodeIsPropagated(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 1)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(app.run_cli(["albums"]), 1)


class EndToEndWithFakeCliTests(unittest.TestCase):
    def test_actualProgramDownloadsThroughFakeCli(self):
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
                    with open(os.environ["FAKE_CLI_LOG"], "w", encoding="utf-8") as log:
                        json.dump(arguments, log)
                    if arguments[:2] == ["photo", "download"]:
                        remote_path = arguments[-2]
                        folder = Path(arguments[-1]) / remote_path.rsplit("/", 1)[-1]
                        folder.mkdir(parents=True, exist_ok=True)
                        (folder / "photo.jpg").write_bytes(b"fake photo")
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
                    "download",
                    str(destination),
                    "--album",
                    "Ferie 2026",
                    "--cli",
                    str(fake_cli),
                ],
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            arguments = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertEqual(
                arguments,
                [
                    "photo",
                    "download",
                    "--conflict-strategy",
                    "rename",
                    "/albums/Ferie 2026",
                    str(destination.resolve()),
                ],
            )
            self.assertEqual(
                (destination / "Ferie 2026" / "photo.jpg").read_bytes(),
                b"fake photo",
            )


if __name__ == "__main__":
    unittest.main()
