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
