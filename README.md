# openai-model-sunset

OpenAI shuts down 42 model IDs and one endpoint between January 6 and June 1, 2027. After the date, calls to them stop working. This script lists every place in your code that names one of them, with the date and the replacement OpenAI recommends.

One Python file, no dependencies, Python 3.8 or newer.

Run against the `example/` folder in this repo, on December 24, 2026:

```
$ python sunset_check.py example

Shutdown 2027-01-06 (13 days left): 1 hit(s)
  server/voice.py:7:46  tts-1-hd  ->  gpt-realtime-2.1-mini
      note: the replacement can't run on /v1/audio/speech, so the call itself has to move to the Realtime API

Shutdown 2027-01-14 (21 days left): 2 hit(s)
  config/models.yaml:2:10  gpt-4.1  ->  gpt-6-luna
  src/lib/chat.ts:7:13  gpt-4o-mini  ->  gpt-6-luna

Shutdown 2027-02-26 (64 days left): 1 hit(s)
  server/stt.py:8:58  whisper-1  ->  gpt-live-transcribe or gpt-transcribe

Source: https://developers.openai.com/api/docs/deprecations (checked 2026-12-24)
```

## What changes on each date

| Shutdown | Models and endpoints | Replacement | How much work |
|---|---|---|---|
| Jan 6, 2027 | `tts-1`, `tts-1-hd`, `gpt-4o-mini-tts` and its dated snapshots | `gpt-realtime-2.1-mini` | The replacement can't run on `/v1/audio/speech`. Text-to-speech code has to be rewritten for the Realtime API. |
| Jan 14, 2027 | `gpt-4o`, `gpt-4o-mini`, `gpt-4.1`, `gpt-4.1-mini` and their dated snapshots | `gpt-6-luna` | Usually a model name change, then re-checking prompts, output format and cost. |
| Jan 20, 2027 | `gpt-realtime`, `gpt-4o-realtime`, `gpt-realtime-mini`, `gpt-4o-mini-realtime`, `gpt-audio`, `gpt-4o-audio`, `gpt-audio-mini`, `gpt-4o-mini-audio` and their dated snapshots | `gpt-realtime-2.1`, `gpt-realtime-2.1-mini`, `gpt-audio-1.5` | Voice products. Test the voice flow again after the switch. |
| Jan 20, 2027 | `gpt-4o-mini-transcribe-2025-03-20` | `gpt-4o-mini-transcribe-2025-12-15` | That replacement itself shuts down on Feb 26, 2027. Move straight to `gpt-live-transcribe` or `gpt-transcribe` and migrate once. |
| Feb 1, 2027 | `gpt-5.5-cyber-preview` | the most capable cyber model available to you | Switch to the cyber model your account has access to. |
| Feb 10, 2027 | `gpt-image-2`, `gpt-image-2-2026-04-21` | `gpt-image-2.6-sunburst` or `gpt-image-2.6-flare` | Image generation. Compare output on your own prompts before switching. |
| Feb 26, 2027 | `whisper-1`, `gpt-4o-transcribe`, `gpt-4o-mini-transcribe`, `gpt-4o-mini-transcribe-2025-12-15`, `gpt-4o-transcribe-diarize`, endpoint `/v1/audio/translations` | `gpt-live-transcribe` or `gpt-transcribe`; `/v1/realtime/translations` | Speech-to-text. Translation calls move to a different endpoint. |
| Apr 1, 2027 | `gpt-5.3-codex`, `gpt-5.1`, `gpt-5.4-nano` and their dated snapshots | `gpt-6.2-sol` (`gpt-5.3-codex`, `gpt-5.1`), `gpt-6-luna` (`gpt-5.4-nano`) | Usually a model name change. |
| Jun 1, 2027 | `gpt-realtime-2`, `gpt-live-1` | `gpt-realtime-2.1`, `gpt-live-1.1` | Voice products. |

The full list with every snapshot is in `MODELS` at the top of `sunset_check.py`. It holds every row of the model table under "Upcoming deprecations" on [OpenAI's deprecations page](https://developers.openai.com/api/docs/deprecations) as of December 24, 2026. If the page changes, open an issue and I'll update the table.

Text-to-speech is the one rewrite on January 6. [docs/tts-1-to-realtime.md](docs/tts-1-to-realtime.md) walks through moving `/v1/audio/speech` code to the Realtime API, with a replacement tested against the live API in [docs/speak_realtime.py](docs/speak_realtime.py).

One item on that page can't be found by reading code: from January 11, 2027, GPT-5.2, GPT-5.4 and GPT-5.4 mini with EU data residency stop accepting `service_tier` `fast` or `priority`. If you use EU data residency, check your request settings by hand.

## Usage

```
python sunset_check.py                 # scan the current folder
python sunset_check.py src config      # scan several paths
python sunset_check.py . --json        # machine-readable output
python sunset_check.py . --fail-within 30   # exit 1 if anything shuts down within 30 days
```

It reads source, config and docs files (`.py`, `.ts`, `.go`, `.yaml`, `.env`, `.ipynb` and others) and skips `node_modules`, `vendor`, virtualenvs and build folders. Model names stored only in a database or in environment variables on a server won't show up, so check those by hand.

Preview names like `gpt-4o-realtime-preview-2024-12-17` are reported under their family (`gpt-4o-realtime`).

### In CI

```yaml
# .github/workflows/openai-sunset.yml
name: openai-sunset
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: curl -fsSLO https://raw.githubusercontent.com/DmitruNS/openai-model-sunset/main/sunset_check.py
      - run: python3 sunset_check.py . --fail-within 30
```

## Tests

```
python -m unittest -v test_sunset_check
```

## Need it done before the date?

If the scan shows text-to-speech or transcription code, that part is a rewrite, not a rename. I can do this migration for a fixed price: your code moved to the replacement models, tested against the live API with your key, before the shutdown date. Open an issue titled "Migration help" with the scan output, and I'll reply with a price and a date.

Fixed prices, the $49 audit and how ordering works are on one page: https://crewzo.dev/sunset/

## License

MIT
