<p align="center"><img src="assets/icon.png" width="96" alt="Shin Video Summary"></p>

# 💧 Shin Video Summary — YouTube Summaries with Claude
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A small desktop app that summarizes YouTube videos.  
Paste a link, press Enter, and get the gist in seconds. Then ask questions about the video, export the summary, or find it later in your history.

<p align="center"><img src="docs/main.png" width="560" alt="Shin Video Summary"></p>

> 🤖 **Uses AI, needs Claude, works online.** Unlike the other Vitool Box apps, Shin Video Summary is not offline: it sends the video's transcript to Anthropic's Claude, with your own Claude account (through Claude Code) or your own API key. See [what is sent where](PRIVACY.md).

> ⚠️ **Legal Disclaimer**

This project was created for **personal use**. Shin Video Summary is not affiliated with, endorsed by or sponsored by YouTube, Google or Anthropic.  
Use it with public videos; respecting each video's rights and YouTube's Terms of Service is your responsibility.

---

## 🚀 Features

- Summaries from the transcript: reads the video's captions; the video itself is never downloaded
- Videos without captions are transcribed on your computer with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (GPU if available, CPU otherwise)
- **Visual mode** for videos where what is shown matters: also looks at up to 60 frames picked at scene changes. Suggested automatically when a video has almost no speech
- Short, normal or detailed summaries, in the app's language, the video's language, or Spanish, English, French, German, Italian or Portuguese
- **Ask about the video**: questions answered from its transcript, saved with the summary
- **History** with search. A video you already summarized opens instantly and costs no tokens, whatever form its link takes
- Export to Markdown or plain text; long videos are summarized in parts and then combined
- Your Claude, your choice: Claude Code with your Claude account, or an Anthropic API key. Haiku, Sonnet or Opus
- Lean Claude calls: about 12k tokens for a 20-minute video, and an estimate of how much a regular Claude Code session would have spent
- yt-dlp keeps itself up to date every day, so it keeps working when YouTube changes
- Clear error messages (private, age-restricted, members-only, live, playlist, no connection…) and cancel at any time
- Light or dark like Windows, in Shin orange; Spanish and English interface; keyboard shortcuts

| History | Ask |
| --- | --- |
| ![History](docs/history.png) | ![Ask](docs/ask.png) |

---

## 📦 Install

Download `ShinSetup.exe` from [Releases](https://github.com/VitomDev/Shin-Video-Summary/releases/latest) and run it.

> 🧰 **Recommended:** install it with [Vitool Box](https://github.com/VitomDev/Vitool-Box), which keeps all VitomDev apps in one place and installs or removes them with a switch.

- Per-user install, no admin rights and no Python needed
- Upgrading keeps your settings and history; uninstalling removes them
- On first launch, a welcome screen explains what is sent where and opens Settings to connect Claude

### Connecting Claude

Choose one in **Settings**, then press **Test connection**:

- **Claude Code** (your Claude account): install [Claude Code](https://claude.com/claude-code). If it is not signed in, Shin Video Summary opens the sign-in for you
- **Anthropic API key**: create one in the [Anthropic Console](https://console.anthropic.com/settings/keys). It is stored encrypted for your Windows user

Check the terms of your Claude plan or API agreement for how you may use it.

---

## 🖱️ Usage

| Action | How |
| --- | --- |
| Summarize | Copy a YouTube link (it pastes itself when the app opens), then **Summarize** or `Enter` |
| Change length or mode | **Length** (short, normal, detailed) and **Mode** (Standard or Visual) above the summary |
| Ask about the video | **Ask** or `Ctrl+P` |
| Copy or export | **Copy**, or **Export** (`Ctrl+S`) to Markdown or text |
| Open an earlier summary | **History** (`Ctrl+H`): search, double-click to open, `Del` to delete |
| Redo a summary | Press **Summarize** again on a video that came from the history |
| Cancel | `Esc` |
| Settings / About | `Ctrl+,` / `F1` |

### Whisper and GPUs

When a video has no captions, Shin Video Summary downloads only its audio and transcribes it locally. The first time, it downloads a model from Hugging Face: `large-v3-turbo` (about 1.6 GB) with an NVIDIA GPU and the CUDA 12 libraries, `small` (about 0.5 GB) otherwise. You can turn Whisper off in Settings.

### Tokens and the savings estimate

Shin Video Summary calls Claude Code in a lean mode: no tools, no MCP servers, no plugins and no CLAUDE.md. A clean Claude Code session loads about 37k tokens of context before doing anything; Shin Video Summary's call loads about 0.35k (none with the API). So each summary shows an estimate of about 36.6k tokens saved. It is a floor: setups with connectors or plugins load much more. The History window shows the running totals.

---

## ⚡ Performance

Measured on the development PC (Windows 11), with the window open and idle:

| | |
| --- | --- |
| Idle CPU (60 s, window open) | ~0 s |
| Memory, window open | 59 MB working set, 33 MB private |
| Idle threads | 3 |
| Installer / installed size | 106 MB / 379 MB (includes Python, Whisper, yt-dlp and Deno) |
| Summary of a 21-minute video | ~10 s, ~12k tokens (Haiku, Standard mode) |

Shin Video Summary only runs while its window is open: no tray icon, no background service, nothing at startup.

---

## 🔧 Build

Requirements: Python 3.11+ and Inno Setup 6 (`winget install JRSoftware.InnoSetup`). Use a clean virtual environment so the bundle stays small.

```powershell
python -m venv .venv
.\build.ps1 -Python .venv\Scripts\python.exe
```

It installs the dependencies, runs the tests in `tests/`, regenerates `THIRD_PARTY_NOTICES.md`, builds the app with PyInstaller and writes the installer to `dist/`. On macOS, `./build_mac.sh .venv/bin/python` builds a `.dmg` (not tested on a Mac yet).

Run from source: `pip install -r requirements.txt`, then `python shin.pyw`. Run the tests: `python -m unittest discover -s tests -t .`

---

## 📚 Dependencies

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [yt-dlp-ejs](https://github.com/yt-dlp/ejs) — video details, captions and audio from YouTube
- [Deno](https://deno.com) — solves YouTube's challenges for yt-dlp (shipped inside the app)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [CTranslate2](https://github.com/OpenNMT/CTranslate2), [PyAV](https://github.com/PyAV-Org/PyAV) — local transcription
- [Claude Code](https://claude.com/claude-code) or the [Anthropic API](https://docs.anthropic.com) — the summaries (not bundled)

See [third-party notices](THIRD_PARTY_NOTICES.md) for licenses.

---

## 🪟 Compatibility

Windows 10 (version 1809 or newer) and Windows 11, 64-bit.

---

## 🧪 Project Status

✅ Stable.  
This project is fully functional as-is and ready to use.
Future updates to improve features or the interface are not ruled out.

---

## 📄 License

[MIT](LICENSE) © VitomDev

The names and logos are not covered by the license: see [TRADEMARKS.md](TRADEMARKS.md). 💸 Shin Video Summary is free: if you paid for it, you were scammed. Get it only from GitHub or Vitool Box.

---

## 📲 Contact

Feel free to reach out or follow me:

- 🐙 GitHub: [@VitomDev](https://github.com/VitomDev)
- 🐦 Twitter/X: [@VitomDev](https://twitter.com/VitomDev)
- 🎮 Twitch: [@VitomDev](https://www.twitch.tv/VitomDev)
- 💼 LinkedIn: [VitomDev](https://www.linkedin.com/in/víctor-escós-batalla/)
