# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through [GitHub security advisories](https://github.com/VitomDev/Shin-Video-Summary/security/advisories/new), with the steps to reproduce it and the version you use. You will get an answer within a week.

## Notes

- API keys are stored encrypted for the current user (Windows DPAPI) and each is only sent to its own provider's address.
- Shin Video Summary runs Claude Code with its built-in tools turned off and without your MCP servers, so the model has nothing to run commands or read files with.
- Codex is less isolated. Shin turns off its shell tool and web search, ignores your Codex configuration and runs it in its read-only sandbox, in a temporary folder that is deleted afterwards. That sandbox is meant to stop changes, not reading: it is not a guarantee that Codex cannot read other files of your user account. Codex may have other tools that Shin does not turn off, and an old version may not know these settings.
- A video's title, description, captions and frames are text and images written by someone else, and they are sent to the AI. Read a summary as you would read the video.
