#!/usr/bin/env python3
"""Download photos from Proton Drive via the official Proton Drive CLI."""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence

APP_VERSION = "1.1.0"
DEFAULT_CLI = "proton-drive"
CLI_DOWNLOAD_URL = "https://proton.me/download/drive/cli/index.html"


def add_common_options(
    parser: argparse.ArgumentParser, *, suppress_defaults: bool = False
) -> None:
    parser.add_argument(
        "--cli",
        metavar="PATH",
        default=argparse.SUPPRESS if suppress_defaults else None,
        help=(
            "path to Proton Drive CLI (otherwise PROTON_DRIVE_CLI or "
            f"'{DEFAULT_CLI}' from PATH is used)"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=argparse.SUPPRESS if suppress_defaults else False,
        help="print the command without running it",
    )


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Download photos and videos from Proton Drive via Proton's "
            "official Drive CLI. The program never asks for your Proton password."
        )
    )
    add_common_options(parser)
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {APP_VERSION}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    add_common_options(common, suppress_defaults=True)

    subparsers.add_parser(
        "login",
        parents=[common],
        help="log in via your browser and store the session in your OS keyring",
    )
    subparsers.add_parser(
        "logout",
        parents=[common],
        help="log out and remove the stored session",
    )

    albums = subparsers.add_parser(
        "albums", parents=[common], help="list your photo albums"
    )
    albums.add_argument(
        "--json", dest="json_output", action="store_true", help="output JSON"
    )

    photos = subparsers.add_parser(
        "photos", parents=[common], help="list photos and videos in your timeline"
    )
    photos.add_argument(
        "--details",
        action="store_true",
        help="also load names, dates, and file sizes (slower)",
    )
    photos.add_argument(
        "--json", dest="json_output", action="store_true", help="output JSON"
    )

    download = subparsers.add_parser(
        "download",
        parents=[common],
        help="download the whole timeline, an album, or a single item",
    )
    download.add_argument(
        "output",
        nargs="?",
        default="~/ProtonPhotos",
        metavar="FOLDER",
        help="local destination folder (default: ~/ProtonPhotos)",
    )
    source = download.add_mutually_exclusive_group()
    source.add_argument("--album", metavar="NAME", help="download one album")
    source.add_argument(
        "--photo", metavar="NAME_OR_UID", help="download one photo or video"
    )
    source.add_argument(
        "--remote-path",
        metavar="PATH",
        help=(
            "custom Proton Drive path, for example "
            "'/photos-shared-with-me/Holiday'"
        ),
    )
    download.add_argument(
        "--conflict-strategy",
        choices=("rename", "skip", "remove"),
        default="rename",
        help=(
            "handling for local files with the same name: "
            "rename (default), skip, or remove (deletes the local file)"
        ),
    )
    download.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="output only the transfer summary as JSON",
    )
    return parser


def _name_segment(value: str, label: str) -> str:
    if not value or not value.strip():
        raise ValueError(f"{label} must not be empty.")
    if any(character in value for character in ("\0", "\n", "\r")):
        raise ValueError(f"{label} must not contain NUL or newlines.")
    # The official CLI uses backslash to escape a slash inside a node name.
    return value.replace("/", "\\/")


def remote_path_for(args: argparse.Namespace) -> str:
    if args.remote_path is not None:
        value = args.remote_path
        if (
            not value.startswith("/")
            or "\0" in value
            or "\n" in value
            or "\r" in value
        ):
            raise ValueError(
                "--remote-path must be an absolute Proton Drive path "
                "starting with '/'."
            )
        return value
    if args.album is not None:
        return f"/albums/{_name_segment(args.album, 'Album name')}"
    if args.photo is not None:
        return f"/photos/{_name_segment(args.photo, 'Photo name')}"
    return "/photos"


def command_for(args: argparse.Namespace) -> list[str]:
    """Build arguments for the official CLI, without the executable itself."""
    if args.command == "login":
        return ["auth", "login"]
    if args.command == "logout":
        return ["auth", "logout"]
    if args.command == "albums":
        return ["album", "list"] + (["--json"] if args.json_output else [])
    if args.command == "photos":
        command = ["photo", "timeline"]
        if args.details:
            command.append("--load-details")
        if args.json_output:
            command.append("--json")
        return command
    if args.command == "download":
        if not args.output:
            raise ValueError("The destination folder must not be empty.")
        output = Path(args.output).expanduser().resolve()
        if output.parent == output:
            raise ValueError("The destination folder cannot be a filesystem root.")
        command = [
            "photo",
            "download",
            "--conflict-strategy",
            args.conflict_strategy,
        ]
        if args.json_output:
            command.append("--json")
        command.extend([remote_path_for(args), str(output)])
        return command
    raise ValueError(f"Unknown command: {args.command}")


def resolve_cli(cli: Optional[str]) -> str:
    candidate = os.path.expanduser(
        cli or os.environ.get("PROTON_DRIVE_CLI") or DEFAULT_CLI
    )
    has_separator = os.path.sep in candidate or (
        os.path.altsep is not None and os.path.altsep in candidate
    )
    if has_separator:
        return str(Path(candidate).resolve())
    return shutil.which(candidate) or candidate


def format_command(command: Sequence[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(list(command))
    return shlex.join(list(command))


def run_cli(
    arguments: Sequence[str], cli: Optional[str] = None, dry_run: bool = False
) -> int:
    command = [resolve_cli(cli), *arguments]
    if dry_run:
        print(format_command(command))
        return 0

    try:
        # Output is intentionally not captured, so login and progress remain visible.
        result = subprocess.run(command, check=False)
    except FileNotFoundError:
        print(
            f"Error: Cannot find Proton Drive CLI '{command[0]}'.\n"
            f"Download it from {CLI_DOWNLOAD_URL} and add it to PATH,\n"
            "or specify --cli /path/to/proton-drive.",
            file=sys.stderr,
        )
        return 127
    except PermissionError:
        print(
            f"Error: '{command[0]}' is not executable. Check the file "
            "permissions (for example, chmod +x).",
            file=sys.stderr,
        )
        return 126
    except OSError as error:
        print(f"Error: Could not start Proton Drive CLI: {error}", file=sys.stderr)
        return 1

    if result.returncode != 0:
        print(
            f"\nCommand failed with exit code {result.returncode}.",
            file=sys.stderr,
        )
        return result.returncode if result.returncode > 0 else 1
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = create_parser()
    args = parser.parse_args(argv)
    try:
        arguments = command_for(args)
    except ValueError as error:
        parser.error(str(error))
    try:
        return run_cli(arguments, cli=args.cli, dry_run=args.dry_run)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
