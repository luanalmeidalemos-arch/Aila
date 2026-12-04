# Design — ocorrencias-equipe

Aplicado em `C:\Users\Black\Documents\LUAN\Projetos\ocorrencias-equipe\static\estilo.css`
(etapas 4 e 5). Pasta nova: não há tema anterior para respeitar. A base é a mesma
do plano `escala-turnos`, para o Sr Luan ter a mesma cara nos dois projetos.

## 1. Paleta — 4 cores

| Nome | Hex | Uso |
|---|---|---|
| grafite profundo | `#0F1419` | fundo da página e fundo de campos/select/textarea |
| carvão | `#171D24` | superfície dos cards e do formulário |
| âmbar | `#D9A441` | ação primária (botão Registrar), foco de campo, filete de 2px no topo do card |
| névoa | `#EDEFF2` | texto principal e borda do botão secundrio |

Neutros vêm por opacidade sobre `#EDEFF2` (60% texto secundário, 10% bordas) e
não contam como cor. Não inventar outro hex.

## 2. Tipografia

- UI e texto: **Inter** 400 / 500 / 600.
- Datas, horários e contador: **IBM Plex Mono** 400 / 500, com
  `font-variant-numeric: tabular-nums`.
- Fallback declarado: `"Inter", system-ui, -apple-system, "Segoe UI", sans-serif`
e  `"IBM Plex Mono", ui-monospace, Consolas, monospace`. Fontes via Google Fonts
  no `<head>`; se não carregarem, o fallback assume sem quebrar o layout.
- Escala: 12px rótulo · 14px corpo · 16px destaque · 20px título de seção ·
  28px título de página. Entrelinha 1.5.

## 3. Espaçamento e forma

Base 4px: 4, 8, 12, 16, 24, 32. Container `max-width: 880px`, centralizado,
padding lateral 24px. Card e formulário: fundo `#171D24`, borda
`1px solid rgba(237,239,242,.1)`, raio 8px, padding `16px 20px`. Altura de
campo e botão: 40px. Campos com largura total no mobile.

## 4. Componentes

- **Cabeçalho**: `h1` 28px/600 "Ocorrências da equipe"; à direita, contador em
  mono 14px `3 ocorrências` (singular/plural).
- **Formulário** (acima da lista, largura total): 3 campos em linha no desktop
  (`select` pessoa, `input type="date"` data, `textarea` descrição ocupando a
  linha inteira com 4 linhas de altura), abaixo o botão **Registrar** à direita.
  Rótulos 12px em caixa alta acima de cada campo. `textarea` com contador
  `0/1000` em mono 12px no canto.
- **Botão Registrar**: fundo `#D9A441`, texto `#0F1419`, 16px/600, raio 6px,
altura 40px, padding `0 20px`. Desabilitado: opacidade 40%. Não há segundo botão.
- **Card de ocorrência**: filete superior 2px `#D9A441`; primeira linha com nome
  16px/600 à esquerda e data em mono 14px à direita; segunda linha "registrado em
  dd/mm/aaaa hh:mm" em 12px a 60%; descrição 14px com `white-space: pre-wrap`
  (quebras de linha preservadas) e palavras longas quebrando.
- **Estados**: lista vazia mostra "Nenhuma ocorrência registrada ainda" em 14px a
  60%, centralizado, sem card. Mensagem de sucesso/erro em faixa com
  `role="status"` / `role="alert"` acima da lista; erro com borda esquerda 2px
  âmbar e texto 14px.
- **Acessibilidade**: `<label for>` em todos os campos, foco visível (anel âmbar de
  2px), contraste já verificado em WCAG AA sobre `#0F1419` (âmbar 8.3:1, névoa
  15.4:1). Não alterar os hex sem refazer essa conta.
