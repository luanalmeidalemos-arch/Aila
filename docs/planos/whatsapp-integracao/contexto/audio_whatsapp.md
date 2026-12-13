Fonte: respostas do Sr Luan na conversa (13/12/2026) + trechos verificados no projeto.

## 1. Quando entra — decidido

- Áudio é **fase 2**: só começa depois que as etapas 1–4 (texto) estiverem funcionando.
- Nenhuma etapa de áudio pode ser adiantada nem misturada com as etapas de texto.

## 2. Transcrição — LOCAL, nunca Groq (decidido)

- Transcrição **local**, com `sherpa-onnx` + modelo **Nemotron**, usando o que já existe em
  `api/voice.py`.
- **NÃO usar Groq para áudio.** `CHAVE_API_GROQ` (em `config.py`, lida do `.env`) é provedor
  de **LLM de texto**, não de transcrição. Não existe transcrição pela Groq neste plano — a
  confusão precisa ficar registrada no `README.md` e no `.env.example`.
- O áudio do WhatsApp chega em ogg/opus e precisa ser **convertido com ffmpeg** para
  **WAV PCM mono 16 kHz** antes de ir para o transcritor (o transcritor recusa outro formato).

## 3. O que já existe no projeto (verificado)

- `requirements.txt` linha 17: `sherpa-onnx==1.13.8`.
- `api/voice.py`:
  - `_transcrever_wav_nemotron(audio: bytes) -> str` (linha 27) — exige WAV PCM mono 16 kHz,
    levanta `ValueError` se `sample_rate != 16000` ou se não for mono;
  - `transcrever_audio(audio: bytes, tipo_mime: str) -> str` (linha 63) — transcreve
    localmente o WAV recebido do navegador;
  - importa `core.stt.nemotron.NemotronStreamingSTT` (linha 43) e serializa o uso do modelo
    com `_NEMOTRON_LOCK` (uma instância por vez, para limitar RAM/CPU).
- `api/voice.py` linha 75: `gerar_audio_resposta(texto: str) -> bytes` — TTS ElevenLabs que
  gera e salva um **MP3** completo (usado na etapa 6 para a nota de voz).

## 4. ffmpeg — NÃO ENCONTRADO no projeto

- `buscar_em_arquivos` por `ffmpeg` em todo o projeto: **nenhum resultado** (531 arquivos).
- Ou seja: converter ogg/opus → WAV 16 kHz depende de ffmpeg instalado no Windows, e isso
  ainda **não está verificado**. A etapa de áudio começa confirmando se o `ffmpeg.exe` existe
  no PATH; se não existir, o desenvolvedor para e reporta (instalação do ffmpeg é decisão do
  Sr Luan, não do desenvolvedor).

## 5. Comportamento pedido para o áudio

- Nota de voz recebida → transcrita localmente → entra na conversa do WhatsApp como mensagem
  do Sr Luan → AILA responde o conteúdo.
- Se a transcrição falhar ou vier vazia, a AILA pede que ele escreva em texto (não inventa).
- Fase 2 de resposta falada: resposta vai como texto **e** como nota de voz com a mesma
  resposta; se a geração do áudio falhar, o texto já enviado continua valendo.
