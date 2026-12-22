# Privacy

Shin Video Summary runs on your computer. It has no servers, no accounts and no analytics.

## What leaves your computer

| Sent to | What | When |
| --- | --- | --- |
| YouTube | Requests for the video page, its captions and, when there are no captions, its audio. In Visual mode, also the video at low quality (360p) | Every summary |
| The AI you choose (Anthropic, OpenAI, Google, Mistral, DeepSeek, xAI, Groq, OpenRouter or your own server) | Video title, channel, duration, the first 800 characters of the description, the transcript, and your questions. In Visual mode, also up to 60 frames of the video (640 px wide JPEG images) | Every summary and question |
| GitHub | A request for the latest release version, and the new installer when you choose *Update now* | At startup, if *Tell me about new versions* is on |
| PyPI | A request for the latest yt-dlp and yt-dlp-ejs versions, and their download when newer | Once a day, while the app is open |
| Hugging Face | A request to download the Whisper model | The first time a video without captions is transcribed |

What the provider does with the data depends on how you connect: the terms of your Claude or ChatGPT account when you use Claude Code or Codex, or your API agreement when you use an API key. With Ollama or LM Studio the model runs on your computer and nothing is sent out.

## What is stored on your computer

In the data folder (`%APPDATA%\Shin Video Summary` on Windows, `~/Library/Application Support/Shin Video Summary` on macOS):

- `config.json`: your settings. API keys are encrypted with DPAPI on Windows and kept in the Keychain on macOS.
- `history.json`: your summaries, their transcripts and your questions (last 500). Delete entries in the History window, or delete the file.
- `app.log`: an error log, up to about 3 MB, for troubleshooting. It never contains your API key.

In Visual mode the video is downloaded to a temporary folder and deleted as soon as its frames are taken; the frames are not stored.

The up-to-date copy of yt-dlp is kept in `%LOCALAPPDATA%\Shin Video Summary` (`~/Library/Caches/Shin Video Summary` on macOS).

Uninstalling the app on Windows deletes both folders, with your settings and history.
