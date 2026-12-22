# Destil Video

A small desktop app that summarizes YouTube videos. Paste a link, press Enter, get a summary. Then ask questions about the video, export it, or find it later in your history.

![Main window](docs/main.png)

## Features

- **Summaries from the transcript.** Reads the video's captions with [yt-dlp](https://github.com/yt-dlp/yt-dlp); in Normal mode the video itself is never downloaded. Videos without captions are transcribed on your computer with [faster-whisper](https://github.com/SYSTRAN/faster-whisper).
- **Visual mode** for videos where what is shown matters: it also downloads the video at low quality, picks up to 60 frames at scene changes, and sends them with the transcript. It takes longer and uses about 2 to 3 times more tokens. If a video has almost no speech, or Claude cannot tell what it is about from the transcript, the app suggests it.
- **Short, normal or detailed** summaries, in the app's language, the video's language, or Spanish, English, French, German, Italian or Portuguese.
- **Ask about the video.** Questions are answered from the transcript.
- **History** of every summary, with search. A video you already summarized opens instantly at no cost, whatever form its link takes.
- **Export** to Markdown or plain text.
- **Long videos** are summarized in parts and then combined.
- **Your Claude, your choice:** Claude Code with your Claude account, or an Anthropic API key. Haiku, Sonnet or Opus.
- **Spanish and English** interface, keyboard shortcuts, cancel at any time.

| Settings | History | Ask |
| --- | --- | --- |
| ![Settings](docs/settings.png) | ![History](docs/history.png) | ![Ask](docs/ask.png) |

## Install

Download the installer from [Releases](https://github.com/VitomDev/destil-video/releases):

- **Windows 10/11 (x64):** `DestilVideo-Setup-<version>.exe`. Installs per user, no admin rights needed.
- **macOS:** `DestilVideo-<version>.dmg` (built by CI; see [Build](#build)).

The installer is not code-signed yet, so Windows SmartScreen may warn the first time. Choose *More info → Run anyway*.

On first launch, a welcome screen explains what the app sends where and opens Settings to connect Claude.

## Connecting Claude

Choose one in **Settings**, then press **Test connection**:

- **Claude Code** (your Claude account). Install [Claude Code](https://claude.com/claude-code) and sign in once by running `claude` in a terminal. Destil Video finds it on `PATH`, in `~/.local/bin`, in the npm global folder, or wherever you point it.
- **Anthropic API key.** Create one in the [Anthropic Console](https://console.anthropic.com/settings/keys). It is stored encrypted: with DPAPI on Windows and in the Keychain on macOS.

Check the terms of your Claude plan or API agreement for how you may use it.

## Token use and the savings estimate

Destil Video calls Claude Code in a lean mode: no tools, no MCP servers, no plugins, no CLAUDE.md and a short system prompt. A summary of a 20-minute video uses about 12k tokens, almost all of it the transcript itself.

Each summary also shows an **estimate** of the tokens saved compared with doing the same job in a regular Claude Code session. A clean Claude Code session (built-in tools only, no MCP servers or plugins) loads about 37k tokens of context before doing anything, measured with a one-line prompt; Destil Video's call loads about 0.35k (none with the API), because it also turns off your CLAUDE.md, memory and environment context, which have nothing to do with a video. So the estimate is about 36.6k tokens per summary. It is a floor: setups with connectors or plugins load much more, and a regular session also spends tokens fetching and reading the video page. The History window shows the running totals.

## Whisper and GPUs

When a video has no captions, Destil Video downloads only its audio and transcribes it locally. The first time, it downloads a model from Hugging Face:

- With an NVIDIA GPU: `large-v3-turbo` (about 1.6 GB). Requires the CUDA 12 cuBLAS and cuDNN 9 libraries on the system; otherwise it falls back to the CPU.
- Without a GPU: `small` (about 0.5 GB). Noticeably slower on long videos.

You can turn Whisper off in Settings.

## Updates

At startup the app checks GitHub for a newer release (you can turn this off in Settings). When there is one, a link appears at the bottom of the window: on Windows, *Update now* downloads the installer, checks its SHA-256, installs it and opens the app again, keeping your settings and history.

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| Enter | Summarize |
| Esc | Cancel |
| Ctrl+L | Go to the link field |
| Ctrl+S | Export |
| Ctrl+P | Ask about the video |
| Ctrl+H | History |
| Ctrl+, | Settings |
| F1 | About |

On macOS, use ⌘ instead of Ctrl.

## Privacy

Destil Video has no servers and collects no usage data. See [PRIVACY.md](PRIVACY.md) for exactly what is sent to YouTube, Anthropic, GitHub and Hugging Face, and what is stored on your computer.

## Disclaimer

Destil Video is not affiliated with, endorsed by or sponsored by YouTube, Google or Anthropic. Use it with public videos for personal use; respecting each video's rights and YouTube's terms is the user's responsibility.

## Build

Requires Python 3.11+. Use a clean virtual environment so the bundle stays small.

**Windows** (needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```powershell
python -m venv .venv
.\build.ps1 -Python .venv\Scripts\python.exe
```

**macOS:**

```bash
python3 -m venv .venv
./build_mac.sh .venv/bin/python
```

Both scripts install the dependencies, run the tests, regenerate `THIRD_PARTY_NOTICES.md` and build the installer into `dist/`. The app ships [Deno](https://deno.com) (from the `deno` package, about 40 MB in the installer) so that yt-dlp can solve YouTube's challenges without Node or Deno installed. The [release workflow](.github/workflows/release.yml) does the same on GitHub for every `v*` tag once the repository is public.

Run from source:

```powershell
pip install -r requirements.txt
python destil_video.pyw
```

Run the tests:

```powershell
python -m unittest discover -s tests -t .
```

## License

[MIT](LICENSE). Bundled third-party software is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
