"use strict";

(() => {
    const TOKEN = "tR7pXq2LmZ9vKd4NbW8sHj3Fc6Gy1Qe5Ua0Oi7Tr4Mp2Sv9Dk6Lz8Bx";
    const button = document.getElementById("wake-toggle");
    const label = document.getElementById("wake-toggle-label");
    const status = document.getElementById("voice-status");
    const log = document.getElementById("voice-log");

    let active = false;
    let stream = null;
    let context = null;
    let source = null;
    let worklet = null;
    let socket = null;
    let analyser = null;
    let analyserSink = null;
    let micFrame = 0;
    let generation = 0;
    let transmitAudio = false;
    let currentMode = "wake";
    let streamedAudio = null;
    let activeTurnId = null;
    let sessionConversationId = null;
    let expectedConversationId = null;
    let conversationHandshake = null;
    let reconnectTimer = null;
    let reconnectStableTimer = null;
    let reconnectAttempts = 0;
    let manualStopRequested = false;
    let starting = false;
    let turnWatchdog = null;
    let estadoRetornoTimer = null;
    let lastVadMetricsAt = 0;
    let micProcessingSettings = {};
    const VAD_METRICS_INTERVAL_MS = 500;
    const TURN_IDLE_TIMEOUT_MS = 45000;
    const SOURCE_OPEN_TIMEOUT_MS = 3000;
    const PLAY_START_TIMEOUT_MS = 6000;

    function setButton(running, disabled = false) {
        if (!button) return;
        button.disabled = disabled;
        button.classList.toggle("escuta-ativa", running);
        button.setAttribute("aria-pressed", String(running));
        if (label) label.textContent = running ? "Escuta ligada" : "Escuta desligada";
        const dica = running ? "Desligar escuta contínua" : "Ligar escuta contínua";
        button.setAttribute("aria-label", dica);
        button.title = dica;
    }

    function setStatus(text) {
        if (status) status.textContent = text;
    }

    function setAilaState(estado, origem) {
        window.AILAInterface?.setEstado?.(estado, origem);
    }

    function voltarAEstadoDeEscuta() {
        clearTimeout(estadoRetornoTimer);
        estadoRetornoTimer = window.setTimeout(() => {
            if (active && ["wake", "command", "continue"].includes(currentMode)) {
                setAilaState("ouvindo", "escuta-continua-retomada");
            }
        }, 1000);
    }

    function control(type, extra = {}) {
        if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type, ...extra }));
    }

    function pauseAudio() {
        // During an assistant turn the mic must stay live for barge-in and server VAD.
        control("pause");
    }

    function startMicAnalysis() {
        if (!analyser || micFrame || !transmitAudio) return;
        const samples = new Uint8Array(analyser.fftSize);
        const update = () => {
            micFrame = 0;
            if (!active || !transmitAudio || !analyser) return;
            analyser.getByteTimeDomainData(samples);
            let sum = 0;
            for (let i = 0; i < samples.length; i += 1) {
                const sample = (samples[i] - 128) / 128;
                sum += sample * sample;
            }
            const rms = Math.sqrt(sum / samples.length);
            const level = Math.max(0, Math.min(0.65, (rms - 0.006) * 9.5));
            window.CerebroVivo?.setAudioLevel?.(level);
            const now = performance.now();
            if (["processing", "responding"].includes(currentMode) && activeTurnId !== null &&
                now - lastVadMetricsAt >= VAD_METRICS_INTERVAL_MS) {
                lastVadMetricsAt = now;
                const player = streamedAudio?.player;
                control("vad_metrics", {
                    turn_id: activeTurnId,
                    mic_rms: Number(rms.toFixed(5)),
                    mic_dbfs: Number((20 * Math.log10(Math.max(rms, 1e-8))).toFixed(1)),
                    threshold_dbfs: -42,
                    player_paused: player ? player.paused : null,
                    player_time: player && Number.isFinite(player.currentTime) ? Number(player.currentTime.toFixed(2)) : null,
                    player_ready_state: player?.readyState ?? null,
                    player_has_played: streamedAudio?.hasPlayed ?? false,
                    echo_cancellation: micProcessingSettings.echoCancellation ?? null,
                });
            }
            micFrame = requestAnimationFrame(update);
        };
        micFrame = requestAnimationFrame(update);
    }

    function stopMicAnalysis() {
        if (micFrame) cancelAnimationFrame(micFrame);
        micFrame = 0;
        window.CerebroVivo?.setAudioLevel?.(0);
    }

    function acompanharAudioDaAila(player) {
        if (!context || context.state !== "running") return function () {};
        try {
            const sourceNode = context.createMediaElementSource(player);
            const audioAnalyser = context.createAnalyser();
            audioAnalyser.fftSize = 256;
            audioAnalyser.smoothingTimeConstant = 0.72;
            const samples = new Uint8Array(audioAnalyser.fftSize);
            sourceNode.connect(audioAnalyser);
            audioAnalyser.connect(context.destination);
            let frame = 0;
            const stop = () => {
                if (frame) cancelAnimationFrame(frame);
                frame = 0;
                window.CerebroVivo?.setAudioLevel?.(0);
                try { sourceNode.disconnect(); } catch (_) {}
                try { audioAnalyser.disconnect(); } catch (_) {}
            };
            const update = () => {
                if (player.paused || player.ended) { stop(); return; }
                audioAnalyser.getByteTimeDomainData(samples);
                let sum = 0;
                for (let i = 0; i < samples.length; i += 1) {
                    const sample = (samples[i] - 128) / 128;
                    sum += sample * sample;
                }
                const rms = Math.sqrt(sum / samples.length);
                window.CerebroVivo?.setAudioLevel?.(Math.max(0, Math.min(1, (rms - 0.006) * 12)));
                frame = requestAnimationFrame(update);
            };
            player.addEventListener("playing", update, { once: true });
            player.addEventListener("pause", stop, { once: true });
            player.addEventListener("ended", stop, { once: true });
            player.addEventListener("error", stop, { once: true });
            return stop;
        } catch (error) {
            console.warn("NÃ£o consegui analisar a fala da AILA para o grafo:", error);
            return function () {};
        }
    }

    async function resumeWakeListening(expectedGeneration, turnId = activeTurnId) {
        if (!active || expectedGeneration !== generation) return;
        clearTimeout(turnWatchdog);
        turnWatchdog = null;
        control("resume", turnId === null ? {} : { turn_id: turnId });
        await Promise.resolve(window.AILAInterface?.refreshVoiceConversation?.(sessionConversationId)).catch(error => {
            console.warn("[AILA] não consegui atualizar o histórico após voz:", error);
        });
        await new Promise(resolve => setTimeout(resolve, 120));
        if (active && expectedGeneration === generation) {
            if (activeTurnId === null) window.AILAInterface?.setVoiceTurnBusy?.(false);
            transmitAudio = true;
            worklet?.port.postMessage({ type: "start" });
            startMicAnalysis();
            setAilaState("ouvindo", "escuta-continua-retomada");
        }
    }

    function interromperTurno(reason, notifyServer = true, detectionLatencyMs = null) {
        const turnId = activeTurnId;
        if (turnId === null) return;
        const receivedAt = performance.now();
        activeTurnId = null;
        clearTimeout(turnWatchdog);
        turnWatchdog = null;
        currentMode = "continue";
        limparAudioProgressivo(`interrupção ${reason}`);
        setAilaState("ouvindo", "interrupcao-de-voz");
        const stopLatencyMs = performance.now() - receivedAt;
        console.info(
            `[AILA] barge-in turn=${turnId} reason=${reason} ` +
            `candidate_to_confirm_ms=${detectionLatencyMs ?? "n/a"} ` +
            `event_to_player_stop_ms=${stopLatencyMs.toFixed(1)} ` +
            `estimated_candidate_to_stop_ms=${detectionLatencyMs == null ? "n/a" : (detectionLatencyMs + stopLatencyMs).toFixed(1)}`
        );
        if (notifyServer) control("barge_in", { turn_id: turnId });
        Promise.resolve(window.AILAInterface?.refreshVoiceConversation?.(sessionConversationId)).catch(() => {});
        window.AILAInterface?.setVoiceTurnBusy?.(false);
        setStatus("Interrompida — estou ouvindo você...");
    }

    function atualizarWatchdogTurno(turnId) {
        clearTimeout(turnWatchdog);
        if (activeTurnId !== turnId) return;
        turnWatchdog = window.setTimeout(() => {
            if (activeTurnId !== turnId) return;
            falhaDeReproducao(streamedAudio, "Sem novos eventos de voz do servidor por 45 segundos.");
        }, TURN_IDLE_TIMEOUT_MS);
    }

    function falhaDeReproducao(playback, reason) {
        const turnId = playback?.turnId ?? activeTurnId;
        if (turnId === null || turnId !== activeTurnId) return;
        console.error(`[AILA] turno ${turnId} cancelado por falha de áudio: ${reason}`);
        clearTimeout(turnWatchdog);
        turnWatchdog = null;
        activeTurnId = null;
        currentMode = "continue";
        limparAudioProgressivo(`falha: ${reason}`);
        control("barge_in", { turn_id: turnId });
        Promise.resolve(window.AILAInterface?.refreshVoiceConversation?.(sessionConversationId)).catch(() => {});
        window.AILAInterface?.setVoiceTurnBusy?.(false);
        setAilaState("erro", "falha-na-resposta-de-voz");
        voltarAEstadoDeEscuta();
        setStatus(`A resposta em áudio falhou: ${reason} A escuta foi retomada.`);
    }

    function programarReconexao(conversationId) {
        if (manualStopRequested || !conversationId || reconnectAttempts >= 3 || reconnectTimer) return;
        const expectedGeneration = generation;
        reconnectAttempts += 1;
        const delay = Math.min(1000 * reconnectAttempts, 4000);
        setStatus(`Reconectando à conversa atual em ${Math.ceil(delay / 1000)} s...`);
        reconnectTimer = window.setTimeout(async () => {
            reconnectTimer = null;
            if (manualStopRequested || active || generation !== expectedGeneration) return;
            await start(conversationId, { reconnect: true });
        }, delay);
    }

    function waitForSocketOpen(ws, expectedGeneration) {
        return new Promise((resolve, reject) => {
            const timeout = setTimeout(() => reject(new Error("Tempo esgotado ao conectar ao servidor local.")), 15000);
            ws.addEventListener("open", () => {
                clearTimeout(timeout);
                resolve();
            }, { once: true });
            ws.addEventListener("error", () => {
                clearTimeout(timeout);
                reject(new Error("Não consegui conectar o modo de voz ao servidor da AILA."));
            }, { once: true });
            ws.addEventListener("close", event => {
                clearTimeout(timeout);
                const detail = event.reason || `código ${event.code}`;
                if (conversationHandshake?.socket === ws) conversationHandshake.reject(new Error(detail));
                if (active && expectedGeneration === generation) {
                    console.error("[AILA] WebSocket de voz fechado:", { code: event.code, reason: event.reason });
                    setStatus(`Conexao de escuta encerrada: ${detail}.`);
                    setAilaState("erro", "conexao-de-voz-encerrada");
                    const conversationId = sessionConversationId;
                    stop(false);
                    if (event.code === 1008) {
                        manualStopRequested = true;
                        setStatus(/autoriz/i.test(detail)
                            ? "A autenticação da escuta contínua foi rejeitada. Recarregue a interface e tente novamente."
                            : `A conversa não está disponível para voz: ${detail}. Selecione ou crie outra conversa.`);
                    } else {
                        programarReconexao(conversationId);
                    }
                }
            }, { once: true });
        });
    }

    async function start(requestedConversationId = null, { reconnect = false } = {}) {
        if (starting) return false;
        if (active) return sessionConversationId === requestedConversationId;
        if (window.AILAInterface?.isPushToTalkActive()) {
            setStatus("Conclua ou cancele a gravação manual antes de ligar a escuta contínua.");
            return;
        }
        if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode || !window.WebSocket) {
            setStatus("Este navegador não oferece captura de áudio contínua compatível.");
            return;
        }
        if (!window.isSecureContext) {
            setStatus("O microfone contínuo exige localhost ou HTTPS nesta página.");
            return;
        }

        let conversationId = requestedConversationId;
        try {
            conversationId = conversationId || await window.AILAInterface?.ensureVoiceConversation?.();
        } catch (error) {
            setStatus(`Não consegui preparar a conversa de voz: ${error.message}`);
            return false;
        }
        if (!conversationId) {
            setStatus("Selecione ou crie uma conversa antes de ligar a escuta contínua.");
            return false;
        }
        if (!reconnect) {
            manualStopRequested = false;
            reconnectAttempts = 0;
            clearTimeout(reconnectStableTimer);
            reconnectStableTimer = null;
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
        }
        sessionConversationId = conversationId;
        expectedConversationId = conversationId;

        active = true;
        starting = true;
        const currentGeneration = ++generation;
        setAilaState("ouvindo", "inicio-da-escuta-continua");
        setButton(true, true);
        setStatus("Solicitando acesso ao microfone...");

        try {
            const AudioContextClass = window.AudioContext || window.webkitAudioContext;
            context = new AudioContextClass({ sampleRate: 16000 });
            await context.resume();
            stream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    channelCount: 1,
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true,
                },
            });
            if (!active || currentGeneration !== generation) return;
            const microphoneTrack = stream.getAudioTracks()[0];
            micProcessingSettings = microphoneTrack?.getSettings?.() || {};
            console.info("[AILA] processamento do microfone:", {
                echoCancellationRequested: true,
                echoCancellationApplied: micProcessingSettings.echoCancellation ?? "não informado pelo navegador",
                noiseSuppressionApplied: micProcessingSettings.noiseSuppression ?? "não informado pelo navegador",
                autoGainControlApplied: micProcessingSettings.autoGainControl ?? "não informado pelo navegador",
            });

            await context.audioWorklet.addModule("/chat/pcm-worklet.js?v=1");

            const protocol = location.protocol === "https:" ? "wss:" : "ws:";
            const url = `${protocol}//${location.host}/api/voice/wake?conversation_id=${encodeURIComponent(conversationId)}`;
            socket = new WebSocket(url, ["aila-wake-v1", `aila-token.${TOKEN}`]);
            const currentSocket = socket;
            socket.binaryType = "arraybuffer";
            socket.addEventListener("message", event => {
                if (currentGeneration !== generation || currentSocket !== socket) return;
                handleServerMessage(event, currentGeneration, currentSocket);
            });
            socket.addEventListener("error", event => console.error("[AILA] erro no WebSocket de voz:", event));
            const handshake = aguardarConfirmacaoConversa(currentSocket, currentGeneration, conversationId);
            await waitForSocketOpen(socket, currentGeneration);
            if (!active || currentGeneration !== generation) return;
            await handshake;
            if (!active || currentGeneration !== generation) return;
            clearTimeout(reconnectStableTimer);
            reconnectStableTimer = null;
            if (reconnect) {
                reconnectStableTimer = window.setTimeout(() => {
                    if (active && currentGeneration === generation) reconnectAttempts = 0;
                }, 30000);
            } else {
                reconnectAttempts = 0;
            }
            await Promise.resolve(window.AILAInterface?.refreshVoiceConversation?.(conversationId)).catch(error => {
                console.warn("[AILA] não consegui restaurar o histórico ao iniciar a voz:", error);
            });
            if (!active || currentGeneration !== generation) return;
            const mimeType = "audio/mpeg";
            const mseSupported = Boolean(window.MediaSource?.isTypeSupported?.(mimeType));
            const audioSupported = Boolean(new Audio().canPlayType(mimeType));
            control("client_ready", {
                version: "wake-stream-14",
                mime_type: mimeType,
                mse_supported: mseSupported,
                audio_supported: audioSupported,
                echo_cancellation: micProcessingSettings.echoCancellation ?? null,
                noise_suppression: micProcessingSettings.noiseSuppression ?? null,
                auto_gain_control: micProcessingSettings.autoGainControl ?? null,
            });
            console.info("[AILA] cliente de voz pronto:", {
                version: "wake-stream-14", mimeType, mseSupported, audioSupported,
            });

            worklet = new AudioWorkletNode(context, "aila-pcm16", {
                numberOfInputs: 1,
                numberOfOutputs: 1,
                outputChannelCount: [1],
                processorOptions: { targetRate: 16000 },
            });
            worklet.port.onmessage = event => {
                if (event.data?.type !== "pcm" || socket?.readyState !== WebSocket.OPEN) return;
                if (socket.bufferedAmount < 256 * 1024) socket.send(event.data.buffer);
            };
            worklet.addEventListener("processorerror", () => {
                setStatus("O processamento de áudio do navegador falhou. Desligue e tente novamente.");
                stop();
                setAilaState("erro", "falha-no-processamento-de-audio");
            });
            source = context.createMediaStreamSource(stream);
            const silentOutput = context.createGain();
            silentOutput.gain.value = 0;
            analyser = context.createAnalyser();
            analyser.fftSize = 256;
            analyser.smoothingTimeConstant = 0.68;
            analyserSink = context.createGain();
            analyserSink.gain.value = 0;
            source.connect(worklet);
            worklet.connect(silentOutput);
            silentOutput.connect(context.destination);
            source.connect(analyser);
            analyser.connect(analyserSink);
            analyserSink.connect(context.destination);
            worklet.port.postMessage({ type: transmitAudio ? "start" : "pause" });

            const settings = micProcessingSettings;
            const trackName = microphoneTrack?.label || "microfone padrão";
            setStatus(`Microfone: ${trackName}${settings.sampleRate ? ` (${settings.sampleRate} Hz)` : ""}. Carregando modelos locais...`);
            setButton(true, false);
            starting = false;
        } catch (error) {
            if (currentGeneration !== generation) return false;
            starting = false;
            const autenticacaoInvalida = /autoriz|autentica/i.test(error.message || "");
            const indisponivel = /conversa.*(arquivada|não encontrada|inexistente)|não encontrada/i.test(error.message || "");
            const message = error.name === "NotAllowedError"
                ? "Permita o acesso ao microfone para usar a escuta contínua."
                : autenticacaoInvalida
                    ? "A autenticação da escuta contínua foi rejeitada. Recarregue a interface e tente novamente."
                : indisponivel
                    ? `Esta conversa não está disponível: ${error.message}. Selecione ou crie outra conversa.`
                    : `Não consegui iniciar a escuta contínua: ${error.message}`;
            stop(false);
            setAilaState("erro", "falha-ao-iniciar-escuta-continua");
            setStatus(message);
            if (/conectar|WebSocket|esgotado/i.test(error.message || "")) programarReconexao(conversationId);
            return false;
        }
        return active && sessionConversationId === conversationId;
    }

    function aguardarConfirmacaoConversa(ws, expectedGeneration, expectedConversationId) {
        return new Promise((resolve, reject) => {
            const timer = window.setTimeout(() => {
                if (conversationHandshake?.socket === ws) conversationHandshake = null;
                reject(new Error("O servidor não confirmou a conversa da sessão de voz."));
            }, 10000);
            conversationHandshake = {
                socket: ws,
                generation: expectedGeneration,
                conversationId: expectedConversationId,
                resolve: () => { clearTimeout(timer); conversationHandshake = null; resolve(true); },
                reject: error => { clearTimeout(timer); conversationHandshake = null; reject(error); },
            };
        });
    }

    function handleServerMessage(event, expectedGeneration, currentSocket) {
        if (expectedGeneration !== generation || currentSocket !== socket) return;
        let data;
        try {
            data = JSON.parse(event.data);
        } catch (_) {
            setStatus("O servidor enviou uma resposta inválida.");
            return;
        }

        if (data.type === "conversation") {
            const handshake = conversationHandshake;
            if (!handshake || handshake.socket !== currentSocket || handshake.generation !== expectedGeneration) return;
            if (data.conversation_id !== handshake.conversationId) {
                const error = new Error("O servidor vinculou a escuta contínua a outra conversa.");
                handshake.reject(error);
                setStatus(error.message);
                stop(false);
                return;
            }
            sessionConversationId = data.conversation_id;
            expectedConversationId = data.conversation_id;
            handshake.resolve();
            return;
        }
        if (data.conversation_id && data.conversation_id !== sessionConversationId) {
            setStatus("Evento de voz descartado: pertence a outra conversa.");
            setAilaState("erro", "id-de-conversa-incompativel");
            stop(false);
            return;
        }

        if (data.type === "state") {
            if (data.state === "wake") {
                currentMode = "wake";
                setAilaState("ouvindo", "aguardando-palavra-de-ativacao");
                transmitAudio = true;
                worklet?.port.postMessage({ type: "start" });
                startMicAnalysis();
                setStatus(`Ativada — ${data.message || "aguardando a palavra AILA."}`);
            } else if (data.state === "command") {
                currentMode = "command";
                setAilaState("ouvindo", "ouvindo-comando");
                transmitAudio = true;
                worklet?.port.postMessage({ type: "start" });
                startMicAnalysis();
                setStatus(`Escuta — ${data.message || "AILA ouviu você. Pode falar."}`);
            } else if (data.state === "continue") {
                currentMode = "continue";
                setAilaState("ouvindo", "ouvindo-continuacao");
                transmitAudio = true;
                worklet?.port.postMessage({ type: "start" });
                startMicAnalysis();
                setStatus(`Continuo — ${data.message || "pode continuar falando."}`);
            } else if (data.state === "processing") {
                currentMode = "processing";
                setAilaState("pensando", "processando-voz");
                transmitAudio = true;
                worklet?.port.postMessage({ type: "start" });
                startMicAnalysis();
                setStatus(`Respondendo — ${data.message || "a AILA está preparando a resposta..."}`);
            } else if (data.state === "responding") {
                currentMode = "responding";
                setAilaState("falando", "respondendo-por-voz");
                transmitAudio = true;
                worklet?.port.postMessage({ type: "start" });
                startMicAnalysis();
                setStatus(`Respondendo — ${data.message || "a AILA está falando..."}`);
            } else {
                currentMode = data.state || "loading";
                setAilaState(data.state === "error" ? "erro" : "pensando", "preparando-escuta");
                transmitAudio = false;
                worklet?.port.postMessage({ type: "pause" });
                stopMicAnalysis();
                setStatus(data.message || "Preparando o modo de voz...");
            }
            return;
        }

        if (data.type === "wake") {
            transmitAudio = true;
            worklet?.port.postMessage({ type: "start" });
            startMicAnalysis();
            setStatus(`AILA reconheceu você (score ${Number(data.score).toFixed(2)}). Pode falar.`);
            return;
        }
        if (data.type === "partial") {
            if (data.text) {
                const mode = currentMode === "continue" ? "Continuo" : "Escuta";
                setStatus(`${mode} — ${data.text}`);
            }
            return;
        }
        if (data.type === "segment") {
            if (data.text) setStatus(`Continuo — trecho reconhecido: ${data.text}. Pode continuar ou fazer uma pausa.`);
            return;
        }
        if (data.type === "turn_start") {
            iniciarTurno(data);
            return;
        }
        if (data.type === "text_delta") {
            if (data.turn_id === activeTurnId) {
                atualizarWatchdogTurno(data.turn_id);
            }
            return;
        }
        if (data.type === "llm_done") {
            if (data.turn_id === activeTurnId) {
                atualizarWatchdogTurno(data.turn_id);
                console.info(`[AILA] LLM concluída turn=${data.turn_id}`);
            }
            return;
        }
        if (data.type === "response_done") {
            if (data.turn_id === activeTurnId) {
                atualizarWatchdogTurno(data.turn_id);
                console.info(`[AILA] resposta textual pronta turn=${data.turn_id}`);
                if (data.action === "encerrar") setStatus("A AILA concluiu; finalizando o áudio...");
            }
            return;
        }
        if (data.type === "audio_chunk") {
            if (data.turn_id === activeTurnId) {
                atualizarWatchdogTurno(data.turn_id);
                adicionarChunkAudio(data.data, data.seq);
            }
            return;
        }
        if (data.type === "audio_done") {
            if (data.turn_id === activeTurnId) {
                clearTimeout(turnWatchdog);
                turnWatchdog = null;
                console.info(`[AILA] TTS terminou turn=${data.turn_id}; aguardando reprodução`);
                finalizarAudioProgressivo(generation, data.turn_id);
            }
            return;
        }
        if (data.type === "turn_interrupted") {
            if (data.turn_id === activeTurnId) {
                interromperTurno(data.reason || "server", false, data.detection_latency_ms ?? null);
            }
            return;
        }
        if (data.type === "stream_error") {
            if (data.turn_id === activeTurnId) {
                const reason = data.message || "erro de streaming";
                console.error(`[AILA] falha no fluxo de resposta turn=${data.turn_id}: ${reason}`);
                if (/arquiv|conversa.*(não encontrada|inexistente)|404|409/i.test(reason)) {
                    setStatus("Esta conversa foi arquivada ou excluída. Desliguei a escuta contínua; selecione ou crie outra conversa.");
                    stop();
                    return;
                }
                falhaDeReproducao(streamedAudio, `O fluxo da resposta foi interrompido: ${reason}`);
            }
            return;
        }
        if (data.type === "turn") {
            handleTurn(data);
            return;
        }
        if (data.type === "turn_audio") {
            handleTurnAudio(data);
            return;
        }
        if (data.type === "turn_done") {
            if (data.acao === "encerrar") currentMode = "wake";
            return;
        }
        if (data.type === "audio_error") {
            setStatus(`Resposta em texto, mas houve falha no áudio: ${data.message || "TTS indisponível"}`);
            if (activeTurnId === null) resumeWakeListening(generation);
            return;
        }
        if (data.type === "error") {
            pauseAudio();
            setAilaState("erro", "erro-na-escuta-continua");
            setStatus(`Erro na escuta contínua: ${data.message || "falha desconhecida"}`);
            window.setTimeout(() => resumeWakeListening(generation), 1500);
        }
    }

    function iniciarTurno(data) {
        limparAudioProgressivo("novo turno");
        activeTurnId = data.turn_id;
        window.AILAInterface?.setVoiceTurnBusy?.(true);
        atualizarWatchdogTurno(data.turn_id);
        lastVadMetricsAt = 0;
        currentMode = "processing";
        setAilaState("pensando", "inicio-do-turno-de-voz");
        if (data.transcricao) setStatus(`Você: ${data.transcricao} — AILA está respondendo...`);
        iniciarAudioProgressivo(data.audio_mime_type || "audio/mpeg", data.turn_id);
    }

    function handleTurn(data) {
        pauseAudio();
        setStatus("Resposta pronta; preparando o áudio completo...");
        if (data.audio_base64) handleTurnAudio(data);
    }

    async function handleTurnAudio(data) {
        const currentGeneration = generation;
        if (!data.audio_base64) return;
        const tamanhoBytes = Math.floor(data.audio_base64.length * 3 / 4) - (data.audio_base64.endsWith("==") ? 2 : data.audio_base64.endsWith("=") ? 1 : 0);
        console.log(`[AILA] áudio recebido: ${tamanhoBytes} bytes (${data.audio_base64.length} bytes em base64)`);
        const bytes = Uint8Array.from(atob(data.audio_base64), character => character.charCodeAt(0));
        const url = URL.createObjectURL(new Blob([bytes], { type: data.audio_mime_type || "audio/mpeg" }));
        const player = document.createElement("audio");
        player.className = "voice-audio-player";
        player.controls = true;
        player.hidden = true;
        player.src = url;
        document.body.appendChild(player);
        acompanharAudioDaAila(player);
        setStatus("A AILA está respondendo por voz...");
        setAilaState("falando", "inicio-do-audio-de-voz");
        const ended = new Promise((resolve, reject) => {
            player.addEventListener("ended", resolve, { once: true });
            player.addEventListener("error", () => reject(new Error(`Falha na mídia de áudio (código ${player.error?.code ?? "desconhecido"}).`)), { once: true });
        });
        try {
            if (context && context.state !== "running") await context.resume();
            await player.play();
            await ended;
            await resumeWakeListening(currentGeneration);
        } catch (error) {
            console.warn("[AILA] reprodução falhou:", {
                name: error.name,
                message: error.message,
                audioContextState: context?.state,
                mediaErrorCode: player.error?.code ?? null,
            }, error);
            setAilaState("erro", "falha-na-reproducao-de-voz");
            player.addEventListener("ended", async () => {
                await resumeWakeListening(currentGeneration);
            }, { once: true });
            player.addEventListener("error", async () => {
                await resumeWakeListening(currentGeneration);
            }, { once: true });
            const retryButton = document.createElement("button");
            retryButton.type = "button";
            retryButton.textContent = "Toque para reproduzir áudio";
            retryButton.addEventListener("click", async () => {
                try {
                    if (context && context.state !== "running") await context.resume();
                    setAilaState("falando", "reproducao-manual-de-voz");
                    await player.play();
                    retryButton.remove();
                    setStatus("A AILA está respondendo por voz...");
                } catch (retryError) {
                    console.warn("[AILA] reprodução manual também falhou:", retryError);
                    setStatus(`Não foi possível reproduzir o áudio: ${retryError.message}`);
                }
            });
            log?.appendChild(retryButton);
            setStatus("Toque para ouvir a resposta; depois a escuta contínua será retomada.");
            return;
        }
    }

    function iniciarAudioProgressivo(mime, turnId = activeTurnId) {
        limparAudioProgressivo();
        const player = new Audio();
        player.preload = "auto";
        const playback = {
            player, mime, turnId, chunks: [], queue: [], recoveryChunks: [],
            sourceBuffer: null, mediaSource: null, ended: false, started: false,
            hasPlayed: false, firstChunkAt: null, lastAppendedSequence: null,
            lastAppendedBytes: 0, retryTimer: null, sourceOpenTimer: null,
            playStartTimer: null, finishTimer: null, appendErrors: 0,
            appendedChunks: 0, receivedChunks: 0, receivedBytes: 0,
            createdAt: performance.now(), closeReason: null,
        };
        streamedAudio = playback;
        acompanharAudioDaAila(player);
        player.addEventListener("playing", () => {
            playback.hasPlayed = true;
            playback.recoveryChunks = [];
            setAilaState("falando", "audio-progressivo");
            clearTimeout(playback.playStartTimer);
            playback.playStartTimer = null;
            console.info(
                `[AILA] playback começou turn=${turnId} ` +
                `ms_desde_turno=${Math.round(performance.now() - playback.createdAt)} ` +
                `chunks_recebidos=${playback.receivedChunks} chunks_bufferizados=${playback.appendedChunks}`
            );
        });
        player.addEventListener("waiting", () => console.warn(`[AILA] player aguardando dados turn=${turnId} currentTime=${player.currentTime.toFixed(2)}`));
        player.addEventListener("stalled", () => console.warn(`[AILA] player stalled turn=${turnId}`));
        player.addEventListener("error", () => {
            playback.errorOccurred = true;
            console.error(`[AILA] elemento de áudio erro turn=${turnId} code=${player.error?.code} network=${player.networkState} ready=${player.readyState}`);
            if (playback.hasPlayed) falhaDeReproducao(playback, `O navegador rejeitou o áudio (erro ${player.error?.code ?? "desconhecido"}).`);
            else trocarParaFallback(playback, "erro no elemento audio antes do primeiro playback");
        });
        player.addEventListener("durationchange", () => {
            if (playback.ended) agendarTimeoutFimPlayback(playback);
        });
        const mediaSource = window.MediaSource;
        let mseSupported = false;
        let audioSupported = false;
        try { mseSupported = Boolean(mediaSource?.isTypeSupported?.(mime)); }
        catch (error) { console.error(`[AILA] isTypeSupported falhou turn=${turnId}:`, error); }
        try { audioSupported = Boolean(player.canPlayType(mime)); }
        catch (error) { console.error(`[AILA] canPlayType falhou turn=${turnId}:`, error); }
        console.info(`[AILA] formato de áudio turn=${turnId} mime=${mime} mse=${mseSupported} audio=${audioSupported}`);
        if (!mseSupported) {
            playback.fallback = true;
            console.warn(`[AILA] fallback acumulado ativado turn=${turnId}: MSE não suporta ${mime}`);
            setStatus(audioSupported
                ? "Este navegador não oferece MSE para o áudio; vou reproduzi-lo quando a geração terminar."
                : `O navegador não consegue reproduzir ${mime}; a resposta textual continua disponível.`);
            return;
        }
        playback.mediaSource = new mediaSource();
        player.src = URL.createObjectURL(playback.mediaSource);
        playback.objectUrl = player.src;
        playback.mediaSource.addEventListener("sourceopen", () => {
            if (streamedAudio !== playback || playback.fallback) return;
            clearTimeout(playback.sourceOpenTimer);
            playback.sourceOpenTimer = null;
            console.info(`[AILA] MediaSource sourceopen turn=${turnId} readyState=${playback.mediaSource.readyState}`);
            try {
                playback.sourceBuffer = playback.mediaSource.addSourceBuffer(mime);
                console.info(`[AILA] SourceBuffer criado turn=${turnId} mime=${mime}`);
                playback.queue.push(...playback.chunks);
                playback.chunks = [];
                playback.sourceBuffer.addEventListener("updateend", () => {
                    if (playback.lastAppendedSequence !== null) {
                        playback.appendErrors = 0;
                        console.info(`[AILA] SourceBuffer aceitou turn=${turnId} seq=${playback.lastAppendedSequence} bytes=${playback.lastAppendedBytes}`);
                        control("audio_ack", { turn_id: playback.turnId, seq: playback.lastAppendedSequence });
                        playback.lastAppendedSequence = null;
                        playback.lastAppendedBytes = 0;
                    }
                    if (removerAudioJaReproduzido(playback)) return;
                    tocarFilaAudio(playback);
                    finalizarSourceBufferSePronto(playback);
                });
                playback.sourceBuffer.addEventListener("error", () => {
                    console.error(`[AILA] SourceBuffer error turn=${turnId}`);
                    if (playback.hasPlayed) falhaDeReproducao(playback, "SourceBuffer sinalizou erro durante a reprodução.");
                    else trocarParaFallback(playback, "SourceBuffer sinalizou erro antes do primeiro playback");
                });
                playback.sourceBuffer.addEventListener("abort", () => console.error(`[AILA] SourceBuffer abort turn=${turnId}`));
                tocarFilaAudio(playback);
            } catch (error) {
                console.error(`[AILA] addSourceBuffer falhou turn=${turnId}:`, error.name, error.message);
                trocarParaFallback(playback, `addSourceBuffer: ${error.name}`);
            }
        }, { once: true });
        playback.mediaSource.addEventListener("sourceended", () => console.info(`[AILA] MediaSource sourceended turn=${turnId}`));
        playback.mediaSource.addEventListener("sourceclose", event => console.info(
            `[AILA] MediaSource sourceclose turn=${turnId} reason=${playback.closeReason || "inesperado"} ` +
            `readyState=${event.target.readyState} playerPaused=${playback.player.paused}`
        ));
        playback.sourceOpenTimer = window.setTimeout(() => {
            if (streamedAudio === playback && !playback.sourceBuffer && !playback.fallback) {
                console.error(`[AILA] MediaSource sourceopen timeout turn=${turnId}`);
                trocarParaFallback(playback, "sourceopen não ocorreu em 3 segundos");
            }
        }, SOURCE_OPEN_TIMEOUT_MS);
    }

    function trocarParaFallback(playback, reason) {
        if (streamedAudio !== playback || playback.fallback || playback.hasPlayed) return;
        console.warn(`[AILA] usando fallback de áudio acumulado turn=${playback.turnId}: ${reason}`);
        playback.fallback = true;
        playback.closeReason = `fallback: ${reason}`;
        clearTimeout(playback.sourceOpenTimer);
        clearTimeout(playback.playStartTimer);
        playback.sourceOpenTimer = null;
        playback.playStartTimer = null;
        const recoverable = playback.recoveryChunks.length
            ? playback.recoveryChunks.slice()
            : [...playback.chunks, ...playback.queue];
        playback.chunks = recoverable;
        playback.queue = [];
        playback.recoveryChunks = [];
        playback.sourceBuffer = null;
        playback.mediaSource = null;
        playback.errorOccurred = false;
        playback.player.pause();
        playback.player.removeAttribute("src");
        playback.player.load();
        if (playback.objectUrl) URL.revokeObjectURL(playback.objectUrl);
        playback.objectUrl = null;
        playback.errorOccurred = false;
        setStatus("Reprodução progressiva indisponível; aguardando o fim do áudio para usar o fallback.");
        for (const item of recoverable) control("audio_ack", { turn_id: playback.turnId, seq: item.sequence });
    }

    function adicionarChunkAudio(base64, sequence) {
        if (!streamedAudio || !base64) return;
        const bytes = Uint8Array.from(atob(base64), character => character.charCodeAt(0));
        const item = { bytes, sequence };
        streamedAudio.receivedChunks += 1;
        streamedAudio.receivedBytes += bytes.byteLength;
        console.info(
            `[AILA] chunk recebido do servidor turn=${streamedAudio.turnId} seq=${sequence} ` +
            `bytes=${bytes.byteLength} total_chunks=${streamedAudio.receivedChunks} ` +
            `total_bytes=${streamedAudio.receivedBytes}`
        );
        if (streamedAudio.firstChunkAt === null) {
            streamedAudio.firstChunkAt = performance.now();
            console.info(`[AILA] primeiro chunk cliente turn=${streamedAudio.turnId} ms_desde_turno=${Math.round(streamedAudio.firstChunkAt - streamedAudio.createdAt)}`);
        }
        if (!streamedAudio.hasPlayed) streamedAudio.recoveryChunks.push(item);
        if (!streamedAudio.sourceBuffer && !streamedAudio.mediaSource) {
            streamedAudio.chunks.push(item);
            control("audio_ack", { turn_id: streamedAudio.turnId, seq: sequence });
            return;
        }
        if (!streamedAudio.sourceBuffer) {
            streamedAudio.chunks.push(item);
            return;
        }
        streamedAudio.queue.push(item);
        tocarFilaAudio(streamedAudio);
    }

    function tocarFilaAudio(playback) {
        if (streamedAudio !== playback || !playback.sourceBuffer || playback.sourceBuffer.updating) return;
        const ranges = playback.sourceBuffer.buffered;
        if (playback.started && ranges.length && ranges.end(ranges.length - 1) - playback.player.currentTime > 8) {
            if (!playback.retryTimer) playback.retryTimer = window.setTimeout(() => {
                playback.retryTimer = null;
                tocarFilaAudio(playback);
            }, 100);
            return;
        }
        const chunk = playback.queue.shift();
        if (chunk) {
            try {
                playback.sourceBuffer.appendBuffer(chunk.bytes);
                playback.lastAppendedSequence = chunk.sequence;
                playback.lastAppendedBytes = chunk.bytes.byteLength;
                playback.appendedChunks += 1;
                if (!playback.started) {
                    playback.started = true;
                    const requestedAt = performance.now();
                    console.info(`[AILA] play() solicitado turn=${playback.turnId} buffered_chunks=${playback.appendedChunks}`);
                    playback.player.play().then(() => {
                        console.info(`[AILA] play() promise resolvida turn=${playback.turnId} ms=${Math.round(performance.now() - requestedAt)}`);
                    }).catch(error => {
                        console.error(`[AILA] play() rejeitado turn=${playback.turnId} name=${error.name} message=${error.message}`);
                        mostrarBotaoReproducao(playback);
                    });
                    playback.playStartTimer = window.setTimeout(() => {
                        if (streamedAudio === playback && !playback.hasPlayed) {
                            trocarParaFallback(playback, "evento playing não ocorreu em 6 segundos");
                        }
                    }, PLAY_START_TIMEOUT_MS);
                }
            } catch (error) {
                playback.appendErrors += 1;
                console.error(`[AILA] appendBuffer falhou turn=${playback.turnId} seq=${chunk.sequence} ` +
                    `bytes=${chunk.bytes.byteLength} errors=${playback.appendErrors} ` +
                    `name=${error.name} message=${error.message}`);
                playback.queue.unshift(chunk);
                if (ranges.length && playback.player.currentTime > 2 && !playback.sourceBuffer.updating) {
                    try {
                        playback.sourceBuffer.remove(ranges.start(0), playback.player.currentTime - 1);
                    } catch (_) {}
                }
                if (!playback.retryTimer) playback.retryTimer = window.setTimeout(() => {
                    playback.retryTimer = null;
                    if (playback.appendErrors >= 3 && !playback.hasPlayed) {
                        trocarParaFallback(playback, "appendBuffer falhou três vezes antes do playback");
                    } else if (playback.appendErrors >= 3) {
                        falhaDeReproducao(playback, "appendBuffer falhou repetidamente.");
                    } else {
                        tocarFilaAudio(playback);
                    }
                }, 150);
            }
        }
    }

    function mostrarBotaoReproducao(playback) {
        if (playback.retryButton || streamedAudio !== playback) return;
        const retryButton = document.createElement("button");
        retryButton.type = "button";
        retryButton.textContent = "Toque para ouvir a resposta da AILA";
        retryButton.addEventListener("click", async () => {
            try {
                if (context && context.state !== "running") await context.resume();
                await playback.player.play();
                console.info(`[AILA] play() iniciado por clique turn=${playback.turnId}`);
                retryButton.remove();
                playback.retryButton = null;
            } catch (error) {
                setStatus(`Não foi possível reproduzir o áudio: ${error.message}`);
            }
        });
        playback.retryButton = retryButton;
        log?.appendChild(retryButton);
        setStatus("O navegador bloqueou a reprodução automática. Toque no botão para ouvir.");
    }

    function removerAudioJaReproduzido(playback) {
        const ranges = playback.sourceBuffer?.buffered;
        if (!ranges?.length || playback.sourceBuffer.updating || playback.player.currentTime <= 6) return false;
        const start = ranges.start(0);
        const end = playback.player.currentTime - 2;
        if (end <= start) return false;
        try {
            playback.sourceBuffer.remove(start, end);
            return true;
        } catch (_) {
            return false;
        }
    }

    function finalizarSourceBufferSePronto(playback) {
        if (streamedAudio !== playback || !playback.ended || playback.queue.length || playback.sourceBuffer?.updating) return;
        if (playback.mediaSource?.readyState === "open") {
            try {
                playback.mediaSource.endOfStream();
                console.info(`[AILA] endOfStream chamado turn=${playback.turnId}`);
            } catch (error) {
                console.error(`[AILA] endOfStream falhou turn=${playback.turnId}:`, error.name, error.message);
            }
        }
    }

    function agendarTimeoutFimPlayback(playback) {
        clearTimeout(playback.finishTimer);
        const duration = Number.isFinite(playback.player.duration) && playback.player.duration > 0
            ? Math.max(30000, (playback.player.duration - playback.player.currentTime + 30) * 1000)
            : 10 * 60 * 1000;
        playback.finishTimer = window.setTimeout(() => {
            if (streamedAudio === playback && activeTurnId === playback.turnId) {
                falhaDeReproducao(playback, "O player não sinalizou o fim do áudio dentro do limite.");
            }
        }, duration);
    }

    function finalizarAudioProgressivo(expectedGeneration, turnId = activeTurnId) {
        const playback = streamedAudio;
        if (!playback) {
            if (activeTurnId === turnId) resumeWakeListening(expectedGeneration, turnId);
            return;
        }
        if (playback.turnId !== turnId || activeTurnId !== turnId) return;
        playback.ended = true;
        if (playback.errorOccurred) {
            console.warn(`[AILA] áudio não pôde ser decodificado turn=${turnId}`, playback.player.error?.code);
            limparAudioProgressivo();
            activeTurnId = null;
            setStatus("A resposta textual foi preservada, mas o navegador não conseguiu decodificar o áudio. Escuta retomada.");
            resumeWakeListening(expectedGeneration, turnId);
            return;
        }
        if (!playback.sourceBuffer) {
            if (!playback.chunks.length) {
                limparAudioProgressivo();
                activeTurnId = null;
                setStatus("A resposta foi concluída, mas nenhum chunk de áudio chegou. Escuta retomada.");
                resumeWakeListening(expectedGeneration, turnId);
                return;
            }
            if (!playback.player.canPlayType(playback.mime)) {
                limparAudioProgressivo();
                activeTurnId = null;
                setStatus(`A resposta textual foi preservada; o navegador não reproduz ${playback.mime}. Escuta retomada.`);
                resumeWakeListening(expectedGeneration, turnId);
                return;
            }
            const blob = new Blob(playback.chunks.map(item => item.bytes), { type: playback.mime });
            for (const item of playback.chunks) control("audio_ack", { turn_id: turnId, seq: item.sequence });
            playback.fallback = true;
            playback.mediaSource = null;
            playback.player.src = URL.createObjectURL(blob);
            playback.objectUrl = playback.player.src;
            playback.player.load();
            playback.started = true;
            console.warn(`[AILA] fallback Blob turn=${turnId} chunks=${playback.chunks.length} bytes=${playback.receivedBytes}`);
        } else {
            tocarFilaAudio(playback);
            finalizarSourceBufferSePronto(playback);
            if (!playback.started && !playback.queue.length) {
                limparAudioProgressivo();
                activeTurnId = null;
                resumeWakeListening(expectedGeneration, turnId);
                return;
            }
        }
        playback.player.addEventListener("ended", async () => {
            if (activeTurnId !== turnId || streamedAudio !== playback) return;
            console.info(`[AILA] playback ended turn=${turnId} buffered_chunks=${playback.appendedChunks} elapsed=${((performance.now() - playback.createdAt) / 1000).toFixed(2)}s`);
            clearTimeout(playback.finishTimer);
            playback.closeReason = "fim normal da reprodução";
            if (playback.objectUrl) URL.revokeObjectURL(playback.objectUrl);
            streamedAudio = null;
            activeTurnId = null;
            await resumeWakeListening(expectedGeneration, turnId);
        }, { once: true });
        playback.player.addEventListener("error", async () => {
            if (activeTurnId !== turnId) return;
            console.warn(`[AILA] falha de reprodução turn=${turnId}`, playback.player.error?.code);
            limparAudioProgressivo("erro de reprodução");
            activeTurnId = null;
            await resumeWakeListening(expectedGeneration, turnId);
        }, { once: true });
        if (playback.fallback) {
            playback.player.play().then(() => {
                console.info(`[AILA] play() Blob fallback resolvida turn=${turnId}`);
            }).catch(error => {
                console.error(`[AILA] play() Blob fallback rejeitada turn=${turnId}:`, error.name, error.message);
                mostrarBotaoReproducao(playback);
            });
        }
        agendarTimeoutFimPlayback(playback);
    }

    function limparAudioProgressivo(reason = "limpeza") {
        if (!streamedAudio) return;
        streamedAudio.closeReason = reason;
        streamedAudio.player.pause();
        if (streamedAudio.retryTimer) clearTimeout(streamedAudio.retryTimer);
        for (const timer of [streamedAudio.sourceOpenTimer, streamedAudio.playStartTimer, streamedAudio.finishTimer]) {
            if (timer) clearTimeout(timer);
        }
        streamedAudio.retryButton?.remove();
        if (streamedAudio.objectUrl) URL.revokeObjectURL(streamedAudio.objectUrl);
        streamedAudio.player.removeAttribute("src");
        streamedAudio.player.load();
        streamedAudio = null;
    }

    function stop(sendStop = true) {
        if (sendStop) {
            manualStopRequested = true;
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
            clearTimeout(reconnectStableTimer);
            reconnectStableTimer = null;
            reconnectAttempts = 0;
        }
        if (!active && !stream && !socket && !context) return;
        conversationHandshake?.reject(new Error("Sessão de voz encerrada."));
        const wasActive = active;
        active = false;
        transmitAudio = false;
        clearTimeout(turnWatchdog);
        turnWatchdog = null;
        activeTurnId = null;
        limparAudioProgressivo("escuta desligada");
        clearTimeout(estadoRetornoTimer);
        estadoRetornoTimer = null;
        generation += 1;
        starting = false;
        if (sendStop && socket?.readyState === WebSocket.OPEN) control("stop");
        worklet?.port.postMessage({ type: "pause" });
        stopMicAnalysis();
        try { source?.disconnect(); } catch (_) {}
        try { worklet?.disconnect(); } catch (_) {}
        try { analyser?.disconnect(); } catch (_) {}
        try { analyserSink?.disconnect(); } catch (_) {}
        stream?.getTracks().forEach(track => track.stop());
        if (socket && socket.readyState < WebSocket.CLOSING) socket.close();
        if (context && context.state !== "closed") context.close().catch(() => {});
        stream = null;
        source = null;
        worklet = null;
        analyser = null;
        analyserSink = null;
        socket = null;
        context = null;
        window.AILAInterface?.setVoiceTurnBusy?.(false);
        setButton(false);
        if (wasActive && sendStop) setAilaState("ociosa", "escuta-continua-desligada");
        if (sendStop && wasActive) setStatus("Escuta contínua desligada.");
    }

    async function switchConversation(conversationId) {
        if (!conversationId || window.AILAInterface?.isVoiceTurnBusy?.()) return false;
        if (activeTurnId !== null) return false;
        if (!active) {
            const wasReconnecting = Boolean(reconnectTimer);
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
            reconnectAttempts = 0;
            manualStopRequested = false;
            sessionConversationId = conversationId;
            expectedConversationId = conversationId;
            if (wasReconnecting) return await start(conversationId, { reconnect: true });
            return true;
        }
        if (sessionConversationId === conversationId) return true;
        if (starting) return false;
        const previousConversationId = sessionConversationId;
        stop(false);
        const connected = await start(conversationId);
        if (!connected) {
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
            sessionConversationId = previousConversationId;
            expectedConversationId = previousConversationId;
            return false;
        }
        return true;
    }

    button?.addEventListener("click", () => active ? stop() : start());
    window.addEventListener("pagehide", () => stop());
    window.AILAWakeMode = {
        get active() { return active; },
        get reconnecting() { return Boolean(reconnectTimer); },
        get conversationId() { return sessionConversationId; },
        switchConversation,
        stop,
    };
})();
