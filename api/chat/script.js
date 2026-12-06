// ============================================================
// AILA Chat Web — script.js
// Interface com rotas (SPA) + chat funcional + menu hambúrguer + PWA
// + Cérebro Vivo (fundo 3D da tela Início) + stats do grafo
// ============================================================

const API_BASE = "/api";
const TOKEN = "tR7pXq2LmZ9vKd4NbW8sHj3Fc6Gy1Qe5Ua0Oi7Tr4Mp2Sv9Dk6Lz8Bx";
const VOICE_TAGS = new Set([
    "happy", "excited", "sad", "angry", "annoyed", "curious", "sarcastic",
    "nervous", "scared", "surprised", "confused", "calm", "tired", "sleepy",
    "serious", "thoughtful", "warmly", "mischievously", "whispers", "quietly",
    "softly", "shouts", "slowly", "rushed", "laughs", "giggles", "chuckles",
    "sighs", "yawns", "clears throat", "gasps", "groans", "coughs", "sniffs",
    "sings", "crying", "short pause", "long pause", "applause", "clapping",
    "door knock", "footsteps", "yells", "hmm", "exhales", "laughs harder",
    "starts laughing", "wheezing", "snorts", "gunshot", "explosion", "swallows", "gulps",
    "alegre", "feliz", "contente", "empolgado", "empolgada", "animado", "animada",
    "entusiasmado", "entusiasmada", "zangado", "zangada", "bravo", "brava",
    "irritado", "irritada", "chateado", "chateada", "aborrecido", "aborrecida",
    "curioso", "curiosa", "sarcastico", "sarcastica", "ironico", "ironica",
    "nervoso", "nervosa", "assustado", "assustada", "com medo", "surpreso",
    "surpresa", "confuso", "confusa", "calmo", "calma", "tranquilo", "tranquila",
    "cansado", "cansada", "sonolento", "sonolenta", "com sono", "serio", "seria",
    "pensativo", "pensativa", "carinhoso", "carinhosa", "terno", "terna", "travesso",
    "travessa", "malandro", "sussurro", "sussurra", "sussurrando", "cochicho",
    "cochichando", "baixinho", "baixo", "suave", "suavemente", "grito", "gritando",
    "gritar", "devagar", "lento", "lenta", "apressado", "apressada", "rapido", "rapida",
    "risos", "riso", "rindo", "risada", "gargalhada", "risadinha", "risadinhas",
    "riso baixo", "sorrindo", "suspiro", "suspira", "suspirando", "bocejo", "boceja",
    "bocejando", "pigarro", "pigarreia", "ofegante", "ofegando", "susto", "gemido",
    "resmunga", "resmungando", "tosse", "tossindo", "fungando", "funga", "canta",
    "cantando", "chorando", "choro", "pausa", "pausa curta", "pausa longa", "aplausos",
    "palmas", "batida na porta", "toc toc", "passos",
]);

// Estado do chat
let messageHistory = [];
let isWaitingForAuth = false;
let authPromptMessage = null;
const CONVERSATION_STORAGE_KEY = "aila.selectedConversationId";
let selectedConversationId = null;
let conversationItems = [];
let conversationOffset = 0;
let conversationHasMore = false;
let conversationBusy = false;
let voiceTurnBusy = false;
let conversationReady = false;
let conversationLoading = false;
let conversationLoadGeneration = 0;
let activeChatGeneration = 0;
const MOSTRAR_TEXTO_RESPOSTA_VOZ = false;
const ESTADOS_AILA = {
    ociosa: "Ociosa",
    ouvindo: "Ouvindo",
    pensando: "Pensando",
    executando: "Executando",
    procurando: "Procurando",
    criando: "Criando",
    editando: "Editando",
    agente: "Agente trabalhando",
    falando: "Falando",
    autorizacao: "Aguardando você",
    autorizando: "Aguardando você",
    erro: "Erro",
};
const TEMPOS_ESTADO = {
    ouvindo: 30 * 60 * 1000,
    pensando: 90 * 1000,
    executando: 90 * 1000,
    procurando: 90 * 1000,
    criando: 90 * 1000,
    editando: 90 * 1000,
    agente: 90 * 1000,
    falando: 3 * 60 * 1000,
    autorizacao: 10 * 60 * 1000,
    autorizando: 10 * 60 * 1000,
    erro: 900,
};
const ATIVIDADES_VALIDAS = new Set([
    "pensando", "procurando", "criando", "editando", "agente",
    "falando", "autorizacao", "erro", "executando",
]);
let estadoAtual = "ociosa";
let timeoutEstado = null;

// Elementos DOM
const messagesContainer = document.getElementById("messages");
const inputArea = document.getElementById("input-area");
const sendBtn = document.getElementById("send-btn");
const typingIndicator = document.getElementById("typing-indicator");
const estadoIndicador = document.getElementById("aila-estado");
const estadoRotulo = document.getElementById("aila-estado-rotulo");
const toastEl = document.getElementById("toast");
const sidebar = document.getElementById("sidebar");
const overlay = document.getElementById("overlay");
const menuBtn = document.getElementById("menu-btn");
const sidebarToggle = document.getElementById("sidebar-toggle");
const page = document.querySelector(".page");
const voiceToggle = document.getElementById("voice-toggle");
const voiceToggleLabel = document.getElementById("voice-toggle-label");
const voiceCancel = document.getElementById("voice-cancel");
const voiceStatus = document.getElementById("voice-status");
const voiceLog = document.getElementById("voice-log");
const voiceResetBtn = document.getElementById("voice-reset");
const conversationListEl = document.getElementById("conversation-list");
const conversationEmptyEl = document.getElementById("conversation-empty");
const conversationNewBtn = document.getElementById("conversation-new");

let voiceRecorder = null;
let voiceStream = null;
let voiceChunks = [];
let voiceBusy = false;
let cancelarAoPararVoz = false;
let manualVoiceConversationId = null;
let voiceConversationId = null;
let manualVoicePlayer = null;
let manualVoiceObjectUrl = null;
let manualVoiceRetryButton = null;
let voiceAudioContext = null;
let pararAnaliseMicrofone = null;

function setEstado(novo, origemMotivo = "desconhecida") {
    if (!Object.hasOwn(ESTADOS_AILA, novo)) {
        console.warn(`[AILA] estado ignorado: ${String(novo)}`);
        return;
    }

    clearTimeout(timeoutEstado);
    timeoutEstado = null;
    const mudou = estadoAtual !== novo;
    estadoAtual = novo;
    if (estadoIndicador) estadoIndicador.dataset.estado = novo;
    if (estadoRotulo) estadoRotulo.textContent = ESTADOS_AILA[novo];

    if (mudou) {
        window.dispatchEvent(new CustomEvent("aila:estado", {
            detail: { estado: novo, origemMotivo },
        }));
    }

    const tempoLimite = TEMPOS_ESTADO[novo];
    if (tempoLimite) {
        timeoutEstado = window.setTimeout(() => {
            if (estadoAtual === novo) {
                setEstado(estadoAposTurno(), `timeout:${origemMotivo}`);
            }
        }, tempoLimite);
    }
}

window.AILAInterface = {
    isPushToTalkActive: () => voiceRecorder?.state === "recording" || voiceBusy || voiceTurnBusy,
    setEstado,
    getSelectedConversationId: () => selectedConversationId,
    isVoiceTurnBusy: () => voiceTurnBusy,
    ensureConversation: () => garantirConversaSelecionada(),
    ensureVoiceConversation: () => garantirConversaVoz(),
    setVoiceTurnBusy: value => setVoiceTurnBusy(value),
    refreshVoiceConversation: async id => id === voiceConversationId,
};
setEstado("ociosa", "inicializacao");

const ATIVIDADES_PASSOS = {
    entender_pedido: "pensando",
    repensar_com_resultado: "pensando",
    responder: "falando",
    autorizacao: "autorizacao",
    aprovar_tarefa: "autorizacao",
    delegar_para_agente: "agente",
    delegar_sub_agente: "agente",
    listar_pasta: "procurando",
    ler_arquivo: "procurando",
    ler_arquivo_sistema: "procurando",
    buscar_arquivo: "procurando",
    buscar_arquivos: "procurando",
    buscar_web: "procurando",
    pesquisar_web: "procurando",
    ler_pagina_web: "procurando",
    abrir_navegador: "procurando",
    carregar_contexto: "procurando",
    ler_memoria: "procurando",
    consultar_memoria: "procurando",
    lembrar: "procurando",
    criar_arquivo: "criando",
    criar_pasta: "criando",
    salvar_memoria: "criando",
    anotar: "criando",
    editar_arquivo: "editando",
    renomear_arquivo: "editando",
    mover_arquivo: "editando",
    apagar_arquivo: "editando",
    apagar_item: "editando",
    mcp_obsidian_vault_read: "procurando",
    mcp_obsidian_active_file_get_path: "procurando",
    mcp_obsidian_vault_list: "procurando",
    mcp_obsidian_vault_get_document_map: "procurando",
    mcp_obsidian_search_query: "procurando",
    mcp_obsidian_search_simple: "procurando",
    mcp_obsidian_tag_list: "procurando",
    mcp_obsidian_vault_write: "criando",
    mcp_obsidian_vault_append: "criando",
    mcp_obsidian_vault_patch: "editando",
    mcp_obsidian_vault_move: "editando",
    mcp_obsidian_vault_delete: "editando",
    mcp_gmail_search_emails: "procurando",
    mcp_gmail_get_email: "procurando",
    mcp_gmail_get_thread: "procurando",
    mcp_gmail_list_labels: "procurando",
    mcp_gmail_create_draft: "criando",
    mcp_gmail_send_email: "criando",
    mcp_gmail_delete_email: "editando",
    mcp_gmail_trash_email: "editando",
    mcp_gmail_untrash_email: "editando",
    mcp_gmail_mark_as_read: "editando",
    mcp_gmail_mark_as_unread: "editando",
    mcp_navegador_browser_navigate: "procurando",
    mcp_navegador_browser_navigate_back: "procurando",
    mcp_navegador_browser_tabs: "procurando",
    mcp_navegador_browser_snapshot: "procurando",
    mcp_navegador_browser_find: "procurando",
    mcp_navegador_browser_network_requests: "procurando",
    mcp_navegador_browser_network_request: "procurando",
    mcp_navegador_browser_console_messages: "procurando",
    mcp_navegador_browser_type: "editando",
    mcp_navegador_browser_fill_form: "editando",
    mcp_navegador_browser_click: "editando",
    mcp_navegador_browser_press_key: "editando",
    mcp_navegador_browser_file_upload: "criando",
    mcp_navegador_browser_take_screenshot: "procurando",
    mcp_navegador_browser_close: "editando",
    mcp_navegador_browser_drag: "editando",
    mcp_navegador_browser_drop: "editando",
    mcp_navegador_browser_hover: "procurando",
    mcp_navegador_browser_select_option: "editando",
    mcp_navegador_browser_wait_for: "procurando",
    mcp_navegador_browser_resize: "editando",
    mcp_navegador_browser_handle_dialog: "editando",
    vault_read: "procurando",
    vault_list: "procurando",
    vault_write: "criando",
    vault_append: "criando",
    vault_patch: "editando",
    vault_move: "editando",
    vault_delete: "editando",
    search_emails: "procurando",
    get_email: "procurando",
    get_thread: "procurando",
    list_labels: "procurando",
    create_draft: "criando",
    send_email: "criando",
    delete_email: "editando",
    trash_email: "editando",
    untrash_email: "editando",
    mark_as_read: "editando",
    mark_as_unread: "editando",
};

