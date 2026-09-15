# MSC Control Center — Windows

The Windows shell is a thin desktop host for the live MSC Control Center. It does not duplicate dashboard logic; it loads the same MSC gateway UI used by the Android wrapper and browser.

## Default runtime

- Default URL: `http://127.0.0.1:8010/msc`
- Saved server setting: `%APPDATA%\MSC\control-center.json`
- File ingest uses the web runtime's normal file picker.
- If MSC is unavailable at startup, the app shows a local connection screen instead of a blank WebView.

## Build

GitHub Actions builds a single-file Windows executable with PyInstaller on `windows-latest`.

```powershell
python -m pip install pyinstaller pywebview
pyinstaller --noconfirm --clean --onefile --windowed --name MSC-Control-Center --collect-all webview desktop\msc_control_center.py
```

The executable is an internal development build and is not Authenticode-signed. Windows SmartScreen may therefore show an unrecognized-app warning until a trusted code-signing certificate is added.
