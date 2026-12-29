# Proton Photo Fetch

A small, unofficial Python command-line tool for downloading photos from Proton Drive. It uses the **official Proton Drive CLI** for sign-in, decryption, and file transfers. This program never asks for or stores your Proton password.

## Features

- Download your whole Photo timeline, an album, a single photo, or an album shared with you.
- List your albums and timeline.
- Keep existing local files by default.

**Note:** The Photo timeline can contain videos as well as photos. Both are downloaded.

## Requirements

- Python 3.9 or newer.
- [Proton Drive CLI 0.9.0 or newer](https://proton.me/download/drive/cli/index.html).
- A Proton account and access to a browser.
- On Linux: an operating system secret store, typically GNOME Keyring or KWallet through `libsecret`.

No third-party Python packages are required. The Proton Drive CLI binary is not included in this repository.

## Install Proton Drive CLI

Download the build for your operating system from the [official download page](https://proton.me/download/drive/cli/index.html). Verify its SHA-512 checksum against the value on that page before running it.

Example for Linux x64 with CLI 0.9.0:

```bash
mkdir -p ~/.local/bin
curl --fail --location https://proton.me/download/drive/cli/0.9.0/linux-x64/proton-drive \
  --output ~/.local/bin/proton-drive
chmod +x ~/.local/bin/proton-drive
```

## Quick start

Run the commands from the repository root.

If `proton-drive` is not in your `PATH`, either add `--cli /path/to/proton-drive` to each command or set its location once for the current terminal. The common options `--cli` and `--dry-run` work both before and after the subcommand:

```bash
python3 proton_photo_fetch.py --cli /path/to/proton-drive download --dry-run
python3 proton_photo_fetch.py download --dry-run --cli /path/to/proton-drive
```

To set the CLI location for the current terminal instead, run this if you installed it in `~/.local/bin`:

```bash
export PROTON_DRIVE_CLI="$HOME/.local/bin/proton-drive"
```

### 1. Sign in

```bash
python3 proton_photo_fetch.py login
```

Open the printed URL in your browser if it does not open automatically. Leave the terminal running until sign-in is confirmed.

### 2. Download your Photo timeline

```bash
python3 proton_photo_fetch.py download
```

Files are saved to `~/ProtonPhotos` by default. The official CLI creates a subdirectory for the timeline, and existing files are not overwritten by default.

## Download examples

### Choose a destination

```bash
python3 proton_photo_fetch.py download ~/Pictures/Proton
```

The destination cannot be empty or a filesystem root, such as `/` on Linux/macOS or `C:\` on Windows. This matches the official CLI's restriction.

### Download one album

```bash
python3 proton_photo_fetch.py albums
python3 proton_photo_fetch.py download ~/Pictures/Holiday --album "Holiday 2026"
```

### Download one photo

```bash
python3 proton_photo_fetch.py download ./one-photo --photo "IMG_0042.HEIC"
```

### Download an album shared with you

```bash
python3 proton_photo_fetch.py download ./shared-photos \
  --remote-path "/photos-shared-with-me/Holiday 2026"
```

To find photo names, run:

```bash
python3 proton_photo_fetch.py photos --details
```

You can use a UID instead of a name. With `--album` and `--photo`, the program automatically escapes `/` in names. For `--remote-path`, follow the official CLI's [remote path syntax](https://developer.proton.me/drive-cli/reference/paths).

## Filename conflicts

The default `--conflict-strategy` is `rename`.

| Value | Behavior |
| --- | --- |
| `rename` | Add a unique suffix without overwriting the local file. |
| `skip` | Skip the conflicting file. |
| `remove` | **Delete the local file** and download the remote version. |

The timeline can contain multiple photos with the same filename. Use `rename` to keep all of them; `skip` and `remove` may keep only one.

## Other useful commands

```bash
# Preview a download without signing in or transferring files:
python3 proton_photo_fetch.py download --dry-run

# List albums as JSON:
python3 proton_photo_fetch.py albums --json

# Download with a JSON summary:
python3 proton_photo_fetch.py download --json

# Sign out and remove the saved session:
python3 proton_photo_fetch.py logout
```

## Troubleshooting

- **CLI not found:** Check `PATH`, `--cli`, and `PROTON_DRIVE_CLI`.
- **Sign-in fails:** Run `login` again. Use the same `PROTON_DRIVE_CREDENTIALS_STORE` for sign-in and download.
- **Album or photo not found:** Check the name with `albums` or `photos --details`, or use a UID.
- **Some items fail:** The official CLI exits with code 1 and prints a summary. Read the errors before retrying.
- **Destination rejected:** Choose a non-empty folder that is not a filesystem root.

## Tests

Run the test suite from the repository root:

```bash
python3 -m unittest discover -s tests -v
```

The tests use only the Python standard library. They use a fake Proton Drive CLI, so no Proton account, sign-in, or network access is required. The end-to-end fake-CLI test runs on POSIX systems; the other tests are cross-platform.

## Documentation

- [Proton Drive CLI reference](https://developer.proton.me/drive-cli/reference)
- [Photo download command](https://developer.proton.me/drive-cli/reference/photo-download)
- [Remote path syntax](https://developer.proton.me/drive-cli/reference/paths)

This is a third-party program and is not officially supported by or affiliated with Proton.
