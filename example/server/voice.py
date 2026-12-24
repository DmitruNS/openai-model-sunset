from openai import OpenAI

client = OpenAI()


def speak(text: str) -> bytes:
    resp = client.audio.speech.create(model="tts-1-hd", voice="alloy", input=text)
    return resp.read()
