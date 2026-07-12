import os
import io
import edge_tts
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv

load_dotenv()  # Carrega variáveis de ambiente do arquivo .env
app = FastAPI()

VOZ_PADRAO = os.getenv("VOZ_PADRAO", "pt-BR-FranciscaNeural")
VOZES = os.getenv("VOZES")
TTS_PORT = os.getenv("TTS_PORT", 5050)
TTS_PATH = os.getenv("TTS_PATH")
TTS_HOST = os.getenv("TTS_HOST", "0.0.0.0")

@app.get("/")
def root():
    return {"status": "AILA TTS rodando", "voz": VOZ_PADRAO}


@app.get("/v1/models")
def models():
    return {"data": [{"id": "tts-1", "object": "model"}]}


@app.post("/audio/speech")
@app.post("/v1/audio/speech")
async def text_to_speech(request: Request):
    body = await request.json()
    texto = body.get("input", "")
    voz_solicitada = body.get("voice", VOZ_PADRAO)
    voz = VOZES.get(voz_solicitada, VOZ_PADRAO)
    if not texto:
        return {"error": "Nenhum texto fornecido"}
    print(f"[TTS] {voz} | {texto[:60]}...")
    buffer = io.BytesIO()
    communicate = edge_tts.Communicate(texto, voz)
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buffer.write(chunk["data"])
    buffer.seek(0)
    audio_bytes = buffer.read()
    return StreamingResponse(
        io.BytesIO(audio_bytes),
        media_type="audio/mpeg",
        headers={"Content-Disposition": "attachment; filename=speech.mp3"},
    )


def iniciar_tts():
    print(f"🔊 TTS Server iniciando na porta {TTS_PORT}...")
    uvicorn.run(app, host=TTS_HOST, port=TTS_PORT, log_level="warning")
