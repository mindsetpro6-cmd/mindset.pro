import asyncio
import hmac
import logging
import os
from functools import lru_cache

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import Response
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, Field


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mindset-voice")

MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_TEXT_LENGTH = 4000
ALLOWED_AUDIO_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/aac",
    "audio/ogg",
    "audio/webm",
}
_openai_slots = asyncio.Semaphore(4)
_client = None

app = FastAPI(
    title="MINDSET PRO Voice Service",
    version="1.0.0",
    docs_url=None,
    redoc_url=None
)


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)


async def require_voice_token(
    authorization: str | None = Header(default=None)
):
    expected = os.getenv("VOICE_SERVICE_TOKEN", "").strip()
    if len(expected) < 32:
        raise HTTPException(
            status_code=503,
            detail="Voice service authentication is not configured."
        )

    scheme, separator, supplied = (authorization or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(supplied.strip(), expected)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid voice service credentials."
        )


@lru_cache(maxsize=1)
def _model_names():
    return (
        os.getenv("OPENAI_TRANSCRIPTION_MODEL", "gpt-4o-mini-transcribe").strip(),
        os.getenv("OPENAI_SPEECH_MODEL", "gpt-4o-mini-tts").strip(),
        os.getenv("OPENAI_SPEECH_VOICE", "coral").strip()
    )


def _openai_client():
    global _client
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Voice generation is not configured."
        )
    if _client is None:
        _client = OpenAI(api_key=api_key, timeout=75, max_retries=1)
    return _client


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/v1/transcribe", dependencies=[Depends(require_voice_token)])
async def transcribe_audio(
    file: UploadFile = File(...)
):
    content_type = (file.content_type or "").lower().split(";", 1)[0].strip()
    if content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported audio format.")

    audio = await file.read(MAX_AUDIO_BYTES + 1)
    await file.close()
    if not audio:
        raise HTTPException(status_code=400, detail="The audio recording is empty.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="The recording exceeds 25 MB.")

    client = _openai_client()
    transcription_model, _, _ = _model_names()
    filename = os.path.basename(file.filename or "recording.wav")

    try:
        async with _openai_slots:
            result = await asyncio.to_thread(
                client.audio.transcriptions.create,
                model=transcription_model,
                file=(filename, audio, content_type),
                language="pt"
            )
    except OpenAIError as error:
        logger.warning("Transcription provider error: %s", type(error).__name__)
        raise HTTPException(
            status_code=502,
            detail="The transcription service could not process this recording."
        ) from error

    return {"text": str(result.text).strip()}


@app.post("/v1/speech", dependencies=[Depends(require_voice_token)])
async def synthesize_speech(payload: SpeechRequest):
    client = _openai_client()
    _, speech_model, voice = _model_names()
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Speech text cannot be empty.")

    try:
        async with _openai_slots:
            result = await asyncio.to_thread(
                client.audio.speech.create,
                model=speech_model,
                voice=voice,
                input=text,
                instructions=(
                    "Fala em português claro, com voz natural, calma e acolhedora. "
                    "Explica números e equações de forma compreensível para um aluno."
                ),
                response_format="wav"
            )
            audio = result.read()
    except OpenAIError as error:
        logger.warning("Speech provider error: %s", type(error).__name__)
        raise HTTPException(
            status_code=502,
            detail="The speech service could not generate audio."
        ) from error

    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store"}
    )