function classificarAtividadePasso(evento) {
    if (evento.status === "erro") return "erro";
    if (evento.status === "autorizacao") return "autorizacao";
    if (ATIVIDADES_VALIDAS.has(evento.atividade)) return evento.atividade;

    const nome = String(evento.nome || "").trim().toLowerCase().replace(/__/g, "_");
    if (Object.hasOwn(ATIVIDADES_PASSOS, nome)) return ATIVIDADES_PASSOS[nome];

    const prefixosMcp = ["mcp_obsidian_", "mcp_gmail_", "mcp_navegador_"];
    const prefixoMcp = prefixosMcp.find(prefixo => nome.startsWith(prefixo));
    const ferramenta = prefixoMcp ? nome.slice(prefixoMcp.length) : nome;
    if (Object.hasOwn(ATIVIDADES_PASSOS, ferramenta)) return ATIVIDADES_PASSOS[ferramenta];
    const partes = ferramenta.split("_");
    if (partes.some(parte => ["delegar", "delegate", "subagente"].includes(parte)) ||
        ferramenta.includes("sub_agente")) return "agente";
    if (partes.some(parte => ["ler", "listar", "buscar", "procurar", "pesquisar", "consultar", "obter", "read", "list", "search", "get", "find", "navigate", "tabs", "snapshot"].includes(parte))) {
        return "procurando";
    }
    if (partes.some(parte => ["criar", "create", "write", "append", "anotar", "gravar", "salvar"].includes(parte))) {
        return "criando";
    }
    if (partes.some(parte => ["editar", "edit", "patch", "mover", "move", "renomear", "rename", "alterar", "update", "apagar", "deletar", "remover", "delete", "click", "type", "fill"].includes(parte))) {
        return "editando";
    }
    return "executando";
}

function estadoAposTurno() {
    return voiceRecorder?.state === "recording" || window.AILAWakeMode?.active
        ? "ouvindo"
        : "ociosa";
}

function prepararContextoAudioVoz() {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return null;
    try {
        if (!voiceAudioContext) voiceAudioContext = new AudioContext();
        if (voiceAudioContext.state === "suspended") {
            voiceAudioContext.resume().catch(() => {});
        }
        return voiceAudioContext;
    } catch (erro) {
        console.warn("Não foi possível preparar a análise de áudio da AILA:", erro);
        return null;
    }
}

function acompanharAudioDaAila(player) {
    const contexto = prepararContextoAudioVoz();
    if (!contexto || contexto.state !== "running" || !window.CerebroVivo?.setAudioLevel) {
        return function () {};
    }

    try {
        const analisador = contexto.createAnalyser();
        analisador.fftSize = 256;
        analisador.smoothingTimeConstant = 0.72;
        const origem = contexto.createMediaElementSource(player);
        const amostras = new Uint8Array(analisador.fftSize);
        origem.connect(analisador);
        analisador.connect(contexto.destination);

        let quadroAudio = 0;
        const pararAnimacao = () => {
            if (quadroAudio) cancelAnimationFrame(quadroAudio);
            quadroAudio = 0;
            window.CerebroVivo.setAudioLevel(0);
        };
        const encerrarAnalise = () => {
            pararAnimacao();
            try { origem.disconnect(); } catch (_) {}
            try { analisador.disconnect(); } catch (_) {}
        };
        const atualizarNivel = () => {
            if (player.paused || player.ended) {
                pararAnimacao();
                return;
            }
            analisador.getByteTimeDomainData(amostras);
            let soma = 0;
            for (let i = 0; i < amostras.length; i++) {
                const amostra = (amostras[i] - 128) / 128;
                soma += amostra * amostra;
            }
            const rms = Math.sqrt(soma / amostras.length);
            const intensidade = Math.max(0, Math.min(1, (rms - 0.006) * 12));
            window.CerebroVivo.setAudioLevel(intensidade);
            quadroAudio = requestAnimationFrame(atualizarNivel);
        };

        player.addEventListener("playing", atualizarNivel);
        player.addEventListener("pause", pararAnimacao);
        player.addEventListener("ended", encerrarAnalise, { once: true });
        player.addEventListener("error", encerrarAnalise, { once: true });
        return encerrarAnalise;
    } catch (erro) {
        // Se a análise não estiver disponível, o áudio continua tocando normalmente.
        window.CerebroVivo?.setAudioLevel?.(0);
        console.warn("Não foi possível vincular o áudio ao grafo:", erro);
        return function () {};
    }
}

async function acompanharMicrofoneNoGrafico(stream) {
    const contexto = prepararContextoAudioVoz();
    if (!contexto || !window.CerebroVivo?.setAudioLevel) {
        return function () {};
    }

    try {
        if (contexto.state === "suspended") await contexto.resume();
        if (contexto.state !== "running") return function () {};
        const origem = contexto.createMediaStreamSource(stream);
        const analisador = contexto.createAnalyser();
        const saidaSilenciosa = contexto.createGain();
        analisador.fftSize = 256;
        const amostras = new Uint8Array(analisador.fftSize);
        analisador.smoothingTimeConstant = 0.68;
        saidaSilenciosa.gain.value = 0;
        origem.connect(analisador);
        analisador.connect(saidaSilenciosa);
        saidaSilenciosa.connect(contexto.destination);

        let quadroAudio = 0;
        let encerrada = false;
        const atualizarNivel = () => {
            if (encerrada) return;
            analisador.getByteTimeDomainData(amostras);
            let soma = 0;
            for (let i = 0; i < amostras.length; i += 1) {
                const amostra = (amostras[i] - 128) / 128;
                soma += amostra * amostra;
            }
            const rms = Math.sqrt(soma / amostras.length);
            // Reação propositalmente discreta para indicar escuta sem competir com a fala da AILA.
            const intensidade = Math.max(0, Math.min(0.65, (rms - 0.006) * 9.5));
            window.CerebroVivo.setAudioLevel(intensidade);
            quadroAudio = requestAnimationFrame(atualizarNivel);
        };
        quadroAudio = requestAnimationFrame(atualizarNivel);

        return () => {
            if (encerrada) return;
            encerrada = true;
            if (quadroAudio) cancelAnimationFrame(quadroAudio);
            try { origem.disconnect(); } catch (_) {}
            try { analisador.disconnect(); } catch (_) {}
            try { saidaSilenciosa.disconnect(); } catch (_) {}
            window.CerebroVivo?.setAudioLevel?.(0);
        };
    } catch (erro) {
        console.warn("NÃ£o foi possÃ­vel analisar o microfone para animar o grafo:", erro);
        return function () {};
    }
}

// ── PWA: registra o Service Worker ─────────────────────────
if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
        navigator.serviceWorker.register("/chat/sw.js", { updateViaCache: "none" }).then((reg) => reg.update()).catch((err) => {
            console.error("Erro ao registrar Service Worker:", err);
        });
    });
}

// ── Menu hambúrguer (mobile) ────────────────────────────────
function openSidebar() {
    sidebar.classList.add("open");
    overlay.classList.add("active");
    page?.classList.add("menu-open");
    setTimeout(() => window.dispatchEvent(new Event("resize")), 300);
}
function closeSidebar() {
    sidebar.classList.remove("open");
    overlay.classList.remove("active");
    page?.classList.remove("menu-open");
    setTimeout(() => window.dispatchEvent(new Event("resize")), 300);
}
function toggleSidebar() {
    sidebar.classList.contains("open") ? closeSidebar() : openSidebar();
}

if (menuBtn) menuBtn.addEventListener("click", toggleSidebar);
if (overlay) overlay.addEventListener("click", closeSidebar);
if (sidebarToggle && page) {
    sidebarToggle.addEventListener("click", () => {
        const recolhido = page.classList.toggle("menu-recolhido");
        sidebarToggle.textContent = recolhido ? "›" : "‹";
        sidebarToggle.setAttribute("aria-expanded", String(!recolhido));
        sidebarToggle.setAttribute("aria-label", recolhido ? "Mostrar menu" : "Recolher menu");
        sidebarToggle.title = recolhido ? "Mostrar menu" : "Recolher menu";
        setTimeout(() => window.dispatchEvent(new Event("resize")), 300);
    });
}

function definirEstadoBotaoVoz({ gravando = false, ocupado = false, texto } = {}) {
    if (!voiceToggle) return;
    voiceToggle.disabled = ocupado;
    voiceToggle.classList.toggle("gravando", gravando);
    voiceToggle.setAttribute("aria-pressed", String(gravando));
    if (voiceCancel) {
        voiceCancel.hidden = !gravando;
        voiceCancel.disabled = ocupado;
    }
    if (voiceToggleLabel && texto) voiceToggleLabel.textContent = texto;
    if (texto) {
        voiceToggle.setAttribute("aria-label", texto);
        voiceToggle.title = texto;
    }
}

function limparReproducaoVozManual() {
    manualVoiceRetryButton?.remove();
    manualVoiceRetryButton = null;
    if (manualVoicePlayer) {
        manualVoicePlayer.pause();
        manualVoicePlayer.removeAttribute("src");
        manualVoicePlayer.load();
        manualVoicePlayer.remove();
    }
    manualVoicePlayer = null;
    if (manualVoiceObjectUrl) URL.revokeObjectURL(manualVoiceObjectUrl);
    manualVoiceObjectUrl = null;
}

function obterTipoGravacao() {
    if (!window.MediaRecorder?.isTypeSupported) return "";
    return ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]
        .find(tipo => MediaRecorder.isTypeSupported(tipo)) || "";
}

