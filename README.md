MediaPlayer is a Stage 1 video player for Windows 10/11 x64 with a PySide6 interface and embedded libmpv. It assumes a current Windows installation and UTF-8 subtitles.

## Install

Download the **MediaPlayerSetup** artifact from a successful Windows workflow run and extract the ZIP. Double-click **MediaPlayerSetup.exe**. Windows SmartScreen may warn because the installer is unsigned. If you trust the build and have verified its origin, choose **More info → Run anyway** when offered.

Follow the wizard. It installs for your account and adds a Start Menu shortcut. Desktop and common video format associations are optional. Windows may still ask you to choose MediaPlayer in **Open with** or **Settings → Apps → Default apps**. No separate Python, pip or DLL installation is needed. Remove MediaPlayer through Windows Installed apps. Your settings and logs remain in `%APPDATA%\MediaPlayer`.

## Build from source

For GitHub Actions, publish the **contents** of this folder at a repository root, including `.github/workflows/build.yml`. GitHub ignores workflows nested under a project subfolder. Run **Actions → Build MediaPlayer → Run workflow** or push to `main`. The Windows job builds the installer, runs playback self-tests and checks silent installation and removal before uploading the artifact.

For a local build use 64-bit Python 3.12 or 3.13 on PATH, [Inno Setup 6.7.4](https://github.com/jrsoftware/issrc/releases/tag/is-6_7_4), and Windows tar with 7z support or an existing 7-Zip on PATH. Open Command Prompt in this folder with internet access and run

```bat
python --version
call build.bat
```

The script creates a virtual environment, installs the runtime packages and build-only PyInstaller, verifies the engine archive and DLL, and places the DLL beside `main.py`. It runs the source self-test, builds a one-folder application, checks the packaged DLL, runs the packaged self-test and compiles `dist\MediaPlayerSetup.exe`. Stop on a checksum mismatch and compare the release with the pinned hashes before making changes.

The [mpv Windows builds page](https://mpv.io/installation/) lists [shinchiro's builds](https://github.com/shinchiro/mpv-winbuild-cmake/releases/tag/20261210). This project uses the standard x86-64 development archive from that release. See [build scripts](https://github.com/shinchiro/mpv-winbuild-cmake/tree/20261210) and [mpv source at afd386480c](https://github.com/mpv-player/mpv/tree/afd386480c). The DLL archive omits license files. The build verifies the corresponding source revision's LICENSE.GPL and Copyright files and includes them in the wizard and installed as `mpv-license.txt`. Review GPL and third-party source distribution obligations before redistributing a build.

## Run

Use the Start Menu, drop files on the window, choose **Open file** or enter a direct media URL with **Open URL**. Double-click a playlist entry to play it, drag entries to reorder them, and use **Shuffle** to randomize the order after the current item. **S** asks for a screenshot folder. Use **Help → Open log folder** for the rotating `player.log`. The local settings file stores playlist paths and URLs in plain text. Avoid saving sensitive stream links.

For a source run after building, use Command Prompt in this folder

```bat
.venv\Scripts\python.exe main.py
.venv\Scripts\python.exe main.py --selftest
```

For the installed version, substitute the path to your own video

```bat
"%LOCALAPPDATA%\Programs\MediaPlayer\MediaPlayer.exe" "C:\video.mkv"
start "" /wait "%LOCALAPPDATA%\Programs\MediaPlayer\MediaPlayer.exe" --selftest
echo %ERRORLEVEL%
```

The self-test sends a generated 1080p pattern to a headless output for three seconds and reports the engine version and actual hardware decoding state. Exit code 0 indicates success. A windowed build without an attached console or redirected output writes to `%APPDATA%\MediaPlayer\selftest.log`.

Put `film.srt` beside `film.mkv` for automatic loading, or choose **Subtitles → Load subtitles**. Save Sinhala text as UTF-8. mpv checks for UTF-8 before the Windows-1252 legacy fallback. The default subtitle font is Nirmala UI.

## Shortcuts

| Key | Action |
|---|---|
| Space | Play / pause |
| Left / Right | Seek −5 / +5 seconds |
| Ctrl+Left / Ctrl+Right | Seek −30 / +30 seconds |
| Up / Down | Volume +5 / −5 |
| M | Mute |
| F or Enter | Fullscreen |
| Esc | Leave fullscreen |
| S | Screenshot |
| [ / ] | Speed −0.25× / +0.25× |
| Backspace | Reset speed to 1× |
| . / , | Step forward / back one frame |
| PageDown / PageUp | Next / previous playlist item |
| T | Always on top |
| P | Toggle playlist |
| H | Toggle hardware decoding |
| Ctrl+O / Ctrl+U | Open file / open URL |

## Known limits

- Smooth 4K or 8K depends on the codec, GPU, drivers and system. The decoder label shows the active backend. Auto-safe can fall back to software.
- Streams depend on mpv protocol support and network access. Live sources may lack seeking, duration or buffered ranges.
- Linux libmpv rendered `සිංහල` from a UTF-8 SRT in a captured 4K frame. Windows Nirmala UI rendering remains unverified.
- Windows embedding, the packaged executable and installer lifecycle have not been verified on this Linux machine.
- The player catches and logs application errors. Native crashes and driver failures can still interrupt playback.

## Roadmap

**Stage 2** includes A-B repeat, bookmarks, a 10-band equaliser, HDR tone mapping, subtitle delay and size, mini-player, M3U playlists and chapters.

**Stage 3** includes skins, video filters and effects, screen recording, 3D, TV and radio, and streaming-service integration.

mpv performs all media decoding and subtitle rendering. The Python interface supplies playback controls.
