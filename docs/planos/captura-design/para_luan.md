Status: PRONTO PARA APROVAÇÃO
# Captura visual de sites — para o Sr Luan

## O que você pediu
Guardar o "DNA visual" de um site (ou de um print) num formato sempre igual,
lido direto do navegador, para depois criar algo diferente com a mesma
qualidade — sem clonar e sem adivinhar cor de imagem.

## O que ficou decidido com você hoje
- Navegador: Playwright do Python, dentro do próprio programa — a opção firme
  que você pediu. Instala uma vez: `playwright`, `Pillow` e o Chromium (~130 MB).
- O navegador do MCP continua sendo o meu (abrir, clicar, logar); o Python é o
  que repete e mede.
- A captura gasta pouco da minha memória de conversa: recebo só um resumo de
  ~10 linhas; o JSON completo nunca entra no contexto.
- Site que pede login não vira captura: registro "precisa_interacao" e sigo com
  você pelo MCP.
- Captura por print é análise, não roubo de cor: primeiro o laudo (que página é,
  que negócio parece, o que puxa o olho, clima, o que tem de novo), depois os
  números; cores medidas pixel a pixel; o não medido vem marcado ESTIMADO.

## O que vai existir no final
- `docs\capturas_design_paginas\AAAA-MM-DD_nome\` (ao lado de `docs\planos\`) com os 7 itens sempre iguais: identidade, tokens,
  tecnologias, estrutura com wireframe, movimento, resumo em português e prints
  em 1440, 768 e 390.
- Campo obrigatório faltando = captura recusada com o nome do campo; nunca uma
  pasta pela metade.
- `docs\capturas_design_paginas\INDICE.md` listando tudo o que já foi capturado e o diferencial.
- A skill é minha; o dev_front só recebe depois o `design.json` fechado.

## Etapas
1. Pasta de capturas, índice e as consultas ("o que já capturei").
2. Instalar o motor e capturar um site: cores, fontes, espaçamentos, sombras,
   tecnologias e os três prints.
3. Completar: mapa das seções, wireframe, movimento e o resumo.
4. Captura a partir de um print: laudo contextual e depois a tradução técnica.
5. A skill da AILA e o teste de ponta a ponta, do pedido ao arquivo pronto.

## Decisões que dependem de você
- Só uma: aprovar a instalação do motor (`playwright` + `Pillow` + Chromium,
  ~130 MB) e a implementação nas 5 etapas. Nada mais está em aberto.

## Como você vai saber que ficou pronto
- Você diz "captura o DNA visual desse site: <endereço>" e, sem explicar mais
  nada, aparece a pasta nova com os 7 itens e os prints nos três tamanhos.
- No `design.json`, as cores e fontes são as mesmas que você vê na página.
- Você me manda um print e recebe primeiro o laudo escrito, depois os números.
- Uma captura com um campo apagado é recusada, dizendo o campo.

## Riscos
O Chromium é download à parte (~130 MB) e precisa de internet uma vez. Sites que
só mostram conteúdo ao rolar, ou que bloqueiam robô, podem sair incompletos na
primeira versão.

## Onde as coisas ficam
- Projeto: C:\Users\Black\Documents\aila-agente
- Capturas: C:\Users\Black\Documents\aila-agente\docs\capturas_design_paginas\
- Plano: C:\Users\Black\Documents\aila-agente\docs\planos\captura-design\