async function alternarModoVoz() {
    if (voiceBusy || !voiceToggle) return;
    if (window.AILAWakeMode?.active) {
        if (voiceStatus) voiceStatus.textContent = "Desligue a escuta contínua antes de iniciar uma gravação manual.";
        return;
    }
    if (window.AILAWakeMode?.reconnecting) window.AILAWakeMode.stop();

    if (voiceRecorder?.state === "recording") {
        definirEstadoBotaoVoz({ ocupado: true, texto: "Enviando…" });
        if (voiceStatus) voiceStatus.textContent = "Transcrevendo e preparando a resposta da AILA...";
        voiceRecorder.stop();
        return;
    }

    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        if (voiceStatus) voiceStatus.textContent = !window.isSecureContext
            ? "O microfone exige HTTPS na rede local. Em localhost, a conexão pode ser HTTP."
            : "Este navegador não oferece gravação de voz compatível.";
        return;
    }

    if (voiceTurnBusy || conversationBusy) return;
    limparReproducaoVozManual();
    try {
        manualVoiceConversationId = await garantirConversaVoz();
    } catch (erro) {
        if (voiceStatus) voiceStatus.textContent = `Não consegui preparar a conversa: ${erro.message}`;
        return;
    }
    setVoiceTurnBusy(true);

    // Retoma o contexto durante o gesto do usuário para respeitar a política do navegador.
    prepararContextoAudioVoz();

    try {
        voiceStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (!document.getElementById("view-aila")?.classList.contains("active")) {
            voiceStream.getTracks().forEach(track => track.stop());
            voiceStream = null;
            setVoiceTurnBusy(false);
            return;
        }
        const tipo = obterTipoGravacao();
        pararAnaliseMicrofone?.();
        pararAnaliseMicrofone = await acompanharMicrofoneNoGrafico(voiceStream);
        voiceRecorder = new MediaRecorder(voiceStream, tipo ? { mimeType: tipo } : undefined);
        cancelarAoPararVoz = false;
        voiceChunks = [];
        voiceRecorder.addEventListener("dataavailable", evento => {
            if (evento.data?.size) voiceChunks.push(evento.data);
            if (voiceRecorder?.state === "recording") setEstado("ouvindo", "gravacao-manual");
        });
        voiceRecorder.addEventListener("stop", () => {
            const mime = voiceRecorder?.mimeType || tipo || "audio/webm";
            const gravacao = new Blob(voiceChunks, { type: mime });
            pararAnaliseMicrofone?.();
            pararAnaliseMicrofone = null;
            voiceStream?.getTracks().forEach(track => track.stop());
            voiceStream = null;
            voiceRecorder = null;
            voiceChunks = [];
            if (cancelarAoPararVoz) {
                cancelarAoPararVoz = false;
                manualVoiceConversationId = null;
                setVoiceTurnBusy(false);
                setEstado("ociosa", "gravacao-cancelada");
                return;
            }
            if (!gravacao.size) {
                setEstado("erro", "gravacao-vazia");
                definirEstadoBotaoVoz({ texto: "Falar" });
                if (voiceStatus) voiceStatus.textContent = "Não recebi áudio. Toque para tentar novamente.";
                manualVoiceConversationId = null;
                setVoiceTurnBusy(false);
                return;
            }
            processarAudioVoz(gravacao, manualVoiceConversationId);
        }, { once: true });
        voiceRecorder.start();
        setEstado("ouvindo", "gravacao-manual");
        definirEstadoBotaoVoz({ gravando: true, texto: "Enviar" });
        if (voiceStatus) voiceStatus.textContent = "Estou ouvindo. Toque novamente quando terminar de falar.";
    } catch (erro) {
        pararAnaliseMicrofone?.();
        pararAnaliseMicrofone = null;
        voiceStream?.getTracks().forEach(track => track.stop());
        voiceStream = null;
        voiceRecorder = null;
        manualVoiceConversationId = null;
        setVoiceTurnBusy(false);
        setEstado("erro", "falha-ao-abrir-microfone");
        definirEstadoBotaoVoz({ texto: "Falar" });
        if (voiceStatus) {
            voiceStatus.textContent = erro.name === "NotAllowedError"
                ? "Permita o acesso ao microfone para usar o modo de voz."
                : `Não consegui acessar o microfone: ${erro.message}`;
        }
    }
}

async function converterGravacaoParaWav16k(gravacao) {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    const OfflineAudioContextClass = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    if (!AudioContextClass || !OfflineAudioContextClass) {
        throw new Error("Este navegador nao oferece conversao local de audio para WAV.");
    }

    const contexto = new AudioContextClass();
    let decodificado;
    try {
        decodificado = await contexto.decodeAudioData(await gravacao.arrayBuffer());
    } finally {
        if (contexto.state !== "closed") await contexto.close().catch(() => {});
    }

    const taxaSaida = 16000;
    const quadrosSaida = Math.max(1, Math.ceil(decodificado.duration * taxaSaida));
    const contextoOffline = new OfflineAudioContextClass(1, quadrosSaida, taxaSaida);
    const mono = contextoOffline.createBuffer(1, decodificado.length, decodificado.sampleRate);
    const destino = mono.getChannelData(0);
    for (let canal = 0; canal < decodificado.numberOfChannels; canal += 1) {
        const origem = decodificado.getChannelData(canal);
        for (let quadro = 0; quadro < origem.length; quadro += 1) {
            destino[quadro] += origem[quadro] / decodificado.numberOfChannels;
        }
    }

    const fonte = contextoOffline.createBufferSource();
    fonte.buffer = mono;
    fonte.connect(contextoOffline.destination);
    fonte.start();
    const audio16k = await contextoOffline.startRendering();
    const amostras = audio16k.getChannelData(0);

    const wav = new ArrayBuffer(44 + amostras.length * 2);
    const view = new DataView(wav);
    const escreverTexto = (posicao, texto) => {
        for (let i = 0; i < texto.length; i += 1) view.setUint8(posicao + i, texto.charCodeAt(i));
    };
    escreverTexto(0, "RIFF");
    view.setUint32(4, wav.byteLength - 8, true);
    escreverTexto(8, "WAVE");
    escreverTexto(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, taxaSaida, true);
    view.setUint32(28, taxaSaida * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    escreverTexto(36, "data");
    view.setUint32(40, amostras.length * 2, true);
    for (let i = 0; i < amostras.length; i += 1) {
        const amostra = Math.max(-1, Math.min(1, amostras[i] || 0));
        view.setInt16(44 + i * 2, amostra < 0 ? amostra * 0x8000 : amostra * 0x7fff, true);
    }
    return new Blob([wav], { type: "audio/wav" });
}

async function processarAudioVoz(gravacao, expectedConversationId) {
    voiceBusy = true;
    setEstado("pensando", "processamento-de-audio");
    definirEstadoBotaoVoz({ ocupado: true, texto: "Processando…" });
    if (voiceStatus) voiceStatus.textContent = "Convertendo e enviando sua fala para a AILA...";

    try {
        let audioEnvio = gravacao;
        let mime = (gravacao.type || "audio/webm").split(";", 1)[0];
        let extensao = mime.includes("/") ? mime.split("/")[1].replace("x-wav", "wav") : "webm";
        try {
            audioEnvio = await converterGravacaoParaWav16k(gravacao);
            mime = "audio/wav";
            extensao = "wav";
        } catch (erroConversao) {
            console.warn("Nao foi possivel converter localmente para WAV:", erroConversao);
            throw new Error("Nao consegui preparar o audio localmente. Verifique o suporte de audio do navegador e tente novamente.");
        }

        const requestController = new AbortController();
        const requestTimeout = window.setTimeout(() => requestController.abort(), 180000);
        let response;
        try {
            response = await fetch(`${API_BASE}/voice/chat`, {
                method: "POST",
                headers: {
                    "Authorization": `Bearer ${TOKEN}`,
                    "Content-Type": mime,
                    "X-Audio-Filename": `fala.${extensao}`,
                    "X-Conversation-ID": expectedConversationId,
                },
                body: audioEnvio,
                signal: requestController.signal,
            });
        } finally {
            clearTimeout(requestTimeout);
        }
        const data = await response.json();
        if (response.status === 401 || response.status === 403) throw new Error("Autenticação rejeitada pela API de voz. Recarregue a interface e tente novamente.");
        if (!response.ok || !data.ok) throw new Error(data.detail || "Falha ao processar a fala.");
        if (!data.conversation_id || data.conversation_id !== expectedConversationId || expectedConversationId !== voiceConversationId) {
            throw new Error("O servidor respondeu com uma conversa de voz diferente da sessão atual.");
        }

        if (MOSTRAR_TEXTO_RESPOSTA_VOZ && data.resposta && voiceLog) {
            const entrada = document.createElement("div");
            entrada.className = "voice-entry";
            const rotulo = document.createElement("strong");
            rotulo.textContent = "AILA";
            const conteudo = document.createElement("div");
            conteudo.textContent = data.resposta;
            entrada.append(rotulo, conteudo);
            voiceLog.appendChild(entrada);
            voiceLog.scrollTop = voiceLog.scrollHeight;
        }

        if (data.audio_base64) {
            const tamanhoBytes = Math.floor(data.audio_base64.length * 3 / 4) - (data.audio_base64.endsWith("==") ? 2 : data.audio_base64.endsWith("=") ? 1 : 0);
            console.log(`[AILA] áudio recebido: ${tamanhoBytes} bytes (${data.audio_base64.length} bytes em base64)`);
            const bytes = Uint8Array.from(atob(data.audio_base64), caractere => caractere.charCodeAt(0));
            const url = URL.createObjectURL(new Blob([bytes], { type: data.audio_mime_type || "audio/mpeg" }));
            manualVoiceObjectUrl = url;
            const player = document.createElement("audio");
            manualVoicePlayer = player;
            player.className = "voice-audio-player";
            player.controls = true;
            player.hidden = true;
            player.src = url;
            document.body.appendChild(player);
            player.addEventListener("ended", () => {
                if (manualVoicePlayer === player) limparReproducaoVozManual();
            }, { once: true });
            acompanharAudioDaAila(player);
            if (voiceStatus) voiceStatus.textContent = "A AILA está respondendo por voz...";
            player.addEventListener("ended", () => setEstado("ociosa", "fim-do-audio"), { once: true });
            player.addEventListener("error", () => setEstado("erro", "falha-na-reproducao"), { once: true });
            try {
                const fimDaReproducao = new Promise(resolve => {
                    player.addEventListener("ended", resolve, { once: true });
                    player.addEventListener("error", () => resolve(new Error(`Falha na mídia de áudio (código ${player.error?.code ?? "desconhecido"}).`)), { once: true });
                });
                if (voiceAudioContext && voiceAudioContext.state !== "running") await voiceAudioContext.resume();
                setEstado("falando", "inicio-do-audio");
                await player.play();
                const fimComTempoLimite = promiseComTempoLimite(fimDaReproducao, 10 * 60 * 1000, "A reprodução de voz excedeu o tempo limite.");
                const erroMidia = await fimComTempoLimite;
                if (erroMidia instanceof Error) throw erroMidia;
            } catch (erroReproducao) {
                console.warn("[AILA] reprodução falhou:", {
                    name: erroReproducao.name,
                    message: erroReproducao.message,
                    audioContextState: voiceAudioContext?.state,
                    mediaErrorCode: player.error?.code ?? null,
                }, erroReproducao);
                if (voiceLog) {
                    const retryButton = document.createElement("button");
                    retryButton.type = "button";
                    retryButton.textContent = "Toque para reproduzir áudio";
                    retryButton.addEventListener("click", async () => {
                        try {
                            if (voiceAudioContext && voiceAudioContext.state !== "running") await voiceAudioContext.resume();
                            setEstado("falando", "reproducao-manual");
                            await player.play();
                            retryButton.remove();
                            manualVoiceRetryButton = null;
                            if (voiceStatus) voiceStatus.textContent = "A AILA está respondendo por voz...";
                        } catch (erroRepeticao) {
                            console.warn("[AILA] reprodução manual também falhou:", erroRepeticao);
                            if (voiceStatus) voiceStatus.textContent = `Não foi possível reproduzir o áudio: ${erroRepeticao.message}`;
                        }
                    });
                    manualVoiceRetryButton = retryButton;
                    voiceLog.appendChild(retryButton);
                }
                if (voiceStatus) voiceStatus.textContent = "Resposta pronta. Toque para permitir a reprodução de áudio.";
            }
        } else if (data.audio_erro) {
            if (voiceStatus) voiceStatus.textContent = `A resposta apareceu em texto, mas a síntese de voz falhou: ${data.audio_erro}`;
        }
    } catch (erro) {
        setEstado("erro", "falha-no-chat-de-voz");
        if (voiceStatus) voiceStatus.textContent = `Não consegui concluir a conversa por voz: ${erro.message}`;
    } finally {
        window.CerebroVivo?.setAudioLevel?.(0);
        voiceBusy = false;
        manualVoiceConversationId = null;
        if (!manualVoiceRetryButton) limparReproducaoVozManual();
        setVoiceTurnBusy(false);
        definirEstadoBotaoVoz({ texto: "Falar" });
        if (voiceStatus && !voiceStatus.textContent.startsWith("Não consegui") && !voiceStatus.textContent.startsWith("A resposta apareceu") && !voiceStatus.textContent.startsWith("Resposta pronta")) {
            voiceStatus.textContent = "Toque no botão para falar novamente.";
        }
        if (estadoAtual === "pensando" || estadoAtual === "falando") {
            setEstado("ociosa", "fim-do-chat-de-voz");
        }
    }
}

function cancelarGravacaoVoz() {
    pararAnaliseMicrofone?.();
    pararAnaliseMicrofone = null;
    if (voiceRecorder?.state === "recording") {
        cancelarAoPararVoz = true;
        voiceRecorder.stop();
    } else {
        voiceRecorder = null;
        voiceChunks = [];
    }
    voiceStream?.getTracks().forEach(track => track.stop());
    voiceStream = null;
    manualVoiceConversationId = null;
    setVoiceTurnBusy(false);
    setEstado("ociosa", "gravacao-cancelada");
    definirEstadoBotaoVoz({ texto: "Falar" });
    if (voiceStatus) voiceStatus.textContent = "Gravação cancelada. O áudio não foi enviado.";
}

// ── Toast de aviso ──────────────────────────────────────────
function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.className = "toast show";
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => { toastEl.className = "toast"; }, 3200);
}

