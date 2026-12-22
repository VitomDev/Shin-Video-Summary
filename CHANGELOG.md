# Changelog

## 1.5.0 — 2026-12-23

### Removed
- macOS support and its build script: like the other Vitool Box apps, Shin Video Summary is only for Windows.
- The GitHub Actions release workflow: the installer is built with `build.ps1`.

### Fixed
- **Ask** works again on summaries without a stored transcript, and answers from the summary when the video has no transcript, without running Whisper.
- A finished summary is shown before it is saved. If the history file is locked, the app tries again for a few seconds and tells you if it could not save it. Closing with a summary still unsaved asks first.
- Half an emoji in an answer no longer stops the history from being saved.
- Settings and history are no longer replaced when their file is only locked for a moment. A damaged file is set aside as `.bad`, without bringing back old data from Destil Video, and files with a UTF-8 BOM are read.
- Deleting a summary in History no longer loses the ones finished while the window was open.
- An answer cut at the AI's limit is marked as incomplete, and an empty or refused answer is an error. Claude Code only returns the text of a cut answer in Visual mode: in Normal mode the app says that the limit was reached. Anthropic API calls allow up to 16,000 output tokens (8,000 before), because Claude's thinking counts too.
- Busy servers and dropped connections are tried again a few times. After an error, summarizing the same video again reuses the transcript and the frames, and the parts already done with the same AI and model. Turning on Whisper after an error fetches the missing transcript.
- With Claude Code installed through npm (`claude.cmd`), the instructions reach Claude whole.
- Automatic captions in the video's language are preferred to human ones in another. If the captions cannot be downloaded, Whisper is used when it is on.
- API keys are cleaned of spaces and line breaks, and never written to an error message or the log.
- Closing the app stops the work in progress and deletes its temporary files. Opening it again while it closes starts it normally.
- Only the update folders that Shin created are deleted.
- Settings and Summarize no longer freeze while the Claude or ChatGPT account is checked. Exporting to a file that cannot be written shows an error.

### Changed
- Codex runs with its shell tool and web search turned off.
- Silent installs from Vitool Box open the app again only if it was open. **Update now** always does.

## 1.4.1 — 2026-12-22

### Fixed
- Sharp icon on the taskbar and title bar: each small size is drawn on its own, snapped to whole pixels, and the window hands Windows large icons instead of the 24 px one.

## 1.4.0 — 2026-12-22

Destil Video is now **Shin Video Summary** (*shin*, 芯: the core, what matters) and joins Vitool Box. Settings and history are copied over on first launch; uninstall Destil Video afterwards.

### Added
- Choose your AI in Settings: besides Claude, your ChatGPT account (through Codex), an API key from OpenAI, Google Gemini, Mistral, DeepSeek, xAI Grok, Groq or OpenRouter, a local model with Ollama or LM Studio, or any other OpenAI-compatible server. With no model chosen, the app uses the provider's newest small model; **Show models** lists the rest.
- yt-dlp keeps itself up to date: once a day the app downloads the newest yt-dlp and yt-dlp-ejs from PyPI, checks their SHA-256 and uses them from the next video, so it keeps working when YouTube changes without waiting for a new release.
- Light or dark like Windows.
- Only one window: opening the app again brings the open one to the front.
- `vitool.json`, so Vitool Box can list, install and update the app.
- `TRADEMARKS.md`, and a notice in the installer that the app is free and only published on GitHub.

### Changed
- The installer is now `ShinSetup.exe` and the program `Shin.exe`, like the other VitomDev apps.
- The repository moved to [VitomDev/Shin-Video-Summary](https://github.com/VitomDev/Shin-Video-Summary).
- Silent installs and upgrades (from Vitool Box or from Update now) open the app again when they finish.
- The Start menu shortcut moved into its own folder, next to an uninstall shortcut.
- Uninstalling removes the settings, the history and the downloaded yt-dlp.
- Windows 10 version 1809 or newer is required.
- README rewritten in the style of the other VitomDev apps.

## 1.3.1 — 2026-12-22

### Changed
- New logo: three lines that narrow and fall into a drop, a long video distilled into what matters.

### Added
- **Update now**: when a new version is out, the Windows app downloads the installer from the GitHub release, checks its size and SHA-256, installs it and opens again. Settings and history are kept. From source or on macOS, the link opens the release page.

## 1.3.0 — 2026-12-22

Renamed from Resumidor to **Destil Video**. Settings and history are copied over on first launch.

### Added
- Welcome screen on first launch, and a **Test connection** button in Settings.
- **Cancel** a summary at any time (button or Esc).
- **Summary length** (short, normal, detailed) and **summary language** (the app's, the video's, or one of six languages).
- **Ask questions** about a summarized video, answered from its transcript and saved in the history.
- **Export** summaries to Markdown or plain text, and **search** the history.
- English interface, chosen automatically from the system language.
- Keyboard shortcuts.
- Long videos are summarized in parts and then combined.
- Clear messages for private, age-restricted, members-only, upcoming and live videos, playlists, and network errors.
- Whisper progress, GPU detection with automatic fallback to the CPU, and a note about the first model download.
- Update notice when a new release is published on GitHub.
- Error log, privacy notes, third-party license notices, and a YouTube disclaimer.
- macOS support in the code and a macOS build script (not yet tested on a Mac).
- Tests and a GitHub Actions release workflow.
- **Visual mode**: next to Summarize, choose Normal or Visual. Visual mode also looks at up to 60 frames of the video, chosen at scene changes, to summarize what is shown and not said.
- The app suggests Visual mode when a video has almost no speech (before spending tokens) or when Claude cannot tell what the video is about from the transcript.
- Sign in to Claude from the app: when Claude Code is not signed in, the app asks and opens the sign-in in the browser. Settings shows the signed-in account.

### Changed
- License changed to MIT.
- The token-savings estimate now compares against a clean Claude Code session (about 37k tokens of starting context) instead of one measured with many connectors (98k), so it holds for any setup.
- Claude Code is looked up on `PATH`, `~/.local/bin` and the npm global folder first; the copy bundled with the Claude desktop app is only a last resort.
- Redesigned main window: header with the app name and navigation (History, Settings, About), link and options in one card with labels, summaries with styled title, sections and bullets, and the summary actions (Copy, Ask, Export) grouped apart and disabled until there is a summary.
- The taskbar shows the app's icon also when it runs from source.
- Smooth mouse-wheel scrolling in the summary and in Ask.

### Fixed
- Transcribing videos without captions failed with PyAV 17 and later; PyAV is now pinned below 17.
- Whisper no longer tries the GPU when the CUDA libraries (cuBLAS 12, cuDNN 9) are missing. Before, it downloaded the 1.6 GB model, failed, and could hang on the next try.
- Fewer YouTube download errors (HTTP 403): yt-dlp now solves YouTube's challenges with yt-dlp-ejs and Deno, which ships inside the app (Node or Bun are used too if installed), and refused audio formats fall back to others.
- Claude Code calls no longer carry your CLAUDE.md, memory and environment context: about 1.2k fewer tokens per call, and no confusing instructions next to the video.

## 1.2.0 — 2026-12-21
- Summary history, free re-opening of videos already summarized, and a token-savings estimate.

## 1.1.1 — 2026-12-21
- The bottom bar is always visible, and the window size follows the screen DPI.

## 1.1.0 — 2026-12-21
- Settings to connect Claude Code or an Anthropic API key, model choice, and an About dialog with credits.

## 1.0.0 — 2026-12-21
- First version.
