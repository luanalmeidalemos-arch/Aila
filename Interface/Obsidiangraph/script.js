const API_KEY = "1295ecf0539da157a1a393ba1828ffce05b6c27ee4690b0c114f93649ed2928d";
const BASE_URL = "http://127.0.0.1:27123";

const CONFIG = {
  nodeRadius: 4, // Raio base dos nós
  nodeRadiusScale: 1.2, // Fator de escala pelo grau do nó
  nodeColor: "#7f7f7f", // Cor padrão dos nós
  nodeHoverColor: "#00b7ff", // Cor dos nós ao passar o mouse
  nodeStroke: "transparent", // Borda quase invisível, como no Obsidian
  linkColor: "rgba(255, 255, 255, 0.14)", // Cor das linhas de conexão
  linkHighlightColor: "rgba(255, 255, 255, 0.45)", // Cor das conexões destacadas
  linkWidth: 1, // Espessura das conexões
  linkOpacity: 0.7, // Visibilidade das conexões
  labelColor: "#e5e5e5", // Cor do texto das labels
  labelHoverColor: "#ffffff", // Cor do texto das labels ao passar o mouse
  bgColor: "#1f1f1f", // Cor de fundo do grafo
  chargeStrength: -180, // Força de repulsão entre os nós
  linkDistance: 55, // Distância ideal entre os nós conectados
  linkStrength: 0.7, // Força das conexões para manter os nós próximos
  centerStrength: 0.16, // Força de centralização leve
  velocityDecay: 0.86, // Atrito/queda da simulação
  collisionPadding: 3, // Espaço mínimo entre nós
  labelMinZoom: 3, // Zoom mínimo pra labels aparecerem por padrão (abaixo disso, somem)
  labelBaseFontSize: 10, // Tamanho base da fonte das labels em px
  dragAlphaTarget: 0.04, // Energia da simulação durante o drag (baixo = não "explode")
  boundsRadiusFactor: 0.0, // Raio do "círculo de gravidade" em relação ao menor lado da tela
  boundsStrength: 0.35, // Força que puxa nós de volta pra dentro do círculo
};

// ── Força custom: mantém os nós dentro de um raio máximo do centro ──
// Se o nó sair do "círculo de gravidade", ele é empurrado de volta,
// mas continua respeitando collision/link force normalmente (não teleporta).
function forceContencaoRadial(getMaxRadius, getCenter, strength) {
  let nodes;
  function force(alpha) {
    const { x: cx, y: cy } = getCenter();
    const maxR = getMaxRadius();
    for (const d of nodes) {
      const dx = d.x - cx;
      const dy = d.y - cy;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      if (dist > maxR) {
        const k = ((dist - maxR) / dist) * strength * alpha;
        d.vx -= dx * k;
        d.vy -= dy * k;
      }
    }
  }
  force.initialize = (_nodes) => { nodes = _nodes; };
  return force;
}

// ── Busca recursiva de todos os arquivos .md ─────────────
async function buscarNotas(caminho = "") {
  const caminhoComBarra = caminho && !caminho.endsWith("/") ? `${caminho}/` : caminho;
  const url = caminhoComBarra
    ? `${BASE_URL}/vault/${encodeURIComponent(caminhoComBarra)}`
    : `${BASE_URL}/vault/`;

  const r = await fetch(url, {
    headers: { Authorization: `Bearer ${API_KEY}` },
  });
  const json = await r.json();
  const arquivos = json.files || [];

  let resultado = [];
  for (const item of arquivos) {
    const itemName = typeof item === "string"
      ? item
      : item.path || item.relativePath || item.name || "";
    if (!itemName) continue;

    const caminhoCompleto = caminhoComBarra ? `${caminhoComBarra}${itemName}` : itemName;
    const isDirectory = itemName.endsWith("/")
      || item.isDirectory
      || item.type === "directory"
      || item.type === "folder"
      || (!itemName.toLowerCase().endsWith(".md") && !itemName.includes("."));

    if (isDirectory) {
      const proxCaminho = caminhoCompleto.endsWith("/") ? caminhoCompleto : `${caminhoCompleto}/`;
      const sub = await buscarNotas(proxCaminho);
      resultado = resultado.concat(sub);
    } else if (/\.md$/i.test(itemName)) {
      resultado.push(caminhoCompleto);
    }
  }
  return resultado;
}

