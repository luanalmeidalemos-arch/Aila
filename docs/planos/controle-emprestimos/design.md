# Design — controle-emprestimos

Aplicado em `C:\Users\Black\Documents\LUAN\Projetos\controle-emprestimos\static\estilo.css`
(etapa 5). Base visual do plano `ocorrencias-equipe`; pasta nova, sem tema anterior.

## 1. Paleta — 4 cores

| Nome | Hex | Uso |
|---|---|---|
| grafite profundo | `#0F1419` | fundo da página e de campos/select |
| carvão | `#171D24` | cards, formulário e as duas áreas |
| âmbar | `#D9A441` | ação primária, foco e filete dos cards em aberto |
| névoa | `#EDEFF2` | texto principal e texto do botão primário |

Neutros por opacidade sobre `#EDEFF2` (60% secundário, 10% bordas); não inventar outro hex.

## 2. Tipografia

- **Inter** 400/500/600 para UI e texto; **IBM Plex Mono** 400/500 para datas, horas
  e contador, com `font-variant-numeric: tabular-nums`.
- Fallback: `"Inter", system-ui, -apple-system, "Segoe UI", sans-serif` e
  `"IBM Plex Mono", ui-monospace, Consolas, monospace`. Google Fonts no `<head>`.
- Escala: 12px rótulo · 14px corpo · 16px destaque · 20px título de seção · 28px título de página; entrelinha 1.5.

## 3. Espaçamento e forma

Base 4px (4, 8, 12, 16, 24, 32). Container `max-width: 880px`, padding lateral 24px.
Card e formulário: fundo `#171D24`, borda `1px solid rgba(237,239,242,.1)`, raio 8px,
padding `16px 20px`. Altura: campo e botão primário 40px, botão secundário 36px.
Ordem na página: formulário → "Em aberto" → "Histórico", 32px entre as seções.

## 4. Componentes

- **Cabeçalho**: `h1` 28px/600 "Empréstimos de equipamentos"; contador mono 14px
  `2 em aberto` (singular/plural) à direita.
- **Formulário**: `select` equipamento; `select` pessoa com Ana, Bruno, Carla, Diego e
  "Outro nome…" (escolhida, vira `input type="text"` com foco automático); `date` e
  `time` de retirada já com o momento atual; `date` de devolução prevista, opcional.
  Botão **Registrar retirada** à direita embaixo; rótulos 12px em caixa alta.
- **Botão primário**: fundo `#D9A441`, texto `#0F1419`, 16px/600, raio 6px, altura
  40px, padding `0 20px`; desabilitado a 40% de opacidade.
- **Card em aberto**: filete superior 2px `#D9A441`; equipamento 16px/600 e retirada
  em mono 14px (`dd/mm/aaaa hh:mm`); pessoa 14px, "prevista para dd/mm/aaaa" a 60%
  (ou "sem previsão") e botão **Devolver** à direita, borda
  `1px solid rgba(237,239,242,.2)`, texto `#EDEFF2` 14px/500, altura 36px.
- **Histórico**: mesmo card com filete `2px solid rgba(237,239,242,.2)` e
  "devolvido em dd/mm/aaaa hh:mm" em mono 12px no lugar da previsão; sem botão.
- **Estados**: vazio mostra "Nenhum empréstimo em aberto" ou "Nenhuma devolução
  registrada ainda" em 14px a 60%; mensagem em faixa `role="status"`/`role="alert"`
  acima das listas, erro com borda esquerda 2px âmbar; abaixo de 640px, campos,
  botões e cards em largura total.
- **Acessibilidade**: `<label for>` em todos os campos, foco visível (anel âmbar de
  2px), contraste WCAG AA sobre `#0F1419` (âmbar 8.3:1, névoa 15.4:1).
