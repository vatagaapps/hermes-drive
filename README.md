# Hermes Drive

Desktop client for Hermes Agent storage. Mount remote drives, browse folders, and transfer files.

Manage multiple servers from one window. Choose a default server, mark favorite volumes, and mount them automatically when you start the app. On macOS, your drives stay connected when you close the window.

## Install on Windows x64

The Windows build targets 64-bit Windows 10 and 11. Choose the **setup EXE** for a per-user installation with a Start menu shortcut, or the **portable ZIP** to run without installing. Python, Qt and rclone are bundled. Both variants keep preferences in `%USERPROFILE%\.hermes-drive`.

1. Download the Windows asset and its matching `.sha256` file. Use PowerShell in your download folder to verify the checksum before opening it. Replace the example filename with your download.

   ```powershell
   $file = 'Hermes-Drive-v0.5.0-windows-x64-setup.exe'
   $expected = ((Get-Content -LiteralPath "$file.sha256" -Raw -ErrorAction Stop) -split '\s+')[0]
   if ((Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) {
       throw 'Checksum mismatch. Do not open this download.'
   }
   ```

2. Run the installer, or extract the **entire** ZIP and open **Hermes Drive.exe** alongside its `_internal` folder. Builds are not Authenticode-signed. Windows may display a publisher warning.
3. Enable **OpenSSH Client** under Windows Optional Features if it is missing. Install [WinFsp](https://winfsp.dev/rel/) separately to mount drives in File Explorer. You can browse and transfer files without WinFsp.
4. Run Hermes Drive as your normal desktop user. Click **Add…**, enter your server details, and choose an unused drive letter such as `H:`. Click **Connect** and then **Mount**. Use **Open drive** to open File Explorer.

Close files and unmount drives before quitting or uninstalling. When a system tray is available, closing the window keeps the app running. Select **Quit Hermes Drive** in the tray menu to exit.

### Build on Windows

Use PowerShell 7, x64 Python 3.12, Inno Setup 6, and OpenSSH Client. From the repository root in an activated virtual environment, run the following commands. The build downloads rclone and verifies its SHA-256 digest.

```powershell
python -m pip install -r requirements.txt pyinstaller==6.16.0 pillow
./windows/build.ps1 -Tag v0.5.0
```

The installer, portable ZIP and checksums are written to `dist/windows/`. On a test machine with WinFsp installed, set `$env:TEST_MOUNT='1'` before building to test mounting with a temporary local server.

## Install on Linux

In the Linux development build, choose **Add…** and select **SSH**, **Nous Portal** or **Hermes Agent (Self-Hosted)**. Portal opens the default browser via xdg-open and saves agent sessions through Secret Service (secret-tool). For self-hosted agents use an HTTPS Dashboard URL and enter your password on each connection. Both web connections support in-app transfers up to 16 MiB per file. Mounting requires SSH.


Choose a package for your distribution and CPU. Run `uname -m` to check the architecture. GitHub Actions builds the Linux packages. Interactive desktop mounting still needs validation.

| CPU | Debian 13 (APT) | RHEL (DNF, preview) |
| --- | --- | --- |
| x86-64 | `amd64.deb` | `x86_64.rpm` |
| ARM64 | `arm64.deb` | `aarch64.rpm` |

Each package bundles rclone and uses the distribution's Python 3, PySide6 (6.5 or newer), OpenSSH client, FUSE 3 and desktop utilities. If your distribution does not provide the required packages, use the source installer below.

Download the package and its matching `.sha256` file from the same release. Run the commands from the download directory. Substitute your version and architecture. **Stop if verification fails.** These preview packages have no distribution signing key.

### Debian

```sh
file=hermes-drive-0.5.0-1.amd64.deb
sha256sum -c "$file.sha256" && sudo apt install "./$file"
```

### RHEL (RPM preview)

Installation on RHEL has not been verified. Check that your enabled repositories provide Python 3.9 or later, `python3-pyside6` 6.5 or later, `openssh-clients`, `fuse3`, and `xdg-utils`. If DNF cannot resolve these dependencies, use the [source installer](#per-user-installation-from-source).

```sh
file=hermes-drive-0.5.0-1.x86_64.rpm
sha256sum -c "$file.sha256" && sudo dnf install "./$file"
```

Launch **Hermes Drive** from the applications menu or run `hermes-drive`. Use **Open drive** to browse a mounted folder in the default file manager. Mounting requires `fusermount3` and access to `/dev/fuse`. Browsing and transfers work without a mount. The tray icon requires a desktop with system tray support. Settings can enable login startup through the XDG autostart directory.

### Per-user installation from source

On an x86-64 or ARM64 desktop, use Python 3.9–3.13 with venv, pip and the Qt runtime libraries for your display server. For example, on Ubuntu 24.04 install the prerequisites with `sudo apt install python3-venv openssh-client fuse3 xdg-utils libxcb-cursor0 libegl1 libgl1 libxkbcommon-x11-0`.

For the project source archive and matching checksum, run the following in the download directory.

```sh
sha256sum -c hermes-drive-0.5.0.tar.gz.sha256 &&
  tar -xzf hermes-drive-0.5.0.tar.gz &&
  cd hermes-drive-0.5.0 &&
  python3 linux/install.py
```

From a Git checkout, run `python3 linux/install.py` at the repository root. Run this installer as your normal user. It creates a private virtual environment in `~/.local/lib/hermes-drive`, installs dependencies from PyPI, downloads the checksum-verified rclone binary, and adds a desktop entry. An internet connection is required. Start with `~/.local/bin/hermes-drive`. Disable login startup before uninstalling. The settings and server profiles remain in `~/.hermes-drive`.

### Build Linux packages

With Python 3.9+ and nFPM 2.49.2 on PATH, run `python3 linux/build.py 0.5.0` from the project root. The builder verifies both rclone downloads and writes four packages, a source archive, individual checksums and `SHA256SUMS` to `dist/linux/`. Verify the full set with `cd dist/linux && sha256sum -c SHA256SUMS`.

## Install on macOS

The macOS client targets **Apple Silicon with macOS 13 or later**. Its Swift and AppKit interface uses native windows, menus, file dialogs and SF Symbols. A bundled Python helper handles connections, Keychain access and rclone over private pipes. Only the Linux and Windows clients use Qt. Install [FUSE-T](https://www.fuse-t.org/) separately for Finder mounting. You can browse and transfer files without it.

1. Open [GitHub Releases](https://github.com/vatagaapps/hermes-drive/releases). If no release is available, [run from source](#run-from-source).
2. Under **Assets**, download the macOS disk image (`.dmg`) and the matching `.dmg.sha256` file. Keep both filenames unchanged.
3. **Verify the checksum before opening the image.** Replace the example version with the version you downloaded.

   ```sh
   cd ~/Downloads
   shasum -a 256 -c Hermes-Drive-v0.6.0-macos-arm64.dmg.sha256
   ```

   Continue only if the image reports **OK**. If verification fails, download both files again from the same release.
4. Open the DMG, drag **Hermes Drive** to **Applications**, then eject the image and open the app from Applications. Dragging the app does not install or check FUSE-T. Hermes Drive checks for FUSE-T at launch and before mounting.

The checksums verify that the files match the release assets. They do not authenticate the publisher. Current builds lack a Developer ID signature and Apple notarization, so macOS may block them.

## Connect a server

### Nous Portal on macOS

Choose **+ → Nous Portal**, authorize Nous Portal in your default browser, choose an agent and confirm file access. The first connection may require a second browser approval for the selected machine. Saved cloud profiles use macOS Keychain for the agent session. Removing a profile also removes its saved session. Cloud files are available inside the client, with a 16 MiB per-file transfer limit. Finder mounting is currently available for SSH profiles only.

### SSH

The server must allow SSH access with SFTP enabled.

1. In **Hermes Agent Servers**, click **Add…** and enter a name, host, port, and username.
2. Choose **Private key file**, **SSH agent**, or **Password**. For a private key, select a file such as `~/.ssh/id_ed25519` without the `.pub` suffix. Enter its passphrase if prompted.
3. Set **Remote folder** to the folder you want to access. A dot (`.`) selects your home folder on the server. Choose a separate empty local folder for each volume, or an available drive letter on Windows.
4. Click **Connect**. Verify the server key fingerprint with the administrator before trusting it. Hermes Drive saves the profile after a successful connection. The profile stores the key path but excludes private key contents, passwords, and passphrases.
5. Double-click a folder to open it or a file to download it. Use **Upload…** to send a file to the current folder. Choose a different name if the destination already exists.

## Mount and manage volumes

Click **Mount** to access a volume in your file manager. On macOS, the volume appears in Finder. The first local folder defaults to `~/Hermes Drive`. If the volume is missing from Finder’s sidebar, check **Finder → Settings → Sidebar → Connected servers**. Click **‹ Servers** to return to the list without unmounting the drive.

- Select a server and click **Default** to select it at startup. Click the star in **Favorites** to toggle a favorite. Create separate profiles for multiple folders on one server.
- In **Settings** (⌘,), enable mounting the default server, favorite volumes, or both. Each profile mounts once. Passwords and key passphrases are requested when needed. Cancel a prompt to skip that profile.
- To start at login, move the app to Applications and enable **Open Hermes Drive when I log in to macOS**. This manages `~/Library/LaunchAgents/app.hermesdrive.desktop.plist`.
- The red close button and ⌘W hide the window and Dock icon. Use the drive icon and **Open Hermes Drive** in the menu bar to return.
- Close files and wait for writes to finish before choosing **Unmount**. Unmount a volume before editing or removing its profile. Unmount all volumes before quitting.

Profiles and preferences are stored in `~/.hermes-drive/profile.json`. An older single-server profile becomes the default. The app does not monitor the rclone write queue. Unsaved changes may be lost if the connection drops.

## Languages

English is the default for new installations. Choose a language in **Settings** and click **Save**. The interface updates immediately without disconnecting mounted drives.

The app supports English, Russian, French, German, Brazilian Portuguese, Spanish, Japanese, Simplified Chinese, and Korean. Native system dialogs may follow the operating system language.

## Run from source

Install Python 3.9–3.12, OpenSSH with `ssh-keyscan`, and rclone on your PATH. Mounting requires FUSE-T on macOS, FUSE 3 on Linux, or WinFsp on Windows. Development and mounting tests currently focus on macOS Apple Silicon.

### macOS

Install Xcode Command Line Tools. Place the verified Apple Silicon rclone binary at `.venv/bin/rclone`. The launcher compiles Swift, packages the helper and opens the application.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install pyinstaller==6.16.0
./Hermes\ Drive.command
```

### Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

## Test and build

Run `.venv/bin/python -m unittest` to test the app, including file transfers against a temporary local server on `127.0.0.1:23481`. Run `./test-native.sh` after building the macOS app to check its native interface. For the optional Finder and mounting tests, install FUSE-T and Xcode Command Line Tools, then run `TEST_MOUNT=1 TEST_FINDER=1 .venv/bin/python -m unittest`.

To build on Apple Silicon, install Xcode Command Line Tools. Install the Qt test dependencies with `.venv/bin/python -m pip install -r requirements.txt`, then run these commands from the project root with the virtual environment above.

```sh
.venv/bin/python -m pip install pyinstaller==6.16.0
./release-mac.sh v0.6.0
```

The script downloads rclone 1.70.3, checks its SHA-256 digest, runs the tests, and writes the DMG, its SHA-256 file and `SHA256SUMS` to `dist/`. Only the image and checksums are published for macOS. For local testing, `./build-rc-mac.sh` keeps a standalone `Hermes Drive RC.app` beside the image in the RC directory. Verify installation and mounting on a clean system before publishing.

## License

Hermes Drive is available under the [MIT License](LICENSE). See [third-party notices](licenses/NOTICE.txt) for bundled components.
