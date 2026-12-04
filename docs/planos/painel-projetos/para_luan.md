Status: CONCLUÍDO (03/12/2026)
# Painel de Projetos — para o Sr Luan

## O que você pediu
A aba "Projetos" hoje só mostra "EM BREVE". Ela vai mostrar, num card por projeto, o
status do plano, o que já foi escrito, se o código existe no disco e quando você mexeu
nele — só leitura, nada editado pela tela.

## O que vai existir no final
- Uma grade de cards, um por projeto, com nome, etiqueta de status, barrinha dos
  documentos do plano, "última atividade há X dias", nº de arquivos e linguagem.
- Etiqueta verde (pronto para aprovação), âmbar (rascunho), cinza (aguardando ou sem
  plano); selo "legado" quando o código do projeto está na pasta antiga.
- Botão "Abrir" com painel lateral mostrando o plano e o que falta.
- Aviso com "Tentar de novo" quando a API estiver desligada.
- Projetos NOVOS passam a nascer em `C:\Users\Black\Documents\aila-agente\Projetos`
  (a pasta existe e está vazia). `C:\Users\Black\Documents\LUAN\Projetos` fica só como
  legado — nada é movido, copiado ou apagado nesta entrega.
- Mesmo projeto nas duas pastas: aparece uma vez, o da pasta nova, com selo de cópia no
  legado. A AILA aparece uma vez, apontando para `C:\Users\Black\Documents\aila-agente`.
- Pasta que não abrir vira aviso na tela; o resto da lista continua.

## Etapas
1. A API lê as duas pastas de código, os planos e o cofre, e entrega a lista numa chamada só, com cache de 60 s e recarga forçada.
2. A API entrega o detalhe de um projeto: plano inteiro, documentos, o que falta e resumo do código.
3. A tela troca o "EM BREVE" pela grade de cards.
4. O "Abrir" mostra o detalhe no painel lateral, sem sair da página.

## Decisões que dependem de você
Nenhuma pendente — as cinco já foram fechadas por você:
- o painel é edição dentro do aila-agente, sem projeto novo;
- `aila-agente\Projetos` para projetos novos, `LUAN\Projetos` só como legado;
- cores do tema atual (fundo #030608, ciano #8CE2F0) com etiquetas verde #5FD08A,
  âmbar #E8C468 e cinza #6B7A84;
- "aguardando" = pasta do plano existe, mas falta `plano.md` ou a linha de status;
- cache de 60 segundos, com recarga forçada.

## Riscos
Como a pasta nova está vazia, no começo quase tudo vem da pasta antiga — o selo "legado"
é o que mostra isso. Pastas grandes podem deixar a primeira carga lenta (há limite e
cache). Datas do cofre podem enganar pela sincronização do Obsidian; o painel diz de
qual fonte veio a data.

## Como você vai saber que ficou pronto
Abre a AILA, clica em "Projetos" e vê um card por projeto, com `controle-emprestimos` em
etiqueta verde e o card da AILA uma única vez, com selo de legado; clica em "Abrir" e lê
o plano ali mesmo; Esc volta para a grade.

## Onde as coisas ficam
- Projeto: `C:\Users\Black\Documents\aila-agente`
- Servidor: `C:\Users\Black\Documents\aila-agente\api\`
- Tela: `C:\Users\Black\Documents\aila-agente\api\chat\`
- Plano: `C:\Users\Black\Documents\aila-agente\docs\planos\painel-projetos\`
