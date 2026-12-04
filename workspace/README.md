# workspace/ — área de projetos do OpenHands

Esta pasta é o **único lugar** onde uma tarefa de dev automatizada pode
escrever. Ela existe para separar código gerado de código do core da AILA.

## Regras da pasta (valem para a AILA e para o agente de código)

- **Um projeto por subpasta:** `workspace/<slug>/`. Nada de arquivo solto
  na raiz desta pasta, exceto este README.
- **Nunca** sair daqui. Proibido tocar em:
  - `segundo_cerebro/` (cofre do Obsidian)
  - `.env`, `.env.example`, `config.py`
  - `core/`, `agents/`, `tools/`, `services/`, `api/`
  Se uma tarefa precisar mexer no core, isso é decisão explícita do
  Sr Luan na conversa — nunca iniciativa do agente.
- **Todo projeto nasce com dois arquivos de contexto:**
  - `README.md` — stack, como rodar, onde fica cada coisa.
  - `AGENTS.md` — o que pode e o que não pode ser alterado naquele projeto.
  O agente lê os dois antes de qualquer mudança (mesmo espírito da
  regra-gancho de pastas).
- **Sem credencial aqui.** Nada de chave de API, token ou senha em arquivo
  de projeto. Segredo mora no `.env` da raiz, e o projeto recebe por
  variável de ambiente.
- **Pode ser apagado sem dó:** é área de trabalho, não arquivo histórico.
  Se o conteúdo importar, ele vai para `docs/` ou para o cofre.

## Estrutura de um projeto

```
workspace/<slug>/
├── README.md      ← contexto do projeto
├── AGENTS.md      ← limites e convenções
└── ...            ← código, testes, o que o projeto exigir
```

## Rastro de execução

O que o agente fez **não** fica aqui — fica em `runtime/openhands/<tarefa_id>/`
(`estado.json`, `eventos.jsonl`, `diff.patch`, `saida.log`). Esta pasta guarda
só o resultado.
