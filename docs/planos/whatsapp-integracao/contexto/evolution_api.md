Fonte: pedido do Sr Luan na conversa (13/12/2026). O que NÃO está confirmado aqui está marcado NÃO VERIFICADO — eu (planejador) não consultei a documentação oficial nesta fase.

## O que o Sr Luan pediu

1. 100% gratuito, sem API oficial paga da Meta (Evolution API, Apache 2.0, ou alternativa justificada).
2. Um número de WhatsApp dedicado ao bot (não o principal dele), pareado por QR code.
3. Ele manda mensagem no WhatsApp -> AILA recebe (webhook) -> processa com o mesmo cérebro e memória (Obsidian) -> responde no mesmo chat.
4. Áudio: ele costuma usar voz; avaliar aceitar mensagem de voz (transcrição) e responder em texto e/ou áudio (TTS ElevenLabs). Se for complexo demais, propor como fase 2.
5. Segurança: só responder a números autorizados (o dele, e opcionalmente lista branca), ignorar grupos por padrão.
6. Rodar junto com a AILA no Windows, sem depender de janela aberta.

## O que se sabe da Evolution API (fora do projeto)

- É uma API open source (licença Apache 2.0, conforme o Sr Luan informou) que fala com o WhatsApp não oficial via biblioteca Baileys, e é distribuída como imagem Docker.
- O pareamento é por QR code (ou código de 8 dígitos) lido no WhatsApp do celular; a sessão fica salva em volume/banco, não em arquivo na mão.
- Recebe mensagens por webhook configurado por instância e envia mensagens por chamada HTTP autenticada com apikey.
- Precisa de banco (Postgres) para guardar instâncias/chaves — NÃO VERIFICADO qual versão atual exige o quê.

## NÃO VERIFICADO (o desenvolvedor confirma na etapa 1, na documentação oficial da imagem)

- Nome e tag exata da imagem Docker e versão a fixar.
- Variáveis de ambiente obrigatórias da imagem (chave global, URL do banco, porta).
- Formato exato do corpo do webhook (nomes dos campos de remetente, texto, tipo de mídia e id da mensagem).
- Como pedir "digitando…" e como enviar nota de voz (formato aceito: mp3/ogg).
- Se o painel de QR code vem embutido na imagem ou é à parte (a decisão do plano assume que vem; se não vier, o QR aparece num endereço local e o Sr Luan lê pelo celular — não muda o escopo).

## Alternativa (só se a Evolution API falhar)

WPPConnect ou WAHA (também não oficiais, com Docker e webhook). A troca é decisão do Sr Luan, com a arquitetura mantida: o que muda é o cliente HTTP do envio e o leitor do webhook.