// ── Busca o conteúdo de uma nota ─────────────────────────
async function buscarConteudo(caminho) {
  try {
    const r = await fetch(`${BASE_URL}/vault/${encodeURIComponent(caminho)}`, {
      headers: { Authorization: `Bearer ${API_KEY}`, Accept: "text/markdown" },
    });
    return await r.text();
  } catch {
    return "";
  }
}

// ── Extrai links Obsidian do markdown ───────────────────
function extrairLinks(conteudo) {
  const links = new Set();
  const regex = /!?\[\[([^\]\]]+)\]\]/g;
  let match;

  while ((match = regex.exec(conteudo)) !== null) {
    const valor = match[1].trim();
    if (!valor) continue;

    const semAlias = valor.split("|")[0].trim();
    const semHeading = semAlias.split("#")[0].trim();
    const linkLimpo = semHeading.replace(/^!/, "").trim();

    if (linkLimpo) {
      links.add(linkLimpo);
    }
  }

  return [...links];
}

function normalizarString(texto) { 
  return texto
    .replace(/\.md$/i, "")
    .replace(/[\s_\-]+/g, " ")
    .replace(/\s+/g, " ")
    .toLowerCase()
    .trim();
}

function normalizarCaminho(caminho) {
  return normalizarString(caminho);
}

function normalizarBasename(caminho) {
  return normalizarString(caminho.split("/").pop());
}

function extrairCaminhoLink(link) {
  return normalizarString(link);
}

// ── Constrói o grafo ─────────────────────────────────────
async function construirGrafo(mdFiles) {
  const mapaArquivos = new Map();

  function adicionarMapeamento(chave, arquivo) {
    const existentes = mapaArquivos.get(chave);
    if (existentes) {
      if (!existentes.includes(arquivo)) existentes.push(arquivo);
    } else {
      mapaArquivos.set(chave, [arquivo]);
    }
  }

  mdFiles.forEach((f) => {
    adicionarMapeamento(normalizarCaminho(f), f);
    adicionarMapeamento(normalizarBasename(f), f);
  });

  const grau = new Map();
  const nodes = mdFiles.map((f) => ({
    id: f,
    nome: normalizarBasename(f),
    pasta: f.split("/")[0] || "raiz",
    grau: 0,
  }));

  const links = [];
  const loteSize = 10; 
  for (let i = 0; i < mdFiles.length; i += loteSize) {
    const lote = mdFiles.slice(i, i + loteSize);
    await Promise.all(
      lote.map(async (arquivo) => {
        const conteudo = await buscarConteudo(arquivo);
        const linksEncontrados = extrairLinks(conteudo);
        linksEncontrados.forEach((linkNome) => {
          const chaveLink = extrairCaminhoLink(linkNome);
          const candidatos = mapaArquivos.get(chaveLink) || mapaArquivos.get(chaveLink.split("/").pop());
          if (candidatos && candidatos.length > 0) {
            const alvo = candidatos.length === 1 ? candidatos[0] : candidatos.find((c) => normalizarCaminho(c) === chaveLink) || candidatos[0];
            if (alvo && alvo !== arquivo) {
              links.push({ source: arquivo, target: alvo });
              grau.set(arquivo, (grau.get(arquivo) || 0) + 1);
              grau.set(alvo, (grau.get(alvo) || 0) + 1);
            }
          } else {
            console.warn(`Link não resolvido: "${linkNome}" em ${arquivo}`);
          }
        });
      })
    );
  }

  nodes.forEach((n) => {
    n.grau = grau.get(n.id) || 0;
  });

  return { nodes, links };
}

// ── Cor por pasta ─────────────────────────────────────────
const coresPasta = {};
const paleta = [
  "#8bf7ff","#8bf7ff","#8bf7ff","#8bf7ff",
  "#8bf7ff","#8bf7ff","#8bf7ff","#8bf7ff",
];
function corPasta(pasta) {
  if (!coresPasta[pasta]) {
    const idx = Object.keys(coresPasta).length % paleta.length;
    coresPasta[pasta] = paleta[idx];
  }
  return coresPasta[pasta];
}

function obterRaioNo(d) {
  const grau = d.grau || 0;
  return Math.max(CONFIG.nodeRadius, Math.min(10, CONFIG.nodeRadius + Math.sqrt(grau) * CONFIG.nodeRadiusScale));
}

function getNodeId(nodeLike) {
  if (!nodeLike) return null;
  return typeof nodeLike === "string" ? nodeLike : nodeLike.id;
}

