# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through [GitHub security advisories](https://github.com/VitomDev/Shin-Video-Summary/security/advisories/new), with the steps to reproduce it and the version you use. You will get an answer within a week.

## Notes

- API keys are stored encrypted for the current user (DPAPI on Windows, Keychain on macOS) and each is only sent to its own provider's address.
- Shin Video Summary runs Claude Code with no tools enabled, so the model cannot run commands or read files on your computer. Codex runs in its read-only sandbox, in an empty temporary folder that is deleted afterwards, without your Codex configuration.
