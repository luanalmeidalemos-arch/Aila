Cópia de C:\Users\Black\Documents\aila-agente\api\chat\main.html (linhas 832-836) — a view de hoje

```html
    <div class="view empty-view" id="view-projetos">
      <h2>Projetos</h2>
      <span class="badge-grande">EM BREVE</span>
      <p>Seus projetos salvos, status e detalhes de cada um.</p>
    </div>
```

Cópia de C:\Users\Black\Documents\aila-agente\api\chat\main.html (linhas 601-604 e 814-818) — padrão de card da tela Início

```css
  .stats-grid{display:flex;gap:14px;flex-wrap:wrap;justify-content:center;}
  .stat-card{
    display:flex;
    flex-direction:column;
```

```html
        <div class="stats-grid">
          <div class="stat-card"><span class="stat-valor" id="stat-notas">—</span><span class="stat-rotulo">NOTAS</span></div>
          <div class="stat-card"><span class="stat-valor" id="stat-conexoes">—</span><span class="stat-rotulo">CONEXÕES</span></div>
          <div class="stat-card"><span class="stat-valor" id="stat-tags">—</span><span class="stat-rotulo">TAGS</span></div>
        </div>
```

Cópia de C:\Users\Black\Documents\aila-agente\api\chat\main.html (linhas 21-26) — início das variáveis do tema

```css
  :root{
    --bg-dark: #030608;
    --bg-left: #050c11;
    --bg-right: #061215;
    --panel: rgba(255,255,255,0.04);
    --panel-strong: rgba(6, 15, 20, 0.78);
```

Cópia de C:\Users\Black\Documents\aila-agente\api\chat\script.js (linhas 793-816) — padrão de busca com token

```javascript
// ── Cérebro Vivo: stats do grafo (tela Início) ─────────────
async function carregarStats() {
    try {
        const res = await fetch(`${API_BASE}/graph/stats`, {
            headers: { "Authorization": `Bearer ${TOKEN}` }
        });
        const data = await res.json();
        if (!data.ok) return;

        const set = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val;
        };
        set("stat-notas", data.total_notas);
        set("stat-conexoes", data.total_links);
        set("stat-tags", data.total_tags);
```

Cópia de C:\Users\Black\Documents\aila-agente\api\chat\script.js (linhas 837-847 e 877) — navegação de views

```javascript
const VIEWS = ["chat", "aila", "inicio", "memorias", "projetos", "casa", "luan"];
const ROTAS_MENU = {
    "rota-chat": "chat",
    "rota-aila": "aila",
    "rota-inicio": "inicio",
    "rota-memorias": "memorias",
    "rota-projetos": "projetos",
    "rota-casa": "casa",
    "rota-luan": "luan",
};
```

```javascript
        if (nome === "inicio") carregarStats();
```
(é dentro de `showView`; a tela `projetos` precisa do mesmo gancho)

---

As três fontes de dados hoje (listadas na máquina, 03/12/2026)

1) Planos: `C:\Users\Black\Documents\aila-agente\docs\planos`
   - `_TEMPLATE\` (molde), `controle-emprestimos\` (design.md, para_luan.md, plano.md, tecnico_back.md), `ocorrencias-equipe\`
   - Formato do plano: primeira linha `Status: ...` (ex.: `Status: PRONTO PARA APROVAÇÃO`).

2) Código: `C:\Users\Black\Documents\LUAN\Projetos`
   - aila-agente, AILA_conexão_via_API, Aplicativo_de_barbearia, Aplicativo_especialista_de_piscina,
     controle-emprestimos, Jogo_em_desenvolvimento, ObsidianGraph, ocorrencias-equipe, portfolio,
     Sistema_dechamados, script.js, style.css

3) Cofre: `C:\Users\Black\Documents\aila-agente\segundo_cerebro\CONHECIMENTO-IA`
   - AILA, Aprendizados, Curiosidades, Pessoas, Projetos, Registros, Sistema, Sobre_Luan, Templates,
     Mapa Central AILA.md, Mapa Conhecimento.md, Melhorias_Agentes_Codigo_2026-11-18.md,
     Skills_Chamadas_Ferramentas.md
   - A pasta de notas de projeto é `Projetos\` (e o molde de nota é `Templates\projeto.md`).
