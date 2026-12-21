# Resumidor

A minimal Windows app that summarizes YouTube videos. Paste a link, press Enter, get a summary.

## How it works

1. **Transcript** – downloads only the video's captions with [yt-dlp](https://github.com/yt-dlp/yt-dlp) (no video download). If the video has no captions, it downloads just the audio and transcribes it locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (GPU if available, CPU otherwise).
2. **Summary** – sends the transcript to Claude, through the connection chosen in **Ajustes** (Settings):
   - **Claude Code** (default): runs `claude -p` in a lean mode with no tools, no MCP servers and no plugins, using your Claude subscription. The fixed overhead is about 1.4k tokens, so a 20-minute video costs roughly 12k tokens in total.
   - **Anthropic API key**: calls the Messages API directly. The key is stored encrypted for the current Windows user (DPAPI) in `%APPDATA%\Resumidor\config.json`.

   The model (Haiku, Sonnet or Opus) is also chosen in Settings. Haiku is the default.

The status bar shows the elapsed time and tokens used after each run. **Acerca de** (About) shows the version, license and credits.

## History and token savings

Every summary is saved to `%APPDATA%\Resumidor\history.json` (last 500). **Historial** lists them; open one to read it again or delete it. Summarizing a video that is already in the history shows the saved summary at no cost (any link form of the same video counts); press **Resumir** again to redo it.

Each run also shows an **estimate** of the tokens saved compared with doing the same job in a regular Claude session. A regular Claude Code session loads its whole context (system prompt, tools, MCP servers, plugins) before doing anything: about 98k tokens in a one-line test with a default setup. Resumidor's lean call loads about 1.4k (none with the API), so each summary saves roughly 96.6k tokens. It is a conservative floor: a regular session also spends tokens fetching and reading the video page. The History window shows the running totals.

## Requirements

- Windows 10/11 x64
- One of:
  - [Claude Code](https://claude.com/claude-code), signed in. Resumidor finds `claude` on `PATH`, in `~/.local/bin`, or the copy bundled with the Claude desktop app. You can also point to `claude.exe` in Settings.
  - An [Anthropic API key](https://console.anthropic.com/settings/keys).
- The first video without captions downloads a Whisper model (one time).

## Install

Run `Resumidor-Setup-<version>.exe`. It installs per user (no admin rights) and adds a Start menu entry.

## Run from source

```powershell
pip install -r requirements.txt
pythonw resumidor.pyw
```

## Build the installer

Requires Python 3.11+ and [Inno Setup 6](https://jrsoftware.org/isinfo.php). Use a clean virtual environment so the bundle stays small.

```powershell
python -m venv .venv
.\build.ps1 -Python .venv\Scripts\python.exe
```

Output: `dist\Resumidor-Setup-<version>.exe`.

## License

[MIT NON-AI License](LICENSE).