// ── Botão Enviar funcional (acende quando tem mensagem) ────
function setSendEnabled() {
    sendBtn.disabled = !inputArea.value.trim() || !conversationReady || conversationBusy || conversationLoading;
}

function atualizarSaudacao() {
    const hora = Number(new Intl.DateTimeFormat("pt-BR", {
        timeZone: "America/Sao_Paulo",
        hour: "numeric",
        hourCycle: "h23",
    }).format(new Date()));
    const periodo = hora >= 5 && hora < 12 ? "Bom dia"
        : hora >= 12 && hora < 18 ? "Boa tarde"
        : "Boa noite";
    const titulo = document.getElementById("welcome-title");
    if (titulo) titulo.textContent = `${periodo}, Sr Luan. Como posso ajudá-lo?`;
}

function ajustarLayoutInicialChat(boasVindas) {
    const chatView = document.getElementById("view-chat");
    const welcomeScreen = chatView?.querySelector(".welcome-screen");
    const inputContainer = inputArea.closest(".input-container");
    if (!chatView || !welcomeScreen || !inputContainer) return;

    chatView.classList.toggle("chat-welcome", boasVindas);
    if (boasVindas) {
        welcomeScreen.appendChild(inputContainer);
    } else {
        messagesContainer.after(inputContainer);
    }
    // O grafo acompanha o modo do chat: em foco nas boas-vindas, como fundo na conversa.
    if (viewAtual === "chat") ajustarPosicaoGrafico("chat", boasVindas);
}

function ajustarPosicaoGrafico(nomeView, chatEmBoasVindas = false) {
    const cerebroEl = document.getElementById("cerebro-vivo");
    const ailaGraphSpace = document.getElementById("aila-graph-space");
    const welcomeGraphSpace = document.getElementById("welcome-graph-space");
    if (!cerebroEl) return;

    const destino = nomeView === "aila"
        ? ailaGraphSpace
        : nomeView === "chat" && chatEmBoasVindas
            ? welcomeGraphSpace
            : null;

    if (destino) {
        destino.appendChild(cerebroEl);
        cerebroEl.classList.add("graph-focus");
        cerebroEl.classList.remove("oculto", "fundo");
    } else {
        if (cerebroEl.parentElement !== document.body) {
            document.body.insertBefore(cerebroEl, document.body.firstChild);
        }
        cerebroEl.classList.remove("graph-focus", "oculto");
        // No chat com conversa o grafo NÃO desaparece: vira fundo do histórico.
        cerebroEl.classList.toggle("fundo", nomeView === "chat");
    }
    window.dispatchEvent(new Event("resize"));
}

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

        const lista = document.getElementById("inicio-hubs-lista");
        if (lista) {
            if (Array.isArray(data.hubs) && data.hubs.length) {
                lista.innerHTML = data.hubs.slice(0, 8).map(h => {
                    const nome = h.id.split("/").pop().replace(/_/g, " ");
                    return `<span class="hub-chip" title="${h.id}">${nome} <b>${h.grau}</b></span>`;
                }).join("");
            } else {
                lista.innerHTML = `<span class="hub-chip sem-hubs">Ainda sem conexões no vault</span>`;
            }
        }
    } catch (error) {
        console.error("Erro ao carregar stats do grafo:", error);
    }
}

// ── Projetos: grade de cards (tela Projetos) ───────────────
// Lê GET /api/projetos (mesmo Bearer da tela Início) e desenha os cards.
// Nada é escrito: a tela só consulta plano, código, cofre e última atividade.
const PROJETOS_STATUS_COR = {
    "CONCLUÍDO": ["#5FD08A", "rgba(95,208,138,0.14)"],
    "PRONTO PARA APROVAÇÃO": ["#E8A857", "rgba(232,168,87,0.14)"],
    "RASCUNHO": ["#B48CE8", "rgba(180,140,232,0.14)"],
    "AGUARDANDO": ["#7FC4E8", "rgba(127,196,232,0.14)"],
    "SEM PLANO": ["#6B7A84", "rgba(107,122,132,0.14)"],
};

let projetosCarregando = false;

