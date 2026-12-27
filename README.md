# Proton Photo Fetch

A small, unofficial Python program that downloads photos from Proton Drive using the **official Proton Drive CLI**. The program never handles your Proton password: sign-in opens in your browser, and the official CLI stores the session in your operating system's credential store.

## Features

- Sign in and out through the browser.
- List albums and the photos and videos in your Photo timeline.
- Download the whole timeline, one album, one photo, or an album shared with you.
- Preserve existing local files by giving new files a unique name.

The whole Photo timeline can include videos, which are downloaded together with the photos.

## Requirements

- Python 3.9 or newer. No third-party Python packages are required.
- [Proton Drive CLI 0.9.0 or newer](https://proton.me/download/drive/cli/).
- A Proton account and access to a browser.
- On Linux, the official CLI requires a secret store, typically GNOME Keyring or KWallet through `libsecret`.

The program uses the commands documented for CLI version 0.9.0.

## 1. Install the official CLI

Download the build for your operating system from [proton.me/download/drive/cli](https://proton.me/download/drive/cli/). On Linux x64, for example:

```bash
mkdir -p ~/.local/bin
curl -L https://proton.me/download/drive/cli/0.9.0/linux-x64/proton-drive \
  -o ~/.local/bin/proton-drive
chmod +x ~/.local/bin/proton-drive
```

Ensure that `~/.local/bin` is in your `PATH`, or pass `--cli ~/.local/bin/proton-drive` in the commands below. The download page provides SHA-512 checksums, which you should verify after downloading.

## 2. Sign in

From this directory:

```bash
python3 proton_photo_fetch.py login --cli ~/.local/bin/proton-drive
```

Open the printed URL in your browser if it does not open automatically, and leave the terminal running until sign-in is confirmed. If `proton-drive` is in your `PATH`, you can omit `--cli ...` from subsequent commands.

## 3. Download photos

Download the whole Photo timeline to `~/ProtonPhotos`:

```bash
python3 proton_photo_fetch.py download --cli ~/.local/bin/proton-drive
```

Or choose a destination directory:

```bash
python3 proton_photo_fetch.py download ~/Pictures/Proton --cli ~/.local/bin/proton-drive
```

The official CLI creates a subdirectory for the timeline or album.

### Download one album

List your album names first:

```bash
python3 proton_photo_fetch.py albums --cli ~/.local/bin/proton-drive
```

Then download an album:

```bash
python3 proton_photo_fetch.py download ~/Pictures/Holiday \
  --album "Holiday 2026" --cli ~/.local/bin/proton-drive
```

### Download one photo or a shared album

```bash
python3 proton_photo_fetch.py download ./one-photo \
  --photo "IMG_0042.HEIC" --cli ~/.local/bin/proton-drive

python3 proton_photo_fetch.py download ./shared-photos \
  --remote-path "/photos-shared-with-me/Holiday 2026" \
  --cli ~/.local/bin/proton-drive
```

Use `photos --details` to list names in the timeline. A UID can also be used instead of a name. If an album or file name contains `/`, the program automatically escapes it for the official CLI.

## When files already exist

`--conflict-strategy` controls filename conflicts:

| Value | Behavior |
| --- | --- |
| `rename` | Default. Adds a unique suffix without overwriting. |
| `skip` | Skips the conflicting file. |
| `remove` | **Deletes the local file** and downloads the remote version. |

Use `rename` if the timeline can contain multiple photos with the same filename. With `skip` or `remove`, only one of them may be kept.

## Useful commands

```bash
# Show exactly what would run without changing anything:
python3 proton_photo_fetch.py download --dry-run

# Show the timeline with names and dates:
python3 proton_photo_fetch.py photos --details

# Machine-readable output:
python3 proton_photo_fetch.py albums --json
python3 proton_photo_fetch.py download ~/ProtonPhotos --json

# Sign out:
python3 proton_photo_fetch.py logout
```

You can also set `PROTON_DRIVE_CLI=/path/to/proton-drive` instead of passing `--cli` every time.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests use a fake Drive CLI and therefore require no sign-in. A real transfer requires your Proton account and is not part of the automated test suite.

## Troubleshooting

- **CLI not found:** Use `--cli /full/path/to/proton-drive`, or add its directory to `PATH`.
- **Sign-in failure:** Run `login` again. Use the same `PROTON_DRIVE_CREDENTIALS_STORE` for sign-in and download.
- **Album or photo not found:** Check the name with `albums` or `photos --details`; use a UID if necessary.
- **Partial download:** The official CLI returns exit code 1 if at least one item failed. Its error message and summary are shown directly in the terminal.

Documentation: [Drive CLI reference](https://developer.proton.me/drive-cli/reference) and [photo download](https://developer.proton.me/drive-cli/reference/photo-download).

This is a third-party program and is not officially supported by or affiliated with Proton.
