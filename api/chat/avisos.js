/* AILA — avisos agendados no navegador (Fase 2)
 *
 * Mantém um canal aberto com o servidor (/api/avisos/stream). Quando a AILA
 * dispara um aviso, esta aba mostra o banner, toca o áudio e avisa o servidor
 * ("tocou"). Se nenhuma aba conseguir tocar, o servidor fala pelo PC.
 *
 * FASE 3: depois que o áudio do aviso termina, esta aba liga o microfone,
 * espera o Sr Luan responder ("já tomei", "daqui a 10 minutos"), transcreve
 * (/api/chat/audio/transcribe) e manda o texto para /api/avisos/resposta.
 * Desligar a escuta automática:  localStorage.setItem("aila_avisos_escuta","0")
 * (o botão "🎙️ Responder" do banner continua funcionando).
 */
(() => {
  "use strict";

  const ID_CLIENTE = (() => {
    let v = sessionStorage.getItem("aila_cliente");
    if (!v) {
      v = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)).replace(/-/g, "");
      sessionStorage.setItem("aila_cliente", v);
    }
    return v;
  })();

  // ---------------------------------------------------------------- token
  function obterToken() {
    const manual = localStorage.getItem("aila_avisos_token");   // informado pela pílula
    if (manual) return manual;
    if (window.AILA_TOKEN) return window.AILA_TOKEN;
    const chaves = ["aila_token", "AILA_TOKEN", "aila_api_token", "apiToken", "token"];
    for (const k of chaves) {
      const v = localStorage.getItem(k) || sessionStorage.getItem(k);
      if (v) return v;
    }
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (/token/i.test(k)) return localStorage.getItem(k);
    }
    return "";
  }

  async function postar(caminho, corpo) {
    try {
      await fetch(caminho, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + obterToken() },
        body: JSON.stringify(corpo),
      });
    } catch (e) { /* servidor fora do ar: o próximo reaviso resolve */ }
  }

  async function pedir(caminho, corpo) {
    try {
      const r = await fetch(caminho, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + obterToken() },
        body: JSON.stringify(corpo),
      });
      return r.ok ? await r.json() : null;
    } catch (e) { return null; }
  }

  // ------------------------------------------------------------------- UI
  const css = document.createElement("style");
  css.textContent = `
    #aila-av-pilula{position:fixed;left:12px;bottom:12px;z-index:99998;font:12px/1.2 system-ui,sans-serif;
      padding:6px 10px;border-radius:999px;background:rgba(20,22,30,.85);color:#cfd6e4;cursor:pointer;
      border:1px solid rgba(255,255,255,.12);user-select:none}
    /* tudo certo: fica visível, discreta, no rodapé da lateral */
    #aila-av-pilula[data-s="ok"]{color:#8fe3a8}
    #aila-av-pilula[data-s="mudo"]{color:#f2c46d}
    #aila-av-pilula[data-s="off"]{color:#f08b8b}
    /* presa no rodapé da aba lateral (desktop) */
    #sidebar > #aila-av-pilula{position:sticky;left:auto;bottom:0;align-self:stretch;flex-shrink:0;
      margin-top:auto;text-align:center;border-radius:10px;z-index:2;backdrop-filter:blur(4px);
      background:rgba(255,255,255,.04);border-color:rgba(255,255,255,.08)}
    #aila-av-lista{position:fixed;right:16px;top:16px;z-index:99999;display:flex;flex-direction:column;gap:10px;
      max-width:360px;font-family:system-ui,sans-serif}
    .aila-av-banner{background:#1b1e2a;color:#eef1f8;border:1px solid #4b6bff;border-radius:12px;padding:14px 16px;
      box-shadow:0 8px 30px rgba(0,0,0,.45)}
    .aila-av-titulo{font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:#9fb0ff;margin-bottom:6px}
    .aila-av-texto{font-size:15px;line-height:1.4;margin-bottom:12px}
    .aila-av-status{font-size:12px;color:#9fb0ff;min-height:16px;margin:-6px 0 10px}
    .aila-av-botoes{display:flex;gap:8px;flex-wrap:wrap}
    .aila-av-botoes button{cursor:pointer;border:0;border-radius:8px;padding:8px 12px;font-size:13px;
      background:#2c3350;color:#eef1f8}
    .aila-av-botoes button[data-a="confirmar"]{background:#4b6bff}
  `;
  document.head.appendChild(css);

  const pilula = document.createElement("div");
  pilula.id = "aila-av-pilula";
  const lista = document.createElement("div");
  lista.id = "aila-av-lista";
  document.body.append(lista);

  // A pílula fica SEMPRE presa no rodapé da aba lateral — no desktop, no
  // hambúrguer do celular e com o menu recolhido. Só cai no body se a sidebar
  // não existir (páginas sem menu).
  function ancorarPilula() {
    const sidebar = document.getElementById("sidebar");
    const destino = sidebar || document.body;
    if (pilula.parentElement !== destino) destino.append(pilula);
  }
  ancorarPilula();
  window.addEventListener("resize", ancorarPilula);
  // a sidebar pode ser recriada/aberta depois; reancora de tempos em tempos
  setInterval(ancorarPilula, 1500);

  let estadoConexao = "off";
  let motivoOffline = "conectando";
  const precisaToken = () => /token/.test(motivoOffline);
  function marcar(estado, motivo) {
    estadoConexao = estado;
    if (motivo !== undefined) motivoOffline = motivo;
    atualizarPilula();
  }

  function pedirToken() {
    const t = window.prompt("Cole aqui o AILA_API_TOKEN (está no arquivo .env do projeto):");
    if (t && t.trim()) {
      localStorage.setItem("aila_avisos_token", t.trim());
      location.reload();
    }
  }

  function atualizarPilula() {
    const ativado = !navigator.userActivation || navigator.userActivation.hasBeenActive;
    if (estadoConexao !== "ok") {
      pilula.dataset.s = "off";
      pilula.textContent = "🔕 avisos offline: " + motivoOffline +
        (precisaToken() ? " (clique para informar o token)" : "");
    } else if (!ativado) {
      pilula.dataset.s = "mudo";
      pilula.textContent = "🔔 clique na página para ativar o som dos avisos";
    } else {
      pilula.dataset.s = "ok";
      pilula.textContent = "🔔 avisos ativos";
    }
  }
  setInterval(atualizarPilula, 1000);
  atualizarPilula();
  pilula.addEventListener("click", () => {
    if (estadoConexao !== "ok" && precisaToken()) { pedirToken(); return; }
    if (window.Notification && Notification.permission === "default") Notification.requestPermission();
    atualizarPilula();
  });

  function removerBanner(rotinaId) {
    for (const el of lista.querySelectorAll(".aila-av-banner")) {
      if (el.dataset.rotina === rotinaId) el.remove();
    }
  }

  function mostrarBanner(av) {
    removerBanner(av.rotina_id);
    const box = document.createElement("div");
    box.className = "aila-av-banner";
    box.dataset.rotina = av.rotina_id;

    const t = document.createElement("div");
    t.className = "aila-av-titulo";
    t.textContent = "🔔 Aviso · " + (av.motivo || "");
    const x = document.createElement("div");
    x.className = "aila-av-texto";
    x.textContent = av.texto || "";

    const b = document.createElement("div");
    b.className = "aila-av-botoes";
    const confirmar = document.createElement("button");
    confirmar.dataset.a = "confirmar";
    confirmar.textContent = av.confirmacao === "feito" ? "Já fiz" : "Ok, ouvi";
    confirmar.onclick = () => { pararAudio(); removerBanner(av.rotina_id);
      postar("/api/avisos/confirmar", { rotina_id: av.rotina_id }); };
    const adiar = document.createElement("button");
    adiar.dataset.a = "adiar";
    adiar.textContent = "Adiar 10 min";
    adiar.onclick = () => { pararAudio(); removerBanner(av.rotina_id);
      postar("/api/avisos/adiar", { rotina_id: av.rotina_id, minutos: 10 }); };
    if (av.confirmacao !== "nenhuma") b.append(confirmar, adiar);
    else {
      const fechar = document.createElement("button");
      fechar.textContent = "Fechar";
      fechar.onclick = () => removerBanner(av.rotina_id);
      b.append(fechar);
    }
    const st = document.createElement("div");
    st.className = "aila-av-status";
    if (av.confirmacao !== "nenhuma") {
      const falar = document.createElement("button");
      falar.dataset.a = "responder";
      falar.textContent = "🎙️ Responder";
      falar.onclick = () => ouvirResposta(av);
      b.append(falar);
    }
    box.append(t, x, st, b);
    lista.append(box);
  }

  function statusBanner(rotinaId, texto) {
    for (const el of lista.querySelectorAll(".aila-av-banner")) {
      if (el.dataset.rotina === rotinaId) el.querySelector(".aila-av-status").textContent = texto;
    }
  }

  // ---------------------------------------------------------------- áudio
  let audioAtual = null;
  function pararAudio() {
    if (audioAtual) { try { audioAtual.pause(); } catch (e) {} audioAtual = null; }
    try { speechSynthesis.cancel(); } catch (e) {}
  }

  function esperarFim(audio) {
    return new Promise((resolve) => {
      const fim = () => resolve();
      audio.addEventListener("ended", fim, { once: true });
      audio.addEventListener("error", fim, { once: true });
      audio.addEventListener("pause", fim, { once: true });
      setTimeout(fim, 90000);
    });
  }

  async function tocarAviso(av) {
    if (!av.audio_b64) return { ok: false, motivo: "sem_audio" };
    const audio = new Audio(`data:${av.mime || "audio/mpeg"};base64,${av.audio_b64}`);
    audioAtual = audio;
    try {
      await audio.play();
    } catch (e) {
      audioAtual = null;
      return { ok: false, motivo: "som_bloqueado" };
    }
    return { ok: true, audio };
  }

  // Só UMA aba por navegador toca (Web Locks); as outras só mostram o banner.
  async function comTrava(nome, fn) {
    if (!navigator.locks) return fn(true);
    return navigator.locks.request(nome, { ifAvailable: true }, (trava) => fn(!!trava));
  }

  async function tratarAviso(av) {
    escutaCancelada.delete(av.rotina_id);   // aviso novo: vale de novo
    mostrarBanner(av);
    if (window.Notification && Notification.permission === "granted" && document.hidden) {
      try { new Notification("AILA · " + (av.motivo || "aviso"), { body: av.texto }); } catch (e) {}
    }
    await comTrava("aila-aviso-" + av.id, async (minha) => {
      if (!minha) return;
      const r = await tocarAviso(av);
      postar("/api/avisos/tocou", { aviso_id: av.id, ok: r.ok, cliente: ID_CLIENTE, motivo: r.motivo });
      if (r.ok) {
        await esperarFim(r.audio);
        if (av.confirmacao !== "nenhuma" && escutaAuto()) {
          await new Promise((res) => setTimeout(res, 400));   // deixa o eco morrer
          if (!escutaCancelada.has(av.rotina_id)) await ouvirResposta(av);
        }
      }
    });
  }

  // -------------------------------------------------------- escuta (Fase 3)
  const escutaAuto = () => localStorage.getItem("aila_avisos_escuta") !== "0";
  const escutaCancelada = new Set();   // rotinas resolvidas por outro canal
  const escutando = new Set();
  let audioResposta = null;

  // Mesma lógica do core/escuta.py: calibra o ruído, começa quando o volume
  // sobe, termina com 1 s de silêncio.
  function criarDetector(o) {
    const c = Object.assign({ janela: 12, calib: 0.4, limiarMin: 0.015, mult: 2.5,
      silencioFim: 1.0, maxFala: 10, minFala: 0.3 }, o || {});
    let t = 0, ruido = 0, falando = false, tIni = 0, tVoz = 0;
    return {
      get falando() { return falando; },
      processar(rms, dt) {
        t += dt;
        if (t <= c.calib) { ruido = Math.max(ruido, rms); return "calibrando"; }
        const voz = rms > Math.max(c.limiarMin, ruido * c.mult);
        if (!falando) {
          if (voz) { falando = true; tIni = tVoz = t; return "falando"; }
          return t > c.janela ? "timeout" : "aguardando";
        }
        if (voz) tVoz = t;
        if (t - tVoz >= c.silencioFim) {
          if (tVoz - tIni >= c.minFala) return "fim";
          falando = false;
          return "aguardando";
        }
        if (t - tIni >= c.maxFala) return "fim";
        return "falando";
      },
    };
  }

  // Float32 (taxa do microfone) -> WAV 16 kHz mono 16-bit, o formato que o
  // /api/chat/audio/transcribe exige.
  function paraWav16k(partes, taxa) {
    let n = 0;
    for (const p of partes) n += p.length;
    const mono = new Float32Array(n);
    let o = 0;
    for (const p of partes) { mono.set(p, o); o += p.length; }
    const razao = taxa / 16000;
    const total = Math.floor(n / razao);
    const buf = new ArrayBuffer(44 + total * 2);
    const v = new DataView(buf);
    const txt = (off, str) => { for (let i = 0; i < str.length; i++) v.setUint8(off + i, str.charCodeAt(i)); };
    txt(0, "RIFF"); v.setUint32(4, 36 + total * 2, true); txt(8, "WAVE"); txt(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, 16000, true); v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    txt(36, "data"); v.setUint32(40, total * 2, true);
    for (let i = 0; i < total; i++) {
      const ini = Math.floor(i * razao);
      const fim = Math.max(ini + 1, Math.min(n, Math.floor((i + 1) * razao)));
      let soma = 0;
      for (let j = ini; j < fim; j++) soma += mono[j];
      const x = Math.max(-1, Math.min(1, soma / (fim - ini)));
      v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
    }
    return new Blob([buf], { type: "audio/wav" });
  }

  async function gravarFala(rotinaId) {
    if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("microfone indisponível aqui (abra pelo localhost ou HTTPS)");
    }
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    try { await ctx.resume(); } catch (e) {}
    const fonte = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const mudo = ctx.createGain();
    mudo.gain.value = 0;
    const det = criarDetector();
    const pre = [], partes = [];
    return new Promise((resolve) => {
      let acabou = false;
      const fim = (wav) => {
        if (acabou) return;
        acabou = true;
        proc.onaudioprocess = null;
        try { fonte.disconnect(); proc.disconnect(); mudo.disconnect(); } catch (e) {}
        stream.getTracks().forEach((t) => t.stop());
        try { ctx.close(); } catch (e) {}
        resolve(wav);
      };
      proc.onaudioprocess = (e) => {
        if (escutaCancelada.has(rotinaId)) return fim(null);
        const x = new Float32Array(e.inputBuffer.getChannelData(0));
        let soma = 0;
        for (let i = 0; i < x.length; i++) soma += x[i] * x[i];
        const estado = det.processar(Math.sqrt(soma / x.length), x.length / ctx.sampleRate);
        if (estado === "timeout") return fim(null);
        if (estado === "aguardando" && partes.length) partes.length = 0;   // estalo curto
        if (det.falando) {
          if (!partes.length) partes.push(...pre);   // pré-rolagem: não corta a 1ª sílaba
          partes.push(x);
        } else {
          pre.push(x);
          if (pre.length > 3) pre.shift();
        }
        if (estado === "fim") fim(paraWav16k(partes, ctx.sampleRate));
      };
      fonte.connect(proc);
      proc.connect(mudo);
      mudo.connect(ctx.destination);
    });
  }

  async function transcrever(wav) {
    try {
      const r = await fetch("/api/chat/audio/transcribe", {
        method: "POST",
        headers: { "Content-Type": "audio/wav", Authorization: "Bearer " + obterToken() },
        body: wav,
      });
      if (!r.ok) return "";
      const j = await r.json();
      return (j.transcript || "").trim();
    } catch (e) { return ""; }
  }

  async function tocarResposta(b64) {
    try {
      audioResposta = new Audio("data:audio/mpeg;base64," + b64);
      await audioResposta.play();
      await esperarFim(audioResposta);
    } catch (e) { /* som bloqueado: o texto já está no banner */ }
  }

  async function ouvirResposta(av) {
    if (escutando.has(av.rotina_id)) return;
    escutando.add(av.rotina_id);
    const st = (t) => statusBanner(av.rotina_id, t);
    try {
      for (let k = 0; k < 2; k++) {
        st("🎙️ ouvindo… pode falar");
        let wav;
        try { wav = await gravarFala(av.rotina_id); }
        catch (e) { st("🎙️ " + (e && e.message ? e.message : "microfone bloqueado")); return; }
        if (escutaCancelada.has(av.rotina_id)) return;
        if (!wav) { st("🎙️ não ouvi resposta; vou chamar de novo"); return; }
        st("⏳ transcrevendo…");
        const texto = await transcrever(wav);
        if (!texto) { st("🎙️ não entendi o áudio"); continue; }
        st("Você disse: «" + texto + "»");
        const r = await pedir("/api/avisos/resposta", { texto, rotina_id: av.rotina_id });
        if (!r || r.ja_resolvido) return;
        if (r.audio_b64) await tocarResposta(r.audio_b64);
        if (r.tratada && r.resultado !== "pendente") return;
        st(r.resposta || "");
      }
    } finally {
      escutando.delete(av.rotina_id);
    }
  }

  window.AILA_AVISOS_INTERNO = { criarDetector, paraWav16k };

  // -------------------------------------------------------------- eventos
  function tratarEvento(ev) {
    if (ev.tipo === "aviso") tratarAviso(ev);
    else if (ev.tipo === "resolvido") { escutaCancelada.add(ev.rotina_id); pararAudio(); removerBanner(ev.rotina_id); }
    else if (ev.tipo === "estado") (ev.avisos || []).forEach(mostrarBanner);
  }

  function processarBloco(bloco) {
    const dados = bloco.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim()).join("");
    if (!dados) return;
    try { tratarEvento(JSON.parse(dados)); } catch (e) { console.warn("[avisos] evento inválido", e); }
  }

  let espera = 1000;
  async function conectar() {
    const token = obterToken();
    if (!token) {
      marcar("off", "token não encontrado");
      console.warn("[avisos] token não encontrado; ajuste obterToken() em /chat/avisos.js");
      setTimeout(conectar, 5000);
      return;
    }
    try {
      const r = await fetch("/api/avisos/stream?cliente=" + ID_CLIENTE, {
        headers: { Authorization: "Bearer " + token }, cache: "no-store",
      });
      if (!r.ok) {
        marcar("off", r.status === 401 ? "token recusado"
          : r.status === 404 ? "rota /api/avisos não existe (reinicie o servidor)"
          : "erro HTTP " + r.status);
        throw new Error("HTTP " + r.status);
      }
      marcar("ok");
      espera = 1000;
      const leitor = r.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await leitor.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf("\n\n")) >= 0) {
          processarBloco(buf.slice(0, i));
          buf = buf.slice(i + 2);
        }
      }
    } catch (e) {
      if (estadoConexao === "ok" || motivoOffline === "conectando") motivoOffline = "sem resposta do servidor";
    }
    marcar("off", estadoConexao === "ok" ? "conexão caiu, reconectando" : undefined);
    espera = Math.min(espera * 2, 15000);
    setTimeout(conectar, espera);
  }

  conectar();
})();