// ── Renderiza o grafo ─────────────────────────────────────
function renderizarGrafo({ nodes, links }) {
  const container = document.getElementById("obsidian-graph");
  const W = container.clientWidth;
  const H = container.clientHeight;

  const svg = d3.select("#obsidian-graph").append("svg").attr("width", W).attr("height", H);
  svg.append("rect").attr("width", W).attr("height", H).attr("fill", CONFIG.bgColor);

  const tooltip = d3.select("#tooltip");
  const g = svg.append("g");
  let currentZoom = 1;

  svg.call(
    d3.zoom()
      .scaleExtent([0.1, 8])
      .on("zoom", (e) => {
        g.attr("transform", e.transform);
        currentZoom = e.transform.k;
        atualizarLabelsPorZoom();
      })
  );

  // ── Mostra/esconde e escala labels conforme o zoom (igual Obsidian) ──
  function atualizarLabelsPorZoom() {
    label
      .style("opacity", (d) => (d.__hover ? 1 : currentZoom >= CONFIG.labelMinZoom ? 0.85 : 0))
      .attr("font-size", `${CONFIG.labelBaseFontSize / currentZoom}px`);
  }

  const simulation = d3
    .forceSimulation(nodes)
    .velocityDecay(CONFIG.velocityDecay)
    .force(
      "link",
      d3
        .forceLink(links)
        .id((d) => d.id)
        .distance(CONFIG.linkDistance)
        .strength(CONFIG.linkStrength)
        .iterations(2)
    )
    .force("charge", d3.forceManyBody().strength(CONFIG.chargeStrength))
    .force("center", d3.forceCenter(W / 2, H / 2).strength(CONFIG.centerStrength))
    .force("collision", d3.forceCollide((d) => obterRaioNo(d) + CONFIG.collisionPadding))
    .force(
      "bounds",
      forceContencaoRadial(
        () => Math.min(W, H) * CONFIG.boundsRadiusFactor,
        () => ({ x: W / 2, y: H / 2 }),
        CONFIG.boundsStrength
      )
    );

  const link = g.append("g").selectAll("line").data(links).join("line")
    .attr("stroke", CONFIG.linkColor)
    .attr("stroke-width", CONFIG.linkWidth)
    .attr("stroke-opacity", CONFIG.linkOpacity);

  const node = g.append("g").selectAll("circle").data(nodes).join("circle")
    .attr("r", (d) => obterRaioNo(d))
    .attr("fill", (d) => corPasta(d.pasta))
    .attr("stroke", CONFIG.nodeStroke)
    .attr("stroke-width", 0)
    .style("cursor", "pointer")
    .call(
      d3.drag()
        .on("start", (e, d) => {
          // alphaTarget baixo em vez de alpha() alto — evita o "espalhamento" ao clicar
          if (!e.active) simulation.alphaTarget(CONFIG.dragAlphaTarget).restart();
          d.fx = d.x;
          d.fy = d.y;
        })
        .on("drag", (e, d) => {
          d.fx = e.x;
          d.fy = e.y;
        })
        .on("end", (e, d) => {
          if (!e.active) simulation.alphaTarget(0);
          // Libera o nó de volta pra simulação (mantém o "campo magnético")
          // em vez de travá-lo permanentemente na posição solta.
          d.fx = null;
          d.fy = null;
        })
    );

  const label = g.append("g").selectAll("text").data(nodes).join("text")
    .text((d) => d.nome)
    .attr("font-size", `${CONFIG.labelBaseFontSize}px`)
    .attr("font-family", "Inter, sans-serif")
    .attr("fill", CONFIG.labelColor)
    .attr("dx", (d) => obterRaioNo(d) + 4)
    .attr("dy", "0.35em")
    .style("pointer-events", "none")
    .style("user-select", "none")
    .style("opacity", CONFIG.labelMinZoom <= 1 ? 0.85 : 0); // visível por padrão, como no Obsidian

  node
    .on("mouseover", function (e, d) {
      const connected = new Set();
      links.forEach((l) => {
        const sourceId = getNodeId(l.source);
        const targetId = getNodeId(l.target);
        if (sourceId === d.id) connected.add(targetId);
        if (targetId === d.id) connected.add(sourceId);
      });

      d3.select(this).attr("r", (node) => obterRaioNo(node) + 1).attr("fill", CONFIG.nodeHoverColor);
      link
        .attr("stroke", (l) => {
          const sourceId = getNodeId(l.source);
          const targetId = getNodeId(l.target);
          return sourceId === d.id || targetId === d.id ? CONFIG.linkHighlightColor : CONFIG.linkColor;
        })
        .attr("stroke-opacity", (l) => {
          const sourceId = getNodeId(l.source);
          const targetId = getNodeId(l.target);
          return sourceId === d.id || targetId === d.id ? 0.9 : 0.12;
        });

      node.attr("opacity", (n) => (n.id === d.id || connected.has(n.id) ? 1 : 0.25));
      label.attr("opacity", (n) => (n.id === d.id || connected.has(n.id) ? 1 : 0.15));
      d.__hover = true;
      label.filter((l) => l.id === d.id)
        .style("opacity", 1)
        .attr("fill", CONFIG.labelHoverColor)
        .attr("font-weight", "bold");
      tooltip.classed("hidden", false).html(`<strong>${d.nome}</strong><br/><span class="tooltip-subtitle">${d.pasta}</span>`);
    })
    .on("mousemove", (e) => { tooltip.style("left", e.clientX + 14 + "px").style("top", e.clientY - 28 + "px"); })
    .on("mouseout", function (e, d) {
      d3.select(this).attr("r", (node) => obterRaioNo(node)).attr("fill", (node) => corPasta(node.pasta));
      link.attr("stroke", CONFIG.linkColor).attr("stroke-opacity", CONFIG.linkOpacity);
      node.attr("opacity", 1);
      d.__hover = false;
      label.filter((l) => l.id === d.id)
        .attr("fill", CONFIG.labelColor)
        .attr("font-weight", "normal");
      atualizarLabelsPorZoom();
      tooltip.classed("hidden", true);
    });

  atualizarLabelsPorZoom();

  const pastas = [...new Set(nodes.map((n) => n.pasta))];
  const legenda = svg.append("g").attr("transform", "translate(16, 16)");
  pastas.forEach((pasta, i) => {
    const row = legenda.append("g").attr("transform", `translate(0, ${i * 20})`);
    row.append("circle").attr("r", 5).attr("fill", corPasta(pasta)).attr("cx", 5).attr("cy", 0);
    row.append("text").text(pasta).attr("x", 14).attr("y", 4)
      .attr("font-size", "11px").attr("font-family", "Inter, sans-serif").attr("fill", "#6a8ab0");
  });

  svg.append("text")
    .text(`${nodes.length} notas · ${links.length} conexões`)
    .attr("x", W - 12).attr("y", H - 12).attr("text-anchor", "end")
    .attr("font-size", "11px").attr("font-family", "Inter, sans-serif").attr("fill", "#2a3a4a");

  simulation.on("tick", () => {
    link.attr("x1", (d) => d.source.x).attr("y1", (d) => d.source.y)
        .attr("x2", (d) => d.target.x).attr("y2", (d) => d.target.y);
    node.attr("cx", (d) => d.x).attr("cy", (d) => d.y);
    label.attr("x", (d) => d.x).attr("y", (d) => d.y);
  });
}