function escaparHtml(texto) {
    return String(texto === null || texto === undefined ? "" : texto)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function textoAtividade(projeto) {
    const dias = projeto.dias_ultima_atividade;
    if (dias === null || dias === undefined) return "Sem atividade registrada";
    if (dias === 0) return "Última atividade hoje";
    return `Última atividade há ${dias} dia${dias === 1 ? "" : "s"}`;
}

function projetoNoLegado(projeto) {
    const raiz = projeto.codigo && projeto.codigo.raiz;
    return raiz === "legado" || Boolean(projeto.copia_no_legado);
}

function cardProjeto(projeto) {
    const cor = PROJETOS_STATUS_COR[projeto.status] || PROJETOS_STATUS_COR["SEM PLANO"];
    const totalFases = projeto.fases_total || 4;
    const fases = Math.max(0, Math.min(projeto.fases_concluidas || 0, totalFases));
    const pctFases = Math.round((fases / totalFases) * 100);
    const arquivos = projeto.arquivos || 0;
    const linguagem = projeto.linguagem && projeto.linguagem !== "—" ? projeto.linguagem : "sem código";
    const selo = projetoNoLegado(projeto)
        ? `<span class="projeto-legado" title="Código na raiz de legado ou cópia dela">legado</span>`
        : "";
    return `
      <article class="projeto-card" data-slug="${escaparHtml(projeto.slug)}">
        <div class="projeto-topo">
          <h3 class="projeto-nome">${escaparHtml(projeto.nome || projeto.slug)}</h3>
        </div>
        <div class="projeto-barra" role="img" aria-label="${fases} de ${totalFases} fases concluídas">
          <span style="width:${pctFases}%"></span>
        </div>
        <div class="projeto-linha"><span>${fases}/${totalFases} fases</span><span>${escaparHtml(textoAtividade(projeto))}</span></div>
        <div class="projeto-linha"><span>${arquivos} arquivo${arquivos === 1 ? "" : "s"}</span><span>${escaparHtml(linguagem)}</span></div>
        <div class="projeto-rodape">
          ${selo}
          <button class="projeto-abrir" type="button" data-slug="${escaparHtml(projeto.slug)}">Abrir</button>
        </div>
        <div class="projeto-status-linha">
          <span class="projeto-status" style="color:${cor[0]};background:${cor[1]}">${escaparHtml(projeto.status)}</span>
        </div>
      </article>`;
}

function definirEstadoProjetos(texto, comBotao) {
    const estado = document.getElementById("projetos-estado");
    const estadoTexto = document.getElementById("projetos-estado-texto");
    const botao = document.getElementById("projetos-tentar");
    if (estadoTexto) estadoTexto.textContent = texto;
    if (botao) botao.hidden = !comBotao;
    if (estado) estado.hidden = false;
}

async function carregarProjetos(forcar = false) {
    const grade = document.getElementById("projetos-grade");
    if (!grade || projetosCarregando) return;
    projetosCarregando = true;
    if (!grade.children.length) definirEstadoProjetos("Carregando projetos...", false);
    try {
        const url = `${API_BASE}/projetos${forcar ? "?forcar=true" : ""}`;
        const resposta = await fetch(url, {
            headers: { "Authorization": `Bearer ${TOKEN}` }
        });
        const dados = await resposta.json();
        if (!resposta.ok || !dados.ok) {
            throw new Error(dados && dados.detail ? dados.detail : `Erro ${resposta.status} ao carregar projetos`);
        }
        const lista = Array.isArray(dados.projetos) ? dados.projetos : [];
        grade.innerHTML = lista.map(cardProjeto).join("");
        if (lista.length) {
            const estado = document.getElementById("projetos-estado");
            if (estado) estado.hidden = true;
        } else {
            definirEstadoProjetos("Nenhum projeto encontrado nas fontes configuradas.", false);
        }
        const avisos = document.getElementById("projetos-avisos");
        if (avisos) {
            const itens = Array.isArray(dados.avisos) ? dados.avisos : [];
            avisos.hidden = itens.length === 0;
            avisos.innerHTML = itens.map(a =>
                `<span class="projetos-aviso">⚠ ${escaparHtml(a.motivo)} — ${escaparHtml(a.caminho)}</span>`
            ).join("");
        }
    } catch (erro) {
        console.error("Erro ao carregar projetos:", erro);
        grade.innerHTML = "";
        definirEstadoProjetos(`Não consegui carregar os projetos: ${erro.message || erro}`, true);
        const avisos = document.getElementById("projetos-avisos");
        if (avisos) {
            avisos.hidden = true;
            avisos.innerHTML = "";
        }
    } finally {
        projetosCarregando = false;
    }
}

// ── Projetos: painel lateral de detalhe ────────────────────
// Abre com GET /api/projetos/{slug} sobre a própria view; fecha no × ou Esc.
// O plano (texto) é renderizado em modo leitura, sempre escapado (sem XSS).
let projetoPainelAtual = null;

function fecharPainelProjeto() {
    const painel = document.getElementById("projeto-painel");
    if (!painel) return;
    painel.hidden = true;
    projetoPainelAtual = null;
}

function formatarInlinePlano(texto) {
    let html = escaparHtml(texto);
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    return html;
}

function renderizarMarkdownPlano(texto) {
    const linhas = String(texto || "").replace(/\r\n/g, "\n").split("\n");
    const partes = [];
    let tipoLista = null;
    let tabela = [];

    const celulas = (linha) => linha.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
    const linhaSeparadora = (linha) => {
        const cs = celulas(linha);
        return cs.length > 0 && cs.every(c => c === "" || /^:?-{2,}:?$/.test(c));
    };
    const fecharLista = () => {
        if (tipoLista) {
            partes.push(`</${tipoLista}>`);
            tipoLista = null;
        }
    };
    const fecharTabela = () => {
        if (!tabela.length) return;
        const uteis = tabela.filter(l => !linhaSeparadora(l));
        if (uteis.length) {
            const cabecalho = celulas(uteis[0]);
            const corpo = uteis.slice(1);
            const th = cabecalho.map(c => `<th>${formatarInlinePlano(c)}</th>`).join("");
            const trs = corpo.map(l => `<tr>${celulas(l).map(c => `<td>${formatarInlinePlano(c)}</td>`).join("")}</tr>`).join("");
            partes.push(`<table><thead><tr>${th}</tr></thead><tbody>${trs}</tbody></table>`);
        }
        tabela = [];
    };
    const abrirLista = (tipo) => {
        fecharTabela();
        if (tipoLista !== tipo) {
            fecharLista();
            partes.push(`<${tipo}>`);
            tipoLista = tipo;
        }
    };

    linhas.forEach((linha) => {
        const conteudo = linha.trim();
        if (!conteudo) {
            fecharLista();
            fecharTabela();
            return;
        }
        if (conteudo.startsWith("|")) {
            fecharLista();
            tabela.push(conteudo);
            return;
        }
        fecharTabela();
        const titulo = conteudo.match(/^(#{1,6})\s+(.*)$/);
        if (titulo) {
            fecharLista();
            const nivel = titulo[1].length;
            partes.push(`<h${nivel}>${formatarInlinePlano(titulo[2])}</h${nivel}>`);
            return;
        }
        const itemNaoOrdenado = conteudo.match(/^[-*]\s+(.*)$/);
        if (itemNaoOrdenado) {
            abrirLista("ul");
            partes.push(`<li>${formatarInlinePlano(itemNaoOrdenado[1])}</li>`);
            return;
        }
        const itemOrdenado = conteudo.match(/^\d+[.)]\s+(.*)$/);
        if (itemOrdenado) {
            abrirLista("ol");
            partes.push(`<li>${formatarInlinePlano(itemOrdenado[1])}</li>`);
            return;
        }
        fecharLista();
        partes.push(`<p>${formatarInlinePlano(conteudo)}</p>`);
    });
    fecharLista();
    fecharTabela();
    return partes.join("");
}

function montarPainelProjeto(dados) {
    const projeto = dados.projeto || {};
    const plano = dados.plano || {};
    const documentos = dados.documentos || {};
    const codigo = dados.codigo || {};
    const avisos = Array.isArray(dados.avisos) ? dados.avisos : [];
    const cor = PROJETOS_STATUS_COR[projeto.status] || PROJETOS_STATUS_COR["SEM PLANO"];

    const pill = `<span class="projeto-status" style="color:${cor[0]};background:${cor[1]}">${escaparHtml(projeto.status)}</span>`;

    const codigoHtml = codigo.presente
        ? `<div class="projeto-painel-codigo"><code>${escaparHtml(codigo.caminho)}</code> <span class="projeto-legado">${escaparHtml(codigo.rotulo_raiz || "")}</span></div>
           <span>${codigo.arquivos || 0} arquivos · ${escaparHtml(codigo.linguagem || "linguagem não detectada")}${codigo.tem_git ? " · git" : ""}</span>`
        : `<span class="projeto-painel-codigo">Código não encontrado nas raízes configuradas.</span>`;

    const docsHtml = (documentos.itens || []).map(item => {
        const marca = item.presente ? "✓" : "—";
        const classe = item.presente ? "doc-presente" : "doc-faltando";
        const sufixo = item.presente ? "" : " (faltando)";
        return `<li class="${classe}">${marca} ${escaparHtml(item.nome)}${sufixo}</li>`;
    }).join("");

    const avisosHtml = avisos.length
        ? `<div class="projetos-avisos">${avisos.map(a => `<span class="projetos-aviso">⚠ ${escaparHtml(a.motivo)} — ${escaparHtml(a.caminho)}</span>`).join("")}</div>`
        : "";

    const planoHtml = plano.existe && plano.texto
        ? `<section class="projeto-painel-secao">
             <span class="projeto-painel-rotulo">Plano</span>
             <div class="projeto-plano">${renderizarMarkdownPlano(plano.texto)}</div>
           </section>`
        : `<div class="projeto-painel-erro">Este projeto não tem plano em docs/planos — mostrando apenas o resumo do código.</div>`;

    return `
      <h2 class="projeto-painel-titulo">${escaparHtml(projeto.nome || projeto.slug)}</h2>
      <div>${pill}</div>
      ${avisosHtml}
      ${planoHtml}
      <section class="projeto-painel-secao">
        <span class="projeto-painel-rotulo">Documentos</span>
        <ul class="projeto-docs">${docsHtml}</ul>
      </section>
      <section class="projeto-painel-secao">
        <span class="projeto-painel-rotulo">Código</span>
        ${codigoHtml}
      </section>`;
}

async function abrirProjeto(slug) {
    const painel = document.getElementById("projeto-painel");
    const conteudo = document.getElementById("projeto-painel-conteudo");
    if (!painel || !conteudo || !slug) return;
    projetoPainelAtual = slug;
    painel.hidden = false;
    conteudo.innerHTML = `<div class="projeto-painel-estado">Carregando ${escaparHtml(slug)}...</div>`;
    try {
        const resposta = await fetch(`${API_BASE}/projetos/${encodeURIComponent(slug)}`, {
            headers: { "Authorization": `Bearer ${TOKEN}` }
        });
        const dados = await resposta.json();
        if (!resposta.ok || !dados.ok) {
            throw new Error(dados && dados.detail ? dados.detail : `Erro ${resposta.status} ao abrir o projeto`);
        }
        if (projetoPainelAtual !== slug) return; // trocou de card enquanto carregava
        conteudo.innerHTML = montarPainelProjeto(dados);
    } catch (erro) {
        if (projetoPainelAtual !== slug) return;
        conteudo.innerHTML = `<div class="projeto-painel-erro">${escaparHtml(erro.message || String(erro))}</div>`;
    }
}

function setupPainelProjetos() {
    const grade = document.getElementById("projetos-grade");
    if (grade) {
        grade.addEventListener("click", (evento) => {
            const botao = evento.target.closest(".projeto-abrir");
            if (botao) abrirProjeto(botao.dataset.slug);
        });
    }
    const fechar = document.getElementById("projeto-painel-fechar");
    if (fechar) fechar.addEventListener("click", fecharPainelProjeto);
    document.addEventListener("keydown", (evento) => {
        if (evento.key === "Escape") fecharPainelProjeto();
    });
}

// ── Navegação entre rotas (views) ──────────────────────────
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

let viewAtual = "chat";

function showView(nome) {
    if (!VIEWS.includes(nome)) return;
    viewAtual = nome;
    sidebar?.classList.toggle("chat-route", nome === "chat");

    VIEWS.forEach(v => {
        const el = document.getElementById(`view-${v}`);
        if (el) el.classList.toggle("active", v === nome);
    });

    Object.entries(ROTAS_MENU).forEach(([rotaId, viewNome]) => {
        const btn = document.getElementById(rotaId);
        if (btn) btn.classList.toggle("ativo", viewNome === nome);
    });

    const chatEmBoasVindas = nome === "chat" && messageHistory.length === 0;
    if (nome !== "aila") {
        if (voiceRecorder?.state === "recording") cancelarGravacaoVoz();
    }
    ajustarLayoutInicialChat(chatEmBoasVindas);
    ajustarPosicaoGrafico(nome, chatEmBoasVindas);

    // Tela Projetos: recarrega ao entrar (a cada 60 s enquanto estiver aberta)
    if (nome === "projetos") carregarProjetos();

    // Cérebro Vivo: sempre visível — mais forte na tela Início, discreto nas outras
    if (window.CerebroVivo) {
        const cerebroEl = document.getElementById("cerebro-vivo");
        window.CerebroVivo.setVisivel(true);
        if (cerebroEl) {
            // Três modos do Cérebro Vivo:
            //  - "foco":  grafo em cor cheia dentro de um espaço dedicado (chat inicial, tela AILA)
            //  - "fundo": grafo servindo de pano de fundo atrás da conversa
            //  - "sutil": presença discreta nas demais rotas
            const modoGrafo = (nome === "chat")
                ? (chatEmBoasVindas ? "foco" : "fundo")
                : (nome === "aila" || nome === "inicio" ? "foco" : "sutil");
            cerebroEl.classList.toggle("sutil", modoGrafo === "sutil");
            cerebroEl.classList.toggle("fundo", modoGrafo === "fundo");
        }
        if (nome === "inicio") carregarStats();
    }

    // No mobile, fecha o menu após navegar
    closeSidebar();

    if (nome === "chat") {
        if (!chatEmBoasVindas && window.innerWidth > 768) inputArea.focus();
        scrollToBottom();
    }
}

function setupRotas() {
    Object.entries(ROTAS_MENU).forEach(([rotaId, viewNome]) => {
        const btn = document.getElementById(rotaId);
        if (btn) btn.addEventListener("click", () => showView(viewNome));
    });
}

// Inicialização
document.addEventListener("DOMContentLoaded", () => {
    inputArea.addEventListener("keydown", handleKeydown);
    sendBtn.addEventListener("click", sendMessage);
    if (voiceToggle) voiceToggle.addEventListener("click", alternarModoVoz);
    if (voiceCancel) voiceCancel.addEventListener("click", cancelarGravacaoVoz);
    inputArea.addEventListener("input", () => {
        setSendEnabled();
        inputArea.style.height = "auto";
        inputArea.style.height = Math.min(inputArea.scrollHeight, 160) + "px";
    });
    atualizarSaudacao();
    setSendEnabled();
    setupRotas();
    setupPainelProjetos(); // Abrir, botão × e Esc do painel de detalhe
    const botaoTentarProjetos = document.getElementById("projetos-tentar");
    if (botaoTentarProjetos) botaoTentarProjetos.addEventListener("click", () => carregarProjetos(true));
    showView(viewAtual); // sincroniza o Cérebro Vivo com a rota inicial (chat)
    inicializarConversas();

    // Mantém os stats da tela Início atualizados (o Cérebro Vivo
    // também faz polling do grafo a cada 60s)
    setInterval(() => {
        if (viewAtual === "inicio") carregarStats();
        if (viewAtual === "projetos") carregarProjetos();
    }, 60000);

});

function handleKeydown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
}

// ── Pensamentos visíveis em tempo real (SSE de /chat/stream) ──
// O backend manda `categoria` (nativa|mcp|agente|memoria) para escolher o ícone.
const PASSOS_ICONES = { nativa: "✦", mcp: "⚙", agente: "🧠", memoria: "🗂" };
let passosTurno = new Map();
let passosTurnoInicio = 0;
let passosTurnoFim = 0;
let passosColapsados = false;

function iniciarTurnoPassos() {
    // Preserva o resumo do turno anterior no histórico (não apaga a lista dele).
    const anterior = document.getElementById("passos-turno");
    if (anterior) {
        anterior.removeAttribute("id");
        anterior.classList.add("passos-anterior");
    }
    passosTurno = new Map();
    passosTurnoInicio = Date.now();
    passosTurnoFim = 0;
    passosColapsados = false;
    return obterContainerPassos();
}

function obterContainerPassos() {
    let container = document.getElementById("passos-turno");
    if (container) return container;
    container = document.createElement("div");
    container.className = "passos";
    container.id = "passos-turno";
    const ultimaUsuario = [...messagesContainer.querySelectorAll(".message.user")].pop();
    if (ultimaUsuario) ultimaUsuario.after(container);
    else messagesContainer.appendChild(container);
    return container;
}

function formatarDuracaoPasso(ms) {
    const valor = Number(ms);
    if (!Number.isFinite(valor) || valor < 0) return "";
    return valor >= 1000 ? `(${(valor / 1000).toFixed(1)}s)` : `(${Math.round(valor)}ms)`;
}

function frasePensamento(evento) {
    const nome = String(evento.nome || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const rotulo = String(evento.rotulo || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const categoria = evento.categoria || "nativa";
    const referencia = `${nome} ${rotulo}`;

    if (/memoria|obsidian|conhecimento|lembrar/.test(referencia) && /ler|consult|buscar|lembr/.test(referencia)) {
        return "Consultando a memória...";
    }
    if (/salvar_memoria|anotar|criar_arquivo/.test(nome)) return "Escrevendo uma nota no cofre...";
    if (/ler_arquivo|lendo arquivo/.test(referencia)) return "Lendo um arquivo...";
    if (/buscar_web|pesquisar_web|pesquisando na web/.test(referencia)) return "Pesquisando na web...";
    if (/delegar|subagente|agente/.test(referencia) || categoria === "agente") return "Chamando um agente para ajudar...";
    if (/responder|escrevendo a resposta/.test(referencia)) return "Preparando a resposta...";
    if (/executar_comando|rodar_comando|executando comando/.test(referencia)) return "Executando uma tarefa...";
    if (/buscar|procurar|pesquisar/.test(referencia)) return "Procurando as informações necessárias...";
    if (categoria === "mcp") return "Consultando uma ferramenta externa...";

    const rotuloSeguro = String(evento.rotulo || evento.nome || "")
        .replace(/\s+/g, " ")
        .trim();
    const temReferenciaPrivada = /[\\/]|(?:^|\s)[\w.-]+\.[a-z0-9]{1,8}(?:$|\s)|token|senha|password|api[_-]?key/i.test(rotuloSeguro);
    if (!rotuloSeguro || temReferenciaPrivada || rotuloSeguro.length > 42) {
        return "Trabalhando em uma tarefa...";
    }
    return `Trabalhando em ${rotuloSeguro.toLocaleLowerCase("pt-BR")}...`;
}

function atualizarVisibilidadePassos(container) {
    const linhas = [...container.querySelectorAll(".passo")];
    linhas.forEach((linha, indice) => {
        linha.classList.toggle("passo-antigo", indice < linhas.length - 1);
        linha.classList.toggle("passo-oculto", indice < linhas.length - 2);
    });
}

function renderizarPasso(evento) {
    if (!evento || !evento.id) return;
    const container = obterContainerPassos();
    const status = evento.status || "executando";
    const categoria = evento.categoria || "nativa";
    let linha = passosTurno.get(evento.id);

    if (!linha || !linha.isConnected) {
        linha = document.createElement("div");
        linha.className = "passo";
        linha.dataset.passoId = String(evento.id);
        const icone = document.createElement("span");
        icone.className = "passo-icone";
        const frase = document.createElement("span");
        frase.className = "passo-rotulo";
        const tempo = document.createElement("span");
        tempo.className = "passo-tempo";
        linha.append(icone, frase, tempo);
        container.appendChild(linha);
        passosTurno.set(evento.id, linha);
    }

    linha.dataset.status = status;
    linha.dataset.categoria = categoria;
    linha.querySelector(".passo-icone").textContent = PASSOS_ICONES[categoria] || PASSOS_ICONES.nativa;
    linha.querySelector(".passo-rotulo").textContent = frasePensamento(evento);

    const finalizado = status === "ok" || status === "erro" || status === "cancelado";
    linha.querySelector(".passo-tempo").textContent = finalizado ? formatarDuracaoPasso(evento.duracao_ms) : "";

    atualizarVisibilidadePassos(container);
    if (passosColapsados) atualizarResumoPassos(container);
    scrollToBottom();
}

function atualizarResumoPassos(container = document.getElementById("passos-turno")) {
    if (!container) return;
    const resumo = container.querySelector(".passos-resumo");
    if (!resumo) return;
    const quantidade = container.querySelectorAll(".passo").length;
    const fim = passosTurnoFim || Date.now();
    const segundos = Math.max(0, (fim - passosTurnoInicio) / 1000);
    resumo.textContent = `✓ ${quantidade} ${quantidade === 1 ? "ação" : "ações"} · ${segundos.toFixed(1)}s`;
    resumo.setAttribute("aria-expanded", String(container.classList.contains("aberto")));
}

// Os passos novos continuam sendo atualizados mesmo depois do resumo aparecer.
function colapsarPassos() {
    if (passosColapsados) return;
    const container = document.getElementById("passos-turno");
    if (!container || !container.querySelector(".passo")) return;
    passosColapsados = true;
    let resumo = container.querySelector(".passos-resumo");
    if (!resumo) {
        resumo = document.createElement("button");
        resumo.type = "button";
        resumo.className = "passos-resumo";
        resumo.setAttribute("aria-label", "Expandir o resumo das ações da AILA");
        resumo.setAttribute("aria-expanded", "false");
        resumo.addEventListener("click", () => {
            container.classList.toggle("aberto");
            resumo.setAttribute(
                "aria-label",
                container.classList.contains("aberto")
                    ? "Recolher as ações da AILA"
                    : "Expandir o resumo das ações da AILA",
            );
            atualizarResumoPassos(container);
        });
        container.insertBefore(resumo, container.firstChild);
    }
    container.classList.add("colapsado");
    atualizarResumoPassos(container);
    scrollToBottom();
}

function finalizarTurnoPassos() {
    const container = document.getElementById("passos-turno");
    if (!container) return;
    if (!container.querySelector(".passo")) {
        container.remove();
        return;
    }
    passosTurnoFim = Date.now();
    colapsarPassos();
    atualizarResumoPassos(container);
}

function interpretarEventoSSE(bloco) {
    if (!bloco) return null;
    const dados = bloco.split("\n")
        .filter(linha => linha.startsWith("data:"))
        .map(linha => linha.slice(5).replace(/^ /, ""))
        .join("\n")
        .trim();
    if (!dados) return null;
    try { return JSON.parse(dados); } catch (_) { return null; }
}

// Mesma regra de hoje para o pedido de autorizacao (🔒 + "Responda **sim**").
function aplicarRespostaNaBolha(assistantNode, resposta) {
    const contentNode = assistantNode.querySelector(".message-content");
    if (resposta.includes("🔒") && resposta.includes("Responda **sim**")) {
        isWaitingForAuth = true;
        setEstado("autorizacao", "pedido-de-autorizacao");
        assistantNode.classList.add("auth-prompt");
        authPromptMessage = assistantNode;
        if (!contentNode.innerHTML) contentNode.innerHTML = formatMessageHTML(resposta);
    } else {
        isWaitingForAuth = false;
        setEstado(estadoAposTurno(), "fim-do-turno");
        authPromptMessage = null;
        contentNode.innerHTML = formatMessageHTML(resposta);
    }
}

function conversationApi(path, options = {}) {
    const headers = { Authorization: `Bearer ${TOKEN}`, ...(options.headers || {}) };
    if (options.body) headers["Content-Type"] = "application/json";
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 20000);
    return fetch(`${API_BASE}${path}`, { ...options, headers, signal: options.signal || controller.signal }).then(async response => {
        let data = {};
        try { data = await response.json(); } catch (_) {}
        if (!response.ok) throw new Error(data.detail || `Erro HTTP ${response.status}`);
        return data;
    }).finally(() => clearTimeout(timeout));
}

function promiseComTempoLimite(promise, ms, mensagem) {
    let timer;
    return Promise.race([
        promise,
        new Promise((_, reject) => { timer = window.setTimeout(() => reject(new Error(mensagem)), ms); }),
    ]).finally(() => clearTimeout(timer));
}

function salvarConversaSelecionada(id) {
    selectedConversationId = id || null;
    try {
        if (selectedConversationId) localStorage.setItem(CONVERSATION_STORAGE_KEY, selectedConversationId);
        else localStorage.removeItem(CONVERSATION_STORAGE_KEY);
    } catch (_) {}
}

function setConversationBusy(value) {
    conversationBusy = value;
    if (conversationNewBtn) conversationNewBtn.disabled = value || voiceTurnBusy || conversationLoading || !conversationReady;
    renderConversationList();
    setSendEnabled();
}

function setVoiceTurnBusy(value) {
    voiceTurnBusy = Boolean(value);
    if (voiceResetBtn) voiceResetBtn.disabled = voiceTurnBusy;
    renderConversationList();
    setSendEnabled();
}

async function reiniciarConversaVoz() {
    if (voiceTurnBusy) return;
    if (!window.confirm("Iniciar uma nova conversa por voz? A conversa atual será arquivada.")) return;
    const estavaAtiva = Boolean(window.AILAWakeMode?.active || window.AILAWakeMode?.reconnecting);
    if (estavaAtiva && window.AILAWakeMode?.activeTurnId != null) return;
    if (voiceResetBtn) voiceResetBtn.disabled = true;
    try {
        const data = await conversationApi("/voice/conversation/reset", { method: "POST" });
        if (!data.conversation_id || data.conversation?.modality !== "voice") throw new Error("A API não retornou a nova conversa de voz.");
        voiceConversationId = data.conversation_id;
        manualVoiceConversationId = null;
        if (voiceLog) voiceLog.replaceChildren();
        if (estavaAtiva) {
            const switched = await window.AILAWakeMode?.switchConversation?.(voiceConversationId);
            if (!switched) showToast("A nova conversa foi criada; ligue novamente a escuta contínua.");
        }
        if (voiceStatus) voiceStatus.textContent = "Nova conversa por voz iniciada.";
    } catch (error) {
        showToast(`Não foi possível iniciar nova conversa de voz: ${error.message}`);
    } finally {
        if (voiceResetBtn) voiceResetBtn.disabled = voiceTurnBusy;
    }
}

voiceResetBtn?.addEventListener("click", reiniciarConversaVoz);

function upsertConversation(item) {
    if (!item?.id) return;
    conversationItems = [item, ...conversationItems.filter(row => row.id !== item.id)]
        .sort((a, b) => String(b.updated_at || "").localeCompare(String(a.updated_at || "")));
}

function renderConversationList() {
    if (!conversationListEl) return;
    conversationListEl.replaceChildren();
    conversationItems.forEach(item => {
        const row = document.createElement("div");
        row.className = `conversation-row${item.id === selectedConversationId ? " selected" : ""}`;
        row.setAttribute("role", "listitem");
        const open = document.createElement("button");
        open.type = "button";
        open.className = "conversation-open";
        open.textContent = item.title || "Conversa";
        open.title = item.title || "Conversa";
        open.setAttribute("aria-current", item.id === selectedConversationId ? "page" : "false");
        open.disabled = conversationBusy || !conversationReady || conversationLoading;
        open.addEventListener("click", () => abrirConversa(item.id).catch(() => {}));
        const actions = document.createElement("div");
        actions.className = "conversation-actions";
        const rename = document.createElement("button");
        rename.type = "button";
        rename.className = "conversation-action";
        rename.textContent = "✎";
        rename.title = "Renomear conversa";
        rename.setAttribute("aria-label", `Renomear ${item.title || "conversa"}`);
        rename.disabled = conversationBusy || conversationLoading || !conversationReady;
        rename.addEventListener("click", () => renomearConversa(item));
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "conversation-action delete";
        remove.textContent = "×";
        remove.title = "Excluir conversa";
        remove.setAttribute("aria-label", `Excluir ${item.title || "conversa"}`);
        remove.disabled = conversationBusy || conversationLoading || !conversationReady;
        remove.addEventListener("click", () => excluirConversa(item));
        actions.append(rename, remove);
        row.append(open, actions);
        conversationListEl.appendChild(row);
    });
    if (conversationEmptyEl) conversationEmptyEl.hidden = conversationItems.length > 0;
    if (conversationNewBtn) conversationNewBtn.disabled = conversationBusy || conversationLoading || !conversationReady;
}

async function atualizarListaConversas({ silencioso = false, reiniciar = true } = {}) {
    if (conversationLoading) return;
    conversationLoading = true;
    try {
        const offset = reiniciar ? 0 : conversationOffset;
        const data = await conversationApi(`/conversations?limit=100&offset=${offset}`);
        if (reiniciar) conversationItems = data.conversations || [];
        else {
            const existentes = new Set(conversationItems.map(item => item.id));
            conversationItems.push(...(data.conversations || []).filter(item => !existentes.has(item.id)));
        }
        conversationOffset = offset + (data.conversations || []).length;
        conversationHasMore = Boolean(data.has_more);
        renderConversationList();
    } catch (error) {
        if (!silencioso) showToast(`Não foi possível carregar conversas: ${error.message}`);
        throw error;
    } finally {
        conversationLoading = false;
        renderConversationList();
    }
}

async function obterHistoricoCompleto(id) {
    let offset = 0;
    let conversation = null;
    const messages = [];
    while (true) {
        const data = await conversationApi(`/conversations/${encodeURIComponent(id)}?limit=500&offset=${offset}`);
        conversation = data.conversation;
        messages.push(...(data.messages || []));
        offset += (data.messages || []).length;
        if (!data.has_more) break;
        if (!data.messages?.length) throw new Error("A paginação do histórico não avançou.");
    }
    return { conversation, messages };
}

function desenharHistorico(messages) {
    messagesContainer.replaceChildren();
    messageHistory = [];
    isWaitingForAuth = false;
    authPromptMessage = null;
    for (const message of messages) {
        const role = message.role;
        const payload = message.payload && typeof message.payload === "object" ? message.payload : message;
        const content = payload.content;
        if (!(["user", "assistant"].includes(role)) || typeof content !== "string" || !content.trim()) continue;
        messageHistory.push(payload);
        const bubble = addMessage(role, content, false);
        if (role === "assistant" && content.includes("🔒") && content.includes("Responda **sim**")) {
            isWaitingForAuth = true;
            bubble.classList.add("auth-prompt");
            authPromptMessage = bubble;
        }
    }
    ajustarLayoutInicialChat(messageHistory.length === 0);
    if (isWaitingForAuth) setEstado("autorizacao", "historico-conversa");
    scrollToBottom();
}

async function abrirConversa(id, { silencioso = false } = {}) {
    if (conversationBusy || !id) return false;
    const generation = ++conversationLoadGeneration;
    conversationLoading = true;
    renderConversationList();
    setSendEnabled();
    try {
        const result = await obterHistoricoCompleto(id);
        if (generation !== conversationLoadGeneration) return false;
        if (result.conversation?.status !== "active") throw new Error("Esta conversa está arquivada e não pode ser continuada.");
        salvarConversaSelecionada(id);
        upsertConversation(result.conversation);
        desenharHistorico(result.messages);
        showView("chat");
        renderConversationList();
        return true;
    } catch (error) {
        if (!silencioso) showToast(`Não foi possível abrir a conversa: ${error.message}`);
        throw error;
    } finally {
        if (generation === conversationLoadGeneration) {
            conversationLoading = false;
            renderConversationList();
            setSendEnabled();
        }
    }
}

async function criarConversa({ mostrar = true } = {}) {
    if (conversationLoading) throw new Error("Aguarde a operação atual de conversas terminar.");
    conversationLoading = true;
    renderConversationList();
    setSendEnabled();
    try {
        const data = await conversationApi("/conversations", { method: "POST", body: JSON.stringify({ title: "Nova conversa" }) });
        const item = data.conversation;
        upsertConversation(item);
        salvarConversaSelecionada(item.id);
        desenharHistorico([]);
        renderConversationList();
        if (mostrar) showView("chat");
        return item;
    } finally {
        conversationLoading = false;
        renderConversationList();
        setSendEnabled();
    }
}

async function garantirConversaSelecionada() {
    if (!conversationReady) throw new Error("O histórico ainda está carregando.");
    if (selectedConversationId) return selectedConversationId;
    const conversation = await criarConversa({ mostrar: false });
    return conversation.id;
}

async function garantirConversaVoz() {
    if (voiceConversationId) return voiceConversationId;
    const data = await conversationApi("/voice/conversation");
    if (!data.conversation_id || data.conversation?.modality !== "voice") throw new Error("A API não retornou uma conversa de voz válida.");
    voiceConversationId = data.conversation_id;
    return voiceConversationId;
}

async function atualizarHistoricoAposVoz(id) {
    if (!id || id !== selectedConversationId) return false;
    const estavaNoFim = messagesContainer.scrollHeight - messagesContainer.scrollTop - messagesContainer.clientHeight < 80;
    const scrollAnterior = messagesContainer.scrollTop;
    const result = await obterHistoricoCompleto(id);
    if (result.conversation?.status !== "active") {
        showToast("Esta conversa foi arquivada ou excluída. Selecione ou crie outra conversa para continuar por voz.");
        window.AILAWakeMode?.stop?.();
        return false;
    }
    if (id !== selectedConversationId) return false;
    await atualizarListaConversas({ silencioso: true }).catch(() => {});
    upsertConversation(result.conversation);
    desenharHistorico(result.messages);
    if (!estavaNoFim) messagesContainer.scrollTop = scrollAnterior;
    renderConversationList();
    return true;
}

async function renomearConversa(item) {
    if (conversationBusy) return;
    const title = window.prompt("Nome da conversa", item.title || "");
    if (title === null || !title.trim() || title.trim() === item.title) return;
    try {
        const data = await conversationApi(`/conversations/${encodeURIComponent(item.id)}`, {
            method: "PATCH", body: JSON.stringify({ title: title.trim() }),
        });
        upsertConversation(data.conversation);
        renderConversationList();
    } catch (error) { showToast(`Não foi possível renomear: ${error.message}`); }
}

async function excluirConversa(item) {
    if (conversationBusy || !window.confirm(`Excluir definitivamente “${item.title || "Conversa"}”?`)) return;
    try {
        if (selectedConversationId === item.id && (window.AILAWakeMode?.active || window.AILAWakeMode?.reconnecting)) {
            const replacement = conversationItems.find(row => row.id !== item.id);
            if (replacement) {
                const opened = await abrirConversa(replacement.id);
                if (!opened) throw new Error("Não foi possível transferir a escuta para outra conversa.");
            } else {
                window.AILAWakeMode.stop();
            }
        }
        await conversationApi(`/conversations/${encodeURIComponent(item.id)}`, { method: "DELETE" });
        conversationItems = conversationItems.filter(row => row.id !== item.id);
        if (selectedConversationId === item.id) {
            salvarConversaSelecionada(null);
            desenharHistorico([]);
            if (conversationItems.length) await abrirConversa(conversationItems[0].id);
            else showView("chat");
        }
        renderConversationList();
    } catch (error) { showToast(`Não foi possível excluir: ${error.message}`); }
}

async function inicializarConversas() {
    try {
        await atualizarListaConversas({ silencioso: true });
        let storedId = null;
        try { storedId = localStorage.getItem(CONVERSATION_STORAGE_KEY); } catch (_) {}
        if (storedId) {
            try { await abrirConversa(storedId, { silencioso: true }); }
            catch (_) { salvarConversaSelecionada(null); }
        }
        if (!selectedConversationId && conversationItems.length) await abrirConversa(conversationItems[0].id, { silencioso: true });
    } catch (error) {
        showToast(`Histórico indisponível: ${error.message}`);
    } finally {
        conversationReady = true;
        renderConversationList();
        setSendEnabled();
    }
}

if (conversationNewBtn) conversationNewBtn.addEventListener("click", async () => {
    if (conversationBusy || conversationLoading) return;
    try { await criarConversa(); }
    catch (error) { showToast(`Não foi possível criar conversa: ${error.message}`); }
});
if (conversationListEl) conversationListEl.addEventListener("scroll", () => {
    if (!conversationLoading && conversationHasMore && conversationListEl.scrollTop + conversationListEl.clientHeight >= conversationListEl.scrollHeight - 40) {
        atualizarListaConversas({ silencioso: true, reiniciar: false }).catch(() => {});
    }
});

async function enviarMensagemComPassos(textoUsuario) {
    const requestConversationId = selectedConversationId;
    const requestGeneration = activeChatGeneration;
    const response = await fetch(`${API_BASE}/chat/stream`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${TOKEN}`
        },
        body: JSON.stringify({ conversation_id: requestConversationId, messages: [{ role: "user", content: textoUsuario }] })
    });
    if (!response.ok || !response.body) throw new Error(`/chat/stream respondeu ${response.status}`);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let recebeuByte = false;
    let assistantNode = null;
    let textoAcumulado = "";
    let respostaFinal = null;
    let erroLeitura = null;
    let erroFluxo = null;
    let conversaInvalida = false;

    iniciarTurnoPassos();

    const processar = (evento) => {
        if (!evento) return;
        const tipo = evento.type || evento.tipo;
        if (requestGeneration !== activeChatGeneration || requestConversationId !== selectedConversationId) return;
        if (conversaInvalida) return;
        if (tipo === "conversation") {
            if (evento.conversation_id !== requestConversationId) {
                erroFluxo = "O servidor retornou outra conversa.";
                conversaInvalida = true;
            }
            return;
        }
        if (tipo === "passo") {
            setEstado(classificarAtividadePasso(evento), "atividade-sse");
            renderizarPasso(evento);
            return;
        }
        if (tipo === "delta") {
            if (!assistantNode) {
                showTyping(false);
                assistantNode = addMessage("assistant", "", false);
            }
            setEstado("pensando", "resposta-em-texto");
            textoAcumulado += evento.text || "";
            assistantNode.querySelector(".message-content").innerHTML = formatMessageHTML(textoAcumulado);
            scrollToBottom();
            return;
        }
        if (tipo === "done") {
            if (evento.conversation_id && evento.conversation_id !== requestConversationId) {
                erroFluxo = "A resposta pertence a outra conversa.";
                conversaInvalida = true;
                return;
            }
            respostaFinal = typeof evento.text === "string" ? evento.text : null;
            colapsarPassos();
            const aguardaAutorizacao = respostaFinal?.includes("🔒") && respostaFinal.includes("Responda **sim**");
            setEstado(aguardaAutorizacao ? "autorizacao" : estadoAposTurno(), "fim-do-turno-sse");
            return;
        }
        if (tipo === "error") {
            erroFluxo = evento.message || "Falha no fluxo da resposta.";
            setEstado("erro", "erro-sse");
            return;
        }
        if (tipo === "ping" && TEMPOS_ESTADO[estadoAtual] && !["erro", "autorizacao"].includes(estadoAtual)) {
            setEstado(estadoAtual, "heartbeat-sse");
        }
        // "acao" e "ping" nao exigem nada do front.
    };

    try {
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            recebeuByte = true;
            buffer += decoder.decode(value, { stream: true });
            const blocos = buffer.split("\n\n");
            buffer = blocos.pop() || "";
            blocos.forEach(bloco => processar(interpretarEventoSSE(bloco)));
        }
        if (buffer.trim()) processar(interpretarEventoSSE(buffer));
    } catch (erro) {
        if (!recebeuByte) {
            finalizarTurnoPassos();
            throw erro; // nada foi exibido: o chamador refaz pelo POST /chat
        }
        erroLeitura = erro;
    }

    showTyping(false);
    finalizarTurnoPassos();

    const resposta = (respostaFinal !== null ? respostaFinal : textoAcumulado) || "";
    if (conversaInvalida) {
        assistantNode?.remove();
        showTyping(false);
        setEstado("erro", "conversa-sse-invalida");
        addMessage("assistant", `❌ Erro: ${erroFluxo}`, false);
        return;
    }
    if (!assistantNode) assistantNode = addMessage("assistant", "", false);
    if (!resposta.trim()) {
        const motivo = erroFluxo || (erroLeitura ? erroLeitura.message : "a AILA não devolveu resposta nenhuma");
        setEstado("erro", "resposta-vazia");
        addMessage("assistant", `❌ Erro: ${motivo}`, false);
        return;
    }

    aplicarRespostaNaBolha(assistantNode, resposta);
    if (!isWaitingForAuth || (isWaitingForAuth && /^(sim|não|nao|s|n)$/.test(textoUsuario.toLowerCase()))) {
        messageHistory.push({ role: "assistant", content: resposta });
    }
    if (erroLeitura || erroFluxo) {
        const motivo = erroFluxo || erroLeitura.message;
        setEstado("erro", "falha-no-stream");
        addMessage("assistant", `❌ Erro: ${motivo}`, false);
    }
}

async function sendMessage() {
    const text = inputArea.value.trim();
    if (!text || !conversationReady || conversationBusy || conversationLoading) return;

    setConversationBusy(true);
    const requestGeneration = ++activeChatGeneration;
    try {
        if (!selectedConversationId) await criarConversa();
    } catch (error) {
        setConversationBusy(false);
        showToast(`Não foi possível iniciar conversa: ${error.message}`);
        return;
    }
    if (requestGeneration !== activeChatGeneration) return;

    ajustarLayoutInicialChat(false);
    ajustarPosicaoGrafico("chat", false);

    addMessage("user", text, false);
    messageHistory.push({ role: "user", content: text });
    inputArea.value = "";
    inputArea.style.height = "auto";
    setSendEnabled();
    setEstado("pensando", "envio-de-mensagem");
    showTyping(true);

    try {
        await enviarMensagemComPassos(text);
    } catch (erro) {
        if (erro.name === "AbortError") {
            document.getElementById("passos-turno")?.remove();
            showTyping(false);
            setEstado("ociosa", "turno-cancelado");
            addMessage("assistant", "Conversa cancelada.", false);
            inputArea.focus();
            setConversationBusy(false);
            atualizarListaConversas({ silencioso: true }).catch(() => {});
            return;
        }
        console.warn("[AILA] /chat/stream indisponível, voltando para /chat:", erro);
        document.getElementById("passos-turno")?.remove();
        showTyping(true);
        await sendMessageClassico(text, selectedConversationId, requestGeneration);
    }

    if (estadoAtual === "pensando" || estadoAtual === "executando") {
        setEstado("ociosa", "fim-do-envio");
    }
    inputArea.focus();
    setConversationBusy(false);
    atualizarListaConversas({ silencioso: true }).catch(() => {});
}

// Fallback: corpo original do chat (POST /api/chat bloqueante).
// A mensagem do usuário já foi adicionada/historiada por sendMessage().
async function sendMessageClassico(text, requestConversationId = selectedConversationId, requestGeneration = activeChatGeneration) {
    if (!text) return;

    try {
        const response = await fetch(`${API_BASE}/chat`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${TOKEN}`
            },
            body: JSON.stringify({ conversation_id: requestConversationId, messages: [{ role: "user", content: text }] })
        });
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.detail || "Erro na comunicação com a AILA");
        if (requestGeneration !== activeChatGeneration || requestConversationId !== selectedConversationId) return;
        if (data.conversation_id && data.conversation_id !== requestConversationId) throw new Error("A resposta pertence a outra conversa.");

        const resposta = data.resposta || "";
        showTyping(false);
        const assistantNode = addMessage("assistant", "", false);
        const contentNode = assistantNode.querySelector(".message-content");

        if (resposta.includes("🔒") && resposta.includes("Responda **sim**")) {
            isWaitingForAuth = true;
            setEstado("autorizacao", "pedido-de-autorizacao");
            assistantNode.classList.add("auth-prompt");
            authPromptMessage = assistantNode;
        } else {
            isWaitingForAuth = false;
            setEstado(estadoAposTurno(), "fim-do-turno");
            authPromptMessage = null;
            contentNode.innerHTML = formatMessageHTML(resposta);
        }

        if (!isWaitingForAuth || (isWaitingForAuth && text.toLowerCase().match(/^(sim|não|nao|s|n)$/))) {
            messageHistory.push({ role: "assistant", content: resposta });
        }

    } catch (error) {
        showTyping(false);
        setEstado("erro", "falha-no-chat");
        addMessage("assistant", `❌ Erro: ${error.message}`, false);
        console.error("Erro no chat:", error);
    }

    inputArea.focus();
}

function addMessage(role, content, isAuthPrompt = false) {
    const msgDiv = document.createElement("div");
    msgDiv.className = `message ${role}${isAuthPrompt ? " auth-prompt" : ""}`;

    const formatted = formatMessageHTML(content);

    msgDiv.innerHTML = `
        <div class="message-content">${formatted}</div>
    `;

    messagesContainer.appendChild(msgDiv);
    scrollToBottom();
    return msgDiv;
}

function formatMessageHTML(content) {
    return String(content || "")
        .replace(/\[([^\[\]]{1,40})\]/g, (tag, nome) => {
            const normalizado = nome.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
            return VOICE_TAGS.has(normalizado) ? "" : tag;
        })
        .replace(/[ \t]{2,}/g, " ")
        .replace(/\s+([,.!?…;:])/g, "$1")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
        .replace(/\n/g, "<br>");
}

function showTyping(show) {
    if (typingIndicator) {
        if (show) {
            // Move o indicador para o final (abaixo da última mensagem enviada)
            messagesContainer.appendChild(typingIndicator);
            scrollToBottom();
        }
        typingIndicator.style.display = show ? "flex" : "none";
    }
}

function scrollToBottom() {
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}
