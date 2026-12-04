# Memória — Como a AILA Guarda Conhecimento

## Arquitetura

Duas camadas:

1. **Histórico de conversa** — `memory/history.json` (compartilhado entre terminal e API).
2. **Memória de longo prazo (cérebro)** — vault Obsidian em `segundo_cerebro/`, sincronizado.

## Estrutura do vault

```
segundo_cerebro/
├── CONHECIMENTO-IA/       # Base de conhecimento (zona LIVRE)
│   ├── AILA/              # identidade, memórias, pensamentos, atualizações
│   ├── Curiosidades/      # interesses
│   ├── Pessoas/           # pessoas conhecidas
│   ├── Projetos/          # projetos do Sr Luan
│   ├── Registros/         # conversas registradas
│   ├── Sistema/           # notas técnicas da própria AILA
│   ├── Sobre_Luan/        # hábitos, preferências, rotina
│   └── Templates/         # modelos de nota
├── INPUT/                 # entrada bruta (documentos, ideias, links)
├── PROCESSAMENTO/         # em processamento
├── RECURSOS/              # referências (python, git, sql, etc)
├── REGISTROS/             # registros pessoais do Sr Luan
└── TEMPLATES/             # templates do vault
```

## Tools de memória

- `salvar_pessoa`, `salvar_sobre_mim`, `salvar_projeto`, `salvar_curiosidade` — escrita direta no vault (não depende do Obsidian aberto).
- `buscar_memoria` — busca por palavra-chave.
- `registrar_conversa` — salva resumo de conversa.
- `sincronizar_memoria` — varre a raiz + vault, detecta mudanças, atualiza inventário (`memory/inventario_arquivos.json`).

## Regras

- Salvar SEMPRE em CONHECIMENTO-IA (zona livre).
- Informações sobre o Sr Luan → `Sobre_Luan/` (não "Sobre_Mim").
- Memórias proativas: registrar elogios, feedbacks e pensamentos espontaneamente.
- Ao responder PERGUNTAS sobre algo/alguém → `buscar_memoria` primeiro, nunca salvar em resposta a pergunta.
