# Prompts — Estrutura e Edição

## Arquitetura (a partir da reorganização de 2026)

O system prompt da AILA NÃO é mais um bloco gigante dentro de `config.py`. Ele é montado a partir de arquivos separados em `core/prompts/`:

| Arquivo | Conteúdo | Frequência de mudança |
|---|---|---|
| `personalidade.md` | Quem sou, como falo, relação com o Sr Luan | Rara |
| `regras.md` | Autorização (regra única), memória, manutenção | Rara/média |
| `ferramentas.md` | O que cada tool faz e quando usar | A cada tool nova |

`config.py` concatena esses arquivos para formar `SYSTEM_PROMPT`. O histórico (`memory/history.py`) continua importando `SYSTEM_PROMPT` de `config` — nenhuma mudança de compatibilidade.

## Como editar

- **Personalidade** → `core/prompts/personalidade.md`
- **Regras/ajustes aprendidos** → `core/prompts/regras.md`
- **Ferramentas** → `core/prompts/ferramentas.md`
- **Instrução permanente nova** → `atualizar_prompt` (acrescenta em `regras.md`, com backup em `backups_config/`)

## Regras de ouro

- Uma única fonte de verdade por assunto. Nada de duplicar regra em README + prompt + notas.
- Mudança de regra de autorização: atualizar `core/prompts/regras.md` + `docs/AUTORIZACAO.md` + arquivar a antiga em `docs/regras_antigas.md`.
