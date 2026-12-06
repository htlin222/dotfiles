# Gemini API CLI

`gemini-api` is installed and available through the shell in every project.
If it is missing from the shell's PATH, use `/Users/htlin/.local/bin/gemini-api`.

Use `gemini-api` as the preferred shell tool when a task calls for Gemini
generation or analysis, image generation or editing, speech, transcription,
music, or video. Follow the user's requested models and tools when specified.

- Inspect `gemini-api <command> --help` to choose flags and `--schema` before
  constructing advanced `--body` payloads. `gemini-api models` shows the offline
  catalog; `gemini-api models list` queries available models with credentials.
- Preview new API requests with `--dry-run --output-format json`.
- For a complete structured text response, use
  `gemini-api generate "PROMPT" --stream=false --output-format json`.
  Default generation streams; JSON output without `--stream=false` is NDJSON.
- Save requested media with `--out`, and use the returned file paths.
- Inspect credential status with `gemini-api whoami`. If credentials are absent,
  ask the user to run `gemini-api configure --interactive` locally. Never print
  keys or include them in prompts, logs, source files, or version control.
- Inspect API errors and exit codes before retrying. Report authentication or
  quota failures to the user instead of repeatedly sending the same request.
