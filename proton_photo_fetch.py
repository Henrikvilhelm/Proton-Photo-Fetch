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

APP_VERSION = "1.0.0"
DEFAULT_CLI = "proton-drive"
CLI_DOWNLOAD_URL = "https://proton.me/download/drive/cli/index.html"


def add_common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--cli",
        metavar="STI",
        help=(
            "sti til Proton Drive CLI (ellers bruges PROTON_DRIVE_CLI "
            f"eller '{DEFAULT_CLI}' fra PATH)"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="vis kommandoen uden at logge ind eller downloade noget",
    )


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Hent photos fra Proton Drive via Protons officielle Drive CLI. "
            "Programmet beder aldrig om din Proton-adgangskode."
        )
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {APP_VERSION}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    add_common_options(common)

    subparsers.add_parser(
        "login",
        parents=[common],
        help="log ind i browseren og gem sessionen i OS'ets nøglering",
    )
    subparsers.add_parser(
        "logout",
        parents=[common],
        help="log ud og fjern den gemte session",
    )

    albums = subparsers.add_parser(
        "albums", parents=[common], help="vis dine photo-albums"
    )
    albums.add_argument(
        "--json", dest="json_output", action="store_true", help="vis JSON"
    )

    photos = subparsers.add_parser(
        "photos", parents=[common], help="vis photos og videoer i tidslinjen"
    )
    photos.add_argument(
        "--details",
        action="store_true",
        help="hent også navne, datoer og filstørrelser (langsommere)",
    )
    photos.add_argument(
        "--json", dest="json_output", action="store_true", help="vis JSON"
    )

    download = subparsers.add_parser(
        "download",
        parents=[common],
        help="download hele tidslinjen, et album eller én photo",
    )
    download.add_argument(
        "output",
        nargs="?",
        default="~/ProtonPhotos",
        metavar="MAPPE",
        help="lokal destinationsmappe (standard: ~/ProtonPhotos)",
    )
    source = download.add_mutually_exclusive_group()
    source.add_argument("--album", metavar="NAVN", help="download ét album")
    source.add_argument(
        "--photo", metavar="NAVN_ELLER_UID", help="download én photo"
    )
    source.add_argument(
        "--remote-path",
        metavar="STI",
        help=(
            "brugerdefineret remote-sti, f.eks. "
            "'/photos-shared-with-me/Ferie'"
        ),
    )
    download.add_argument(
        "--conflict-strategy",
        choices=("rename", "skip", "remove"),
        default="rename",
        help=(
            "håndtering af lokale filer med samme navn: "
            "rename (standard), skip eller remove (sletter den lokale fil)"
        ),
    )
    download.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="vis kun overførselsresuméet som JSON",
    )
    return parser


def _name_segment(value: str, label: str) -> str:
    if not value or not value.strip():
        raise ValueError(f"{label} må ikke være tom.")
    if any(character in value for character in ("\0", "\n", "\r")):
        raise ValueError(f"{label} må ikke indeholde NUL eller linjeskift.")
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
                "--remote-path skal være en absolut Proton Drive-sti, "
                "der begynder med '/'."
            )
        return value
    if args.album is not None:
        return f"/albums/{_name_segment(args.album, 'Albummet')}"
    if args.photo is not None:
        return f"/photos/{_name_segment(args.photo, 'Photo-navnet')}"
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
        output = Path(args.output).expanduser().resolve()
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
    raise ValueError(f"Ukendt kommando: {args.command}")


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
            f"Fejl: Kan ikke finde Proton Drive CLI'en '{command[0]}'.\n"
            f"Download den fra {CLI_DOWNLOAD_URL} og tilføj den til PATH,\n"
            "eller angiv --cli /sti/til/proton-drive.",
            file=sys.stderr,
        )
        return 127
    except PermissionError:
        print(
            f"Fejl: '{command[0]}' må ikke køres. Kontrollér filens "
            "kør-rettigheder (f.eks. chmod +x).",
            file=sys.stderr,
        )
        return 126
    except OSError as error:
        print(f"Fejl: Kunne ikke starte Proton Drive CLI'en: {error}", file=sys.stderr)
        return 1

    if result.returncode != 0:
        print(
            f"\nKommandoen fejlede med exitkode {result.returncode}.",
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
        print("\nAfbrudt.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
