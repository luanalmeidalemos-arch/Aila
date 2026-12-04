# Painel de Projetos — design

## Cores (herdadas do `:root` de `api\chat\main.html`)
| Hex | Uso |
|---|---|
| #030608 | fundo da view Projetos, atrás da grade |
| #8CE2F0 | ciano: título da tela, nome do projeto, borda do card em foco |
| #8CE2F0 | etiqueta de status CONCLUÍDO (reusa o ciano do título) |
| #5FD08A | etiqueta de status PRONTO PARA APROVAÇÃO |
| #E8C468 | etiqueta de status RASCUNHO |

Neutro: `var(--muted)` nas etiquetas AGUARDANDO/AUSENTE, nas legendas e no selo
"legado" — nenhuma cor nova é criada.

## Fontes
- Títulos, nome do projeto, título do painel: `'Post No Bills Jaffna SemiBold', 'Segoe UI'` (--font-display)
- Corpo, etiquetas, números e botões: `'Segoe UI', Arial, Helvetica` (--font-main)

## Grade e cards
- Grade: `repeat(auto-fill, minmax(260px,1fr))`, gap 14px (igual a `.stats-grid`).
- Card: fundo `var(--panel)`, borda 1px `var(--border)`, radius 14px, padding 16px
  18px; hover troca a borda para #8CE2F0.
- Etiqueta de status: maiúsculas 11px, letter-spacing .08em, radius 999px,
  padding 4px 10px, fundo na cor com ~14% de opacidade e texto na cor.
- Barra de fases: 4px de altura, radius 999px, trilho `var(--border)`, preenchimento
  ciano.
- Selo "legado": `var(--muted)`, borda tracejada 1px, maiúsculas 10px.

## Botões
- "Abrir" e "Tentar de novo": fundo transparente, borda 1px #8CE2F0, texto #8CE2F0,
  maiúsculas 11px, letter-spacing .08em, radius 999px, padding 6px 14px; hover com
  fundo `rgba(140,226,240,0.12)`.
- Fechar do painel: "×" em ciano, 22px, canto superior direito.

## Painel de detalhe
- Lateral direita, 420px (100% em tela estreita), fundo `var(--panel-strong)`,
  borda esquerda 1px `var(--border)`, padding 22px, rolagem própria.
- Títulos do plano em ciano; listas e tabelas em `--font-main` 13px, cor de texto do tema.
