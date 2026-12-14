@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "MPV_URL=https://github.com/shinchiro/mpv-winbuild-cmake/releases/download/20261210/mpv-dev-x86_64-20261210-git-afd386480c.7z"
set "ARCHIVE_SHA=9f7cb0c52e4e1297aa5ab2e33fe59273b81646a8d93b9361042d8d4c875d3af5"
set "DLL_SHA=0cdea144d82472c0fa7b74e6184d30cbea123d2bcad9f4f8dec9bded4fccb62a"
set "SOURCE=https://raw.githubusercontent.com/mpv-player/mpv/afd386480c"
set "GPL_SHA=edaef632cbb643e4e7a221717a6c441a4c1a7c918e6e4d56debc3d8739b233f6"
set "NOTICE_SHA=bfe9ee4cceabcb8ecbfadf208d04156f73d801e6a57369a5606bb8341e204a23"

if not defined ISCC set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" for %%I in (ISCC.exe) do set "ISCC=%%~$PATH:I"
if not exist "%ISCC%" (
    echo Inno Setup 6 is missing. Install it or put ISCC.exe on PATH.
    exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info[:2] in [(3,12),(3,13)] and sys.maxsize > 2**32 else 'Use 64-bit Python 3.12 or 3.13.')" || exit /b 1
python -m venv .venv || exit /b 1
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt pyinstaller==6.22.3 || exit /b 1
"%PY%" -m pip check || exit /b 1

if not exist build\engine mkdir build\engine
call :download "%MPV_URL%" build\engine.7z %ARCHIVE_SHA% || exit /b 1
where 7z.exe >nul 2>&1
if errorlevel 1 (
    tar.exe -xf build\engine.7z -C build\engine libmpv-2.dll || exit /b 1
) else (
    7z.exe e -y -obuild\engine build\engine.7z libmpv-2.dll || exit /b 1
)
call :verify build\engine\libmpv-2.dll %DLL_SHA% || exit /b 1
call :download "%SOURCE%/LICENSE.GPL" build\LICENSE.GPL %GPL_SHA% || exit /b 1
call :download "%SOURCE%/Copyright" build\Copyright %NOTICE_SHA% || exit /b 1
"%PY%" -c "from pathlib import Path; b=Path('build'); text='libmpv - GNU GPL version 2 or later\nSource: https://github.com/mpv-player/mpv/tree/afd386480c\nBuild: https://github.com/shinchiro/mpv-winbuild-cmake/tree/20261210\n\n'; (b/'mpv-license.txt').write_text(text+(b/'LICENSE.GPL').read_text(encoding='utf-8')+'\n'+(b/'Copyright').read_text(encoding='utf-8'),encoding='utf-8-sig')" || exit /b 1

copy /y build\engine\libmpv-2.dll libmpv-2.dll >nul || exit /b 1
"%PY%" main.py --selftest || exit /b 1
"%PY%" -m PyInstaller --noconfirm --clean --onedir --windowed --noupx --name MediaPlayer --add-binary "libmpv-2.dll:." main.py || exit /b 1
call :verify dist\MediaPlayer\_internal\libmpv-2.dll %DLL_SHA% || exit /b 1
"%PY%" -c "import subprocess; p=subprocess.run([r'dist\MediaPlayer\MediaPlayer.exe','--selftest'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45); print(p.stdout.decode(errors='replace')); raise SystemExit(p.returncode or int(b'PASS:' not in p.stdout))" || exit /b 1
"%ISCC%" installer.iss || exit /b 1
echo Created dist\MediaPlayerSetup.exe
exit /b 0

:download
curl.exe --fail --location --proto "=https" --proto-redir "=https" --retry 3 --output "%~2" "%~1" || exit /b 1
call :verify "%~2" "%~3"
exit /b %errorlevel%

:verify
"%PY%" -c "import hashlib,sys; f=open(sys.argv[1],'rb'); actual=hashlib.file_digest(f,'sha256').hexdigest(); sys.exit(0 if actual==sys.argv[2] else 'SHA-256 mismatch for '+sys.argv[1]+'. Check the release before rebuilding.')" "%~1" "%~2"
exit /b %errorlevel%