// ── Loading ───────────────────────────────────────────────
function mostrarLoading(msg = "Carregando grafo do Obsidian...") {
  const overlay = document.getElementById("loading-overlay");
  const loadingText = document.getElementById("loading-text");
  if (loadingText) loadingText.textContent = msg;
  overlay.classList.remove("hidden");
}

function esconderLoading() {
  const overlay = document.getElementById("loading-overlay");
  overlay.classList.add("hidden");
}

function mostrarErro(msg) {
  const container = document.getElementById("obsidian-graph");
  container.innerHTML = `<div class="error-message">${msg}</div>`;
}

// ── Init ──────────────────────────────────────────────────
async function init() {
  mostrarLoading("Buscando notas do Obsidian...");
  try {
    const arquivos = await buscarNotas();
    console.log(`✅ ${arquivos.length} notas encontradas`);
    mostrarLoading(`Mapeando conexões entre ${arquivos.length} notas...`);
    const grafo = await construirGrafo(arquivos);
    console.log(`✅ ${grafo.links.length} conexões encontradas`);
    document.getElementById("obsidian-graph").innerHTML = "";
    renderizarGrafo(grafo);
    esconderLoading();
  } catch (e) {
    esconderLoading();
    mostrarErro(`Erro: ${e.message}`);
  }
}

document.addEventListener("DOMContentLoaded", init);
