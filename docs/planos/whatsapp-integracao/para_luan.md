Status: PRONTO PARA APROVAÇÃO
# WhatsApp na AILA — para o Sr Luan

## Objetivo
Conversar comigo pelo WhatsApp do celular, de graça, por um chip só meu, com a mesma
memória e as mesmas ferramentas que já uso no chat do computador.

## O que vai existir no final
- O chip dedicado **21 95956-7954** ligado à AILA por leitura de um QR code.
- Só **você** e a **Alice (22 99258-8838)** conseguem falar comigo. Qualquer outro número
fica sem resposta, e grupo eu nem leio.
- A conversa do WhatsApp fica guardada separada das conversas do chat web.
- Tudo sobe sozinho quando o computador liga, sem janela aberta; você acompanha pelo celular.

## O que eu NÃO faço no WhatsApp (não existe e não vai existir)
- Não atendo chamada de voz nem de vídeo.
- Não faço ligação para ninguém.
- Só troco mensagens de texto (e, na fase 2, mensagens de voz).

## Etapas
1. Ligar a Evolution API no Docker que já existe e parear o chip dedicado pelo QR code.
2. Receber a sua mensagem no meu servidor, aceitando só você e a Alice — ainda sem responder.
3. Responder no mesmo chat, com as mesmas ferramentas e memória, em conversa separada.
4. Subir sozinha no logon do Windows, sem janela aberta.
5. (Fase 2) Entender seus áudios, transcrevendo no próprio computador.
6. (Fase 2) Responder também em áudio, com a minha voz de sempre.

## Decisões que você já tomou (confirmadas)
- Chip dedicado 21 95956-7954, pareado por QR; seu número pessoal não é usado.
- Podem falar comigo: você e a Alice. Grupos: ignorados.
- Áudio fica para a fase 2, depois que o texto estiver redondo.
- Transcrição no próprio computador, **sem Groq** (aquela chave é de texto, não de áudio).
- Sem chamada de voz/vídeo e sem ligação: só texto (e áudio na fase 2).
- Sem janela no Windows; tudo sobe no logon e você acompanha pelo celular.
- Risco de bloqueio do chip: **aceito por você**, com chip dedicado, sem spam e sem
envio em massa.

## Decisões que dependem de você
- O seu número de WhatsApp: procurei no projeto e **não achei** (só a lista da Alice e o
do chip). Sem ele eu não responderia você. Fica numa variável de ambiente, fácil de
preencher depois.

## Riscos
- O WhatsApp pode bloquear números usados por programas não oficiais. Por isso chip
dedicado, ritmo de pessoa normal e nenhum envio em massa.
- O computador precisa estar ligado, com o Docker aberto, para eu responder.

## Como você vai saber que ficou pronto
- Etapa 1: você lê o QR e o painel mostra o chip conectado.
- Etapa 2: sua mensagem aparece registrada; a de um número estranho aparece como ignorada;
grupo nem aparece.
- Etapa 3: você escreve no WhatsApp e recebe minha resposta ali, e a conversa aparece
separada no chat web.
- Etapa 4: reinicia o computador, não abre nada, e eu ainda respondo no celular.
- Fase 2: manda um áudio e recebe a resposta (texto e, depois, também voz).

## Onde as coisas ficam
- Projeto: C:\Users\Black\Documents\aila-agente
- Plano: C:\Users\Black\Documents\aila-agente\docs\planos\whatsapp-integracao\
