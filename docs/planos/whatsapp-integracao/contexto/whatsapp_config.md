Fonte: respostas do Sr Luan na conversa (13/12/2026) + trechos verificados no projeto
(caminhos e trechos citados foram lidos em 13/12/2026).

## 1. Número dedicado (bot) — decidido

- Número do chip dedicado da AILA: **21 95956-7954**
- É um número/chip dedicado, pareado por QR code. **NÃO é o número pessoal do Sr Luan.**
- Não há porta-voz do formato interno do WhatsApp: o desenvolvedor confirma, no corpo do
  webhook (etapa 1/2), o formato exato do identificador do remetente (DDI+DDD+número, sem
  símbolos) antes de gravar a lista de autorizados.

## 2. Quem pode conversar com a AILA — decidido

- Apenas dois números:
  - Sr Luan (número pessoal dele)
  - Alice (esposa do Sr Luan) — WhatsApp **22 99258-8838**
- Qualquer outro número: mensagem **ignorada e sem resposta** (não responder "não autorizado").
- Grupos, listas de transmissão e status: **sempre ignorados.**

## 3. Número pessoal do Sr Luan — NÃO ENCONTRADO no projeto

O Sr Luan disse que o número dele "já está no sistema/contexto". Busca feita em 13/12/2026:

- `buscar_em_arquivos` por `55 21 95956-7954`, `22 99258-8838`, `Alice`, `esposa`: achou
  somente o cofre em `backups\vault_20261206_231854\` (ex.: `CONHECIMENTO-IA\Pessoas\Alice.md`),
  e nesse arquivo o campo WhatsApp da Alice está literalmente `| 📱 WhatsApp | — |`.
- Busca por padrão de telefone (`55 (DD) 9XXXX-XXXX`) no projeto: nenhum resultado útil.

**Consequência (já acordada com o Sr Luan):** a lista de autorizados fica em variável de
ambiente no `.env`, já com o número da Alice preenchido e com um item de exemplo comentado
para o número dele; ele preenche o próprio número antes de usar. O sistema deve avisar no
log, ao subir, que a lista está incompleta enquanto esse número não for preenchido.

## 4. O que a AILA faz no WhatsApp — decidido

- Texto com as **mesmas capacidades do chat web**: tools, memória do Obsidian, busca web
  (SearXNG), agentes/sub-agentes.
- **Exceções explícitas e obrigatórias (não existem e não serão implementadas):**
  - NÃO atende chamada de voz ou de vídeo;
  - NÃO faz ligação;
  - A AILA no WhatsApp apenas troca **mensagens de texto** (e áudio na fase 2).
- Essas exceções precisam aparecer também na resposta ao usuário e na documentação
  (`README.md`), para não haver confusão futura.

## 5. Risco de bloqueio — aceito pelo Sr Luan

- Sr Luan **aceita explicitamente** o risco de o WhatsApp bloquear o número dedicado.
- Mitigações que continuam valendo: número dedicado (o pessoal não é usado), sem disparo em
  massa, sem spam, sem envio para quem não pediu, delay humano entre envios e uso normal
  de conversa.

## 6. Execução sem janela — decidido

- Rodar em background/serviço no logon do Windows, **sem janela visível**.
- O Sr Luan acompanha pelo próprio celular (WhatsApp), não pelo computador.
- Ver `contexto/logon_windows.md` para o que já existe hoje de inicialização no projeto.
