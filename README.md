# Hermes Drive

Desktop client for Hermes Agent storage. Mount remote drives, browse folders, and transfer files.

Manage multiple servers from one window. Choose a default server, mark favorite volumes, and mount them automatically when you start the app. On macOS, your drives stay connected when you close the window.

## Install on macOS

Packaged builds target **Apple Silicon**. Windows, Linux, and Intel Mac builds are not yet available. The app bundles Python, Qt, and rclone. Install [FUSE-T](https://www.fuse-t.org/) separately for Finder mounting. You can browse and transfer files without it.

1. Open [GitHub Releases](https://github.com/vatagaapps/hermes-drive/releases). If no release is available, [run from source](#run-from-source).
2. Under **Assets**, download the installer (`.pkg`) or app archive (`.zip`) and its matching `.sha256` file. Keep the original filenames.
3. **Verify the checksum before opening the download.** For example, for the v0.3.0 installer, run the following in Terminal.

   ```sh
   cd ~/Downloads
   shasum -a 256 -c Hermes-Drive-v0.3.0-macos-arm64.pkg.sha256
   ```

   Substitute the version you downloaded. For the archive, use `.zip.sha256`. To verify both downloads together, save both files and `SHA256SUMS` in the same folder and run `shasum -a 256 -c SHA256SUMS`. Continue only if each file reports **OK**. If a checksum is missing or fails, download the files again from the same release.
4. Run the verified installer, or unzip the archive and move **Hermes Drive.app** to Applications. The installer checks for FUSE-T. If you install FUSE-T later, click **Check again** in Hermes Drive.

The checksums verify that the files match the release assets. They do not authenticate the publisher. Current builds lack a Developer ID signature and Apple notarization, so macOS may block them.

## Connect a server

The current connection option requires SSH access with SFTP enabled.

1. In **Hermes Servers**, click **Add…** and enter a name, host, port, and username.
2. Choose **Private key file**, **SSH agent**, or **Password**. For a private key, select a file such as `~/.ssh/id_ed25519` without the `.pub` suffix. Enter its passphrase if prompted.
3. Set **Remote folder** to the folder you want to access. A dot (`.`) selects your home folder on the server. Choose a separate empty local folder for each volume, or an available drive letter on Windows.
4. Click **Connect**. Verify the server key fingerprint with the administrator before trusting it. Hermes Drive saves the profile after a successful connection. The profile stores the key path but excludes private key contents, passwords, and passphrases.
5. Double-click a folder to open it or a file to download it. Use **Upload…** to send a file to the current folder. Choose a different name if the destination already exists.

## Mount and manage volumes

Click **Mount** to access a volume in Finder. The first local folder defaults to `~/Hermes Drive`. If the volume is missing from Finder’s sidebar, check **Finder → Settings → Sidebar → Connected servers**. Click **‹ Servers** to return to the list without unmounting the drive.

- Select a server and click **Default** to select it at startup. Click the star in **Favorites** to toggle a favorite. Create separate profiles for multiple folders on one server.
- In **Settings** (⌘,), enable mounting the default server, favorite volumes, or both. Each profile mounts once. Passwords and key passphrases are requested when needed. Cancel a prompt to skip that profile.
- To start at login, move the app to Applications and enable **Open Hermes Drive when I log in to macOS**. This manages `~/Library/LaunchAgents/app.hermesdrive.desktop.plist`.
- The red close button and ⌘W hide the window and Dock icon. Use **H → Open Hermes Drive** in the menu bar to return.
- Close files and wait for writes to finish before choosing **Unmount**. Unmount a volume before editing or removing its profile. Unmount all volumes before quitting.

Profiles and preferences are stored in `~/.hermes-drive/profile.json`. An older single-server profile becomes the default. The app does not monitor the rclone write queue. Unsaved changes may be lost if the connection drops.

## Languages

English is the default for new installations. Choose a language in **Settings**, save, then quit and reopen the app. Closing the window alone keeps the app running.

The app supports English, Russian, French, German, Brazilian Portuguese, Spanish, Japanese, Simplified Chinese, and Korean. The macOS installer uses English. Native system dialogs may follow the operating system language.

## Run from source

Install Python 3.9–3.12, OpenSSH with `ssh-keyscan`, and rclone on your PATH. Mounting requires FUSE-T on macOS, FUSE 3 on Linux, or WinFsp on Windows. Development and mounting tests currently focus on macOS Apple Silicon.

### macOS and Linux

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

Run `.venv/bin/python -m unittest` to test the app, including file transfers against a temporary local server on `127.0.0.1:23481`. Run `node installer/test.js` to check installer behavior. For the optional Finder and mounting tests, install FUSE-T and Xcode Command Line Tools, then run `TEST_MOUNT=1 TEST_FINDER=1 .venv/bin/python -m unittest`.

To build on Apple Silicon, install Xcode Command Line Tools and Node.js, then run these commands from the project root with the virtual environment above.

```sh
.venv/bin/python -m pip install pyinstaller==6.16.0
./release-mac.sh v0.3.0
```

The script downloads rclone 1.70.3, checks its SHA-256 digest, runs the tests, and writes the installer, archive, individual checksums, and `SHA256SUMS` to `dist/`. Verify installation and mounting on a clean system before publishing.

## License

Hermes Drive is available under the [MIT License](LICENSE). See [third-party notices](licenses/NOTICE.txt) for bundled components.
