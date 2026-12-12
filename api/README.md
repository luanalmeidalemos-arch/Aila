# api

## Propósito
Interface web (FastAPI) e frontend da AILA.

## O que entra aqui
- Código da API (rotas, schemas, app FastAPI)
- Frontend estático dentro de chat/

## O que NÃO entra aqui
- Arquivos .env ou segredos
- Conhecimento pessoal
- Código do núcleo do agente (ir para core/)

## Regras de salvamento e edição
- Manter a estrutura FastAPI existente
- Frontend sempre dentro da pasta chat/
- Nunca expor credenciais em rotas ou frontend

## Áudio em mensagens de texto
- A interface converte a gravação para WAV mono de 16 kHz, formato exigido por `POST /api/chat/audio/transcribe`, e salva a gravação original por `POST /api/chat/audio` em `data/voice_messages/AAAA/MM/`.
- O chat associa a transcrição e os metadados do áudio à mensagem já salva; `GET /api/chat/audio/{arquivo}` serve o áudio somente com autenticação.
- Os arquivos não são removidos ao limpar o contexto de voz nem ao arquivar conversas.
