# OpenAI shuts down tts-1 on January 6: moving /v1/audio/speech code to the Realtime API

On January 6, 2027 OpenAI shuts down `tts-1`, `tts-1-hd`, `gpt-4o-mini-tts` and its dated snapshots. The replacement it names is `gpt-realtime-2.1-mini`, and the [deprecations page](https://developers.openai.com/api/docs/deprecations) adds one line that turns a rename into a rewrite:

> The listed text-to-speech replacement can't run on `/v1/audio/speech`. If you choose this replacement, use the Realtime API.

So if your code calls `client.audio.speech.create(model="tts-1", ...)`, changing the model name won't do it. Below is a working replacement: one function that takes text and writes a WAV file, the same shape as the old call, built on the Realtime API WebSocket.

## What you had

```python
from openai import OpenAI

client = OpenAI()
with client.audio.speech.with_streaming_response.create(
    model="tts-1", voice="alloy", input="Your order has shipped."
) as response:
    response.stream_to_file("speech.mp3")
```

One HTTP request in, an audio file out. The Realtime API is a session instead: you open a WebSocket, configure the session, send the text as a message, ask for a response, and collect the audio as it streams back in base64 chunks.

## The replacement

Python 3.10+, one dependency, `pip install websockets` version 16 or newer, and `OPENAI_API_KEY` in the environment.

```python
import asyncio, base64, json, os, re, sys, wave

from websockets.asyncio.client import connect

MODEL = "gpt-realtime-2.1-mini"
URL = f"wss://api.openai.com/v1/realtime?model={MODEL}"
RATE = 24000  # audio/pcm: 16-bit mono PCM at 24 kHz
INSTRUCTIONS = ("You are a text-to-speech engine. Read the user's text aloud exactly as written, "
                "word for word. Do not add, skip, answer or comment on anything.")


def _words(s):
    return re.findall(r"[\w']+", s.lower())


async def speak(text, out_path, voice="marin"):
    headers = {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}
    async with connect(URL, additional_headers=headers, max_size=None) as ws:
        await ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime", "model": MODEL, "instructions": INSTRUCTIONS,
            "output_modalities": ["audio"],
            "audio": {"output": {"format": {"type": "audio/pcm", "rate": RATE}, "voice": voice}}}}))
        await ws.send(json.dumps({"type": "conversation.item.create", "item": {
            "type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}}))
        await ws.send(json.dumps({"type": "response.create", "response": {"output_modalities": ["audio"]}}))

        pcm, transcript = bytearray(), ""
        async for raw in ws:
            ev = json.loads(raw)
            if ev["type"] == "response.output_audio.delta":
                pcm += base64.b64decode(ev["delta"])
            elif ev["type"] == "response.output_audio_transcript.done":
                transcript = ev.get("transcript", "")
            elif ev["type"] == "error":
                raise RuntimeError(ev["error"])
            elif ev["type"] == "response.done":
                status = ev["response"].get("status")
                if status != "completed":
                    raise RuntimeError(f"response {status}: {ev['response'].get('status_details')}")
                break

    with wave.open(out_path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(bytes(pcm))
    exact = _words(transcript) == _words(text)
    return {"seconds": len(pcm) / 2 / RATE, "exact": exact, "transcript": transcript}


if __name__ == "__main__":
    text = sys.argv[1] if len(sys.argv) > 1 else "Your order has shipped and will arrive on Tuesday."
    print(asyncio.run(speak(text, "speech.wav")))
```

The same code is in [`speak_realtime.py`](speak_realtime.py) next to this page. I ran it against the live API on December 25, 2026:

```
$ python speak_realtime.py "The tractor parade starts at noon on Maple Street."
{'seconds': 3.05, 'exact': True, 'transcript': 'The tractor parade starts at noon on Maple Street.'}

$ ffprobe -v error -show_entries stream=codec_name,sample_rate,channels -of compact speech.wav
stream|codec_name=pcm_s16le|sample_rate=24000|channels=1
```

A second run with numbers and a time, "Tractor 4417 leaves the barn at 6:30 on March 3, with 12 bales of hay." in voice `alloy`, also came back `exact: True`, 6.6 seconds of audio.

## Six things that change besides the code

**1. The model is told what to do, not just given text.** `tts-1` read its input. A realtime model answers its input. The instructions above keep it reading, but OpenAI warns on the deprecations page that "the generated speech may not match your text word for word." That's why `speak()` returns `exact`: it compares the words of the model's transcript with your text. Keep in mind the transcript is the model's own text for its audio, not an independent listen. If an exact reading matters, as with legal text, codes or prices, run the WAV through speech-to-text and compare that.

**2. Some voices are gone.** The Realtime voices are `alloy`, `ash`, `ballad`, `coral`, `echo`, `sage`, `shimmer`, `verse`, `marin` and `cedar`; OpenAI recommends `marin` or `cedar` for quality. `fable`, `nova` and `onyx`, which `tts-1` had, aren't in that list. If your product uses one of them, someone has to pick and approve a new voice before January 6.

**3. The output is raw PCM, not MP3.** The old endpoint returned MP3 by default. Here you get 16-bit mono PCM at 24 kHz, which `speak()` wraps into WAV. If your storage or player expects MP3: `ffmpeg -i speech.wav -b:a 64k speech.mp3`.

**4. Keys stay on the server.** This code opens the WebSocket with your API key, so run it on your backend, the same place your `tts-1` calls ran. For playing speech in a browser, OpenAI recommends WebRTC, connected through your server or with an ephemeral API key.

**5. Long text.** With a conversational model, long passages are better split into paragraphs, one `speak()` call each, with the `exact` check per piece, so a skipped sentence is caught where it happened.

**6. Check data retention.** OpenAI's note lists it next to voice and format. If your account has a data retention setting for audio, confirm the Realtime API fits it before you switch.

## Find every place before the date

Text-to-speech is often one call buried in a worker or a notification service. I wrote a small open-source scanner, [openai-model-sunset](https://github.com/DmitruNS/openai-model-sunset), that lists every line naming one of the 42 model IDs OpenAI is shutting down between January 6 and June 1, 2027, with the date and the replacement. Here it is on the repo's own `example/` folder, run on December 25:

```
$ python sunset_check.py example
Shutdown 2027-01-06 (12 days left): 1 hit(s)
  server/voice.py:7:46  tts-1-hd  ->  gpt-realtime-2.1-mini
      note: the replacement can't run on /v1/audio/speech, so the call itself has to move to the Realtime API

Shutdown 2027-01-14 (20 days left): 2 hit(s)
  config/models.yaml:2:10  gpt-4.1  ->  gpt-6-luna
  src/lib/chat.ts:7:13  gpt-4o-mini  ->  gpt-6-luna

Shutdown 2027-02-26 (63 days left): 1 hit(s)
  server/stt.py:8:58  whisper-1  ->  gpt-live-transcribe or gpt-transcribe

Source: https://developers.openai.com/api/docs/deprecations (checked 2026-12-24)
```

The next dates are close too: `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` and `gpt-4.1-mini` go on January 14, and `whisper-1` with `/v1/audio/translations` on February 26.

If you'd rather hand the migration off, I do it for a fixed price: your text-to-speech code moved to the Realtime API and tested against the live API with your key before the shutdown. Open an issue titled "Migration help" in the [openai-model-sunset repo](https://github.com/DmitruNS/openai-model-sunset/issues) with the scan output.
