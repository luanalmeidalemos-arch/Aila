/* ============================================================
   AILA — Cérebro Vivo (grafo.js)
   ------------------------------------------------------------
   Fundo 3D da tela Início: o segundo cérebro (vault do Obsidian)
   vira um cérebro vivo — neurônios pulsando, sinapses com pulsos
   de luz correndo e atualização automática com o grafo real do
   /api/graph.

   O Three.js é carregado sob demanda (CDN) na primeira visita à
   tela Início — não atrasa o carregamento do chat.
   ============================================================ */
(function () {
    "use strict";

    console.log("[Cérebro Vivo] script executado");

    var container = document.getElementById("cerebro-vivo");
    if (!container) return;

    // API pública mínima (mesmo sem WebGL, o script.js não quebra)
    var api = {
        init: function () {},
        setVisivel: function (v) {
            if (v) container.classList.add("ativo");
            else container.classList.remove("ativo");
        },
        setEstado: function () {},
        setAudioLevel: function () {}
    };
    window.CerebroVivo = api;

    var isMobile = window.matchMedia("(max-width: 768px)").matches;
    var ESTADOS_VISUAIS = {
        ociosa: { cor: [0.38, 0.48, 0.60], intensidade: 0.38, velocidade: 0.55, amplitude: 0.015 },
        ouvindo: { cor: [0.28, 0.82, 0.68], intensidade: 0.48, velocidade: 0.72, amplitude: 0.025 },
        pensando: { cor: [0.56, 0.36, 0.92], intensidade: 0.62, velocidade: 0.32, amplitude: 0.018 },
        procurando: { cor: [0.16, 0.48, 1.00], intensidade: 0.90, velocidade: 1.85, amplitude: 0.055 },
        criando: { cor: [1.00, 0.62, 0.12], intensidade: 0.92, velocidade: 1.08, amplitude: 0.055 },
        editando: { cor: [1.00, 0.30, 0.055], intensidade: 1.00, velocidade: 1.24, amplitude: 0.075 },
        agente: { cor: [0.94, 0.16, 0.78], intensidade: 1.00, velocidade: 1.42, amplitude: 0.14 },
        executando: { cor: [0.36, 0.70, 0.78], intensidade: 0.55, velocidade: 1.10, amplitude: 0.04 },
        falando: { cor: [0.30, 0.86, 1.00], intensidade: 0.76, velocidade: 1.08, amplitude: 0.06 },
        autorizacao: { cor: [1.00, 0.82, 0.12], intensidade: 0.82, velocidade: 0.88, amplitude: 0.08 },
        erro: { cor: [1.00, 0.12, 0.16], intensidade: 1.00, velocidade: 2.15, amplitude: 0.10 },
    };
    var TOKEN = "tR7pXq2LmZ9vKd4NbW8sHj3Fc6Gy1Qe5Ua0Oi7Tr4Mp2Sv9Dk6Lz8Bx";
    var POLL_MS = 60000;
    var API_GRAPH = "/api/graph";

    var iniciado = false;
    var carregandoThree = false;
    var visivel = false;
    var pausado = false;
    var nos = [];
    var arestas = [];
    var pulsos = [];
    var noPorId = null;
    var ultimaChave = "";
    var ultimoFrame = 0;
    var quadro = 0;
    var raioBase = isMobile ? 4.2 : 5.4;
    var escalaVisual = 1;
    var nivelAudioAlvo = 0;
    var nivelAudio = 0;
    var corEstado = [1, 1, 1];
    var corEstadoAlvo = [1, 1, 1];
    var intensidadeEstado = 0;
    var intensidadeEstadoAlvo = 0;
    var velocidadeEstado = 1;
    var velocidadeEstadoAlvo = 1;
    var amplitudeEstado = 0.035;
    var amplitudeEstadoAlvo = 0.035;
    var atividadeAtual = "ociosa";

    // Cena
    var THREE = null;
    var renderer = null, cena = null, camera = null, grupoRaiz = null, observerTamanho = null;
    var matNos = null, matArestas = null, matPulsos = null;
    var geoNos = null, geoArestas = null, geoPulsos = null;
    var bufPosNos = null, bufCorNos = null, bufSizeNos = null, bufOpNos = null;
    var bufPosArestas = null, bufCorArestas = null;
    var bufPosPulsos = null, bufCorPulsos = null, bufSizePulsos = null, bufOpPulsos = null;

    // Capacidades máximas iniciais dos buffers (expandem sob demanda)
    var CAP_NOS = 8192, CAP_ARESTAS = 16384, CAP_PULSOS = 1024;

    // ── Shaders ─────────────────────────────────────────────
    var VERT_PONTO = [
        "attribute float size;",
        "attribute vec3 cor;",
        "attribute float opacidade;",
        "uniform mediump float uAudioLevel;",
        "varying vec3 vCor;",
        "varying float vOpacidade;",
        "void main() {",
        "  vCor = cor;",
        "  vOpacidade = opacidade;",
        "  vec4 mv = modelViewMatrix * vec4(position, 1.0);",
        "  gl_PointSize = max(5.0, size * (300.0 / max(1.0, -mv.z)) * (1.0 + uAudioLevel * 0.38));",
        "  gl_Position = projectionMatrix * mv;",
        "}"
    ].join("\n");

    var FRAG_PONTO = [
        "precision mediump float;",
        "varying vec3 vCor;",
        "varying float vOpacidade;",
        "uniform mediump float uAudioLevel;",
        "uniform vec3 uEstadoCor;",
        "uniform float uEstadoIntensidade;",
        "void main() {",
        "  vec2 p = gl_PointCoord - 0.5;",
        "  float d = length(p);",
        // Halo radial suave, sem smoothstep invertido (indefinido em GLSL).
        "  float halo = exp(-d * d * 20.0);",
        "  float nucleo = exp(-d * d * 110.0);",
        "  float brilho = 0.70 + uAudioLevel * 0.30;",
        "  float a = (halo * 0.36 + nucleo * 0.46) * vOpacidade * (0.9 + uAudioLevel * 0.16);",
        "  if (a < 0.01) discard;",
        "  vec3 cor = mix(vCor, uEstadoCor, uEstadoIntensidade);",
        "  gl_FragColor = vec4(cor * brilho, min(1.0, a));",
        "}"
    ].join("\n");

    function setEstado(estado) {
        if (estado === "autorizando") estado = "autorizacao";
        var visual = ESTADOS_VISUAIS[estado];
        if (!visual) return;
        atividadeAtual = estado;
        corEstadoAlvo = visual.cor;
        intensidadeEstadoAlvo = visual.intensidade * (isMobile ? 0.48 : 1);
        velocidadeEstadoAlvo = visual.velocidade;
        amplitudeEstadoAlvo = visual.amplitude * (isMobile ? 0.48 : 1);
        var rgb = visual.cor.map(function (canal) { return Math.round(canal * 255); });
        container.style.setProperty("--cerebro-estado-cor", "rgb(" + rgb.join(", ") + ")");
        container.style.setProperty(
            "--cerebro-estado-intensidade",
            String(visual.intensidade * (isMobile ? 0.48 : 1))
        );
    }

    api.setEstado = setEstado;
    setEstado(container.dataset.estado || "ociosa");
    window.addEventListener("aila:estado", function (evento) {
        setEstado(evento.detail && evento.detail.estado);
    });

    // ── Cores do cérebro ────────────────────────────────────
    var C_COROA = [0.31, 0.82, 0.65];   // verde (folhas)
    var C_MEIO = [0.55, 0.89, 0.94];    // ciano
    var C_NUCLEO = [0.70, 0.55, 1.00];  // roxo (hubs)
    var C_ARESTA_A = [0.35, 0.75, 0.85];
    var C_ARESTA_B = [0.55, 0.45, 0.95];
    var C_PULSO = [0.85, 1.00, 1.00];

    function corInterp(a, b, t) {
        return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
    }

    // ── Carrega Three.js sob demanda ────────────────────────
    var FONTES_THREE = [
        "/chat/three.min.js",
        "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js",
        "https://unpkg.com/three@0.128.0/build/three.min.js",
        "https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"
    ];

    function carregarThree(cb) {
        if (window.THREE) {
            console.log("[Cérebro Vivo] Three.js carregado");
            cb(); return;
        }
        if (carregandoThree) return; // evita tags duplicadas entre chamadas
        carregandoThree = true;

        var idx = 0;
        var timeout = null;
        var desistiu = false;

        function limpar() {
            if (timeout) { clearTimeout(timeout); timeout = null; }
            carregandoThree = false;
        }

        function tentarProxima() {
            idx++;
            if (idx < FONTES_THREE.length) {
                carregarScript(FONTES_THREE[idx]);
            } else {
                // Todas as CDNs falharam — cai no gradiente CSS
                console.error("[Cérebro Vivo] ERRO: nenhum CDN respondeu");
                desistiu = true;
                limpar();
                container.classList.add("sem-webgl");
            }
        }

        function carregarScript(src) {
            console.log("[Cérebro Vivo] tentando CDN: " + src);
            var s = document.createElement("script");
            s.src = src;
            s.onload = function () {
                if (desistiu) return;
                if (window.THREE) {
                    console.log("[Cérebro Vivo] Three.js carregado");
                    limpar(); cb();
                }
                else tentarProxima(); // carregou mas não expôs THREE
            };
            s.onerror = function () {
                if (!desistiu) tentarProxima();
            };
            document.head.appendChild(s);
        }

        // Timeout total (~10s): se nenhuma CDN responder, aplica o fallback CSS
        timeout = setTimeout(function () {
            console.error("[Cérebro Vivo] ERRO: nenhum CDN respondeu");
            desistiu = true;
            container.classList.add("sem-webgl");
            limpar();
        }, 10000);

        carregarScript(FONTES_THREE[idx]);
    }

    // ── Inicialização real ──────────────────────────────────
    function iniciarReal() {
        if (iniciado) return;
        THREE = window.THREE;
        if (!THREE) { container.classList.add("sem-webgl"); return; }

        try {
            renderer = new THREE.WebGLRenderer({
                antialias: !isMobile,
                alpha: true,
                premultipliedAlpha: false,   // <-- ADICIONAR: corrige o "sumiço" da mistura aditiva sobre fundo transparente
                powerPreference: "high-performance"
            });
        } catch (e) {
            container.classList.add("sem-webgl");
            return;
        }
        iniciado = true;

        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile ? 1.5 : 2));
        var larguraInicial = container.clientWidth || window.innerWidth;
        var alturaInicial = container.clientHeight || window.innerHeight;
        renderer.setSize(larguraInicial, alturaInicial);
        renderer.setClearColor(0x000000, 0);   // <-- garante transparente de verdade (desfaz o clear opaco que adicionamos antes)
        container.appendChild(renderer.domElement);
        
        cena = new THREE.Scene();
        camera = new THREE.PerspectiveCamera(55, larguraInicial / alturaInicial, 0.1, 100);
        camera.position.set(0, 0.8, 13.5);   // era 8.6 — agora mais distante
        camera.lookAt(0, 0, 0);

        grupoRaiz = new THREE.Group();
        grupoRaiz.position.x = 0;
        cena.add(grupoRaiz);

        // Nós (neurônios)
        geoNos = new THREE.BufferGeometry();
        geoNos.setAttribute("position", new THREE.BufferAttribute(new Float32Array(CAP_NOS * 3), 3));
        geoNos.setAttribute("color", new THREE.BufferAttribute(new Float32Array(CAP_NOS * 3), 3));
        geoNos.setAttribute("size", new THREE.BufferAttribute(new Float32Array(CAP_NOS), 1));
        geoNos.setAttribute("opacidade", new THREE.BufferAttribute(new Float32Array(CAP_NOS), 1));
        geoNos.setDrawRange(0, 0);
        var canvasBrilho = document.createElement("canvas");
        canvasBrilho.width = canvasBrilho.height = 64;
        var contextoBrilho = canvasBrilho.getContext("2d");
        var gradienteBrilho = contextoBrilho.createRadialGradient(32, 32, 0, 32, 32, 32);
        gradienteBrilho.addColorStop(0, "rgba(255,255,255,1)");
        gradienteBrilho.addColorStop(0.16, "rgba(255,255,255,0.82)");
        gradienteBrilho.addColorStop(0.48, "rgba(255,255,255,0.22)");
        gradienteBrilho.addColorStop(1, "rgba(255,255,255,0)");
        contextoBrilho.fillStyle = gradienteBrilho;
        contextoBrilho.fillRect(0, 0, 64, 64);
        var texturaBrilho = new THREE.CanvasTexture(canvasBrilho);
        matNos = new THREE.PointsMaterial({
            map: texturaBrilho, size: isMobile ? 13 : 16,
            sizeAttenuation: false, vertexColors: true, transparent: true,
            opacity: 0.6, blending: THREE.AdditiveBlending,
            depthTest: false, depthWrite: false
        });
        var pontosNos = new THREE.Points(geoNos, matNos);
        pontosNos.renderOrder = 2;
        grupoRaiz.add(pontosNos);

        // Arestas (sinapses)
        geoArestas = new THREE.BufferGeometry();
        geoArestas.setAttribute("position", new THREE.BufferAttribute(new Float32Array(CAP_ARESTAS * 6), 3));
        geoArestas.setAttribute("color", new THREE.BufferAttribute(new Float32Array(CAP_ARESTAS * 6), 3));
        geoArestas.setDrawRange(0, 0);
        matArestas = new THREE.LineBasicMaterial({
            vertexColors: true, transparent: true,
            opacity: isMobile ? 0.22 : 0.30,
            blending: THREE.AdditiveBlending, depthWrite: false
        });
        grupoRaiz.add(new THREE.LineSegments(geoArestas, matArestas));

        // Pulsos (informações correndo pelas sinapses)
        geoPulsos = new THREE.BufferGeometry();
        geoPulsos.setAttribute("position", new THREE.BufferAttribute(new Float32Array(CAP_PULSOS * 3), 3));
        geoPulsos.setAttribute("cor", new THREE.BufferAttribute(new Float32Array(CAP_PULSOS * 3), 3));
        geoPulsos.setAttribute("size", new THREE.BufferAttribute(new Float32Array(CAP_PULSOS), 1));
        geoPulsos.setAttribute("opacidade", new THREE.BufferAttribute(new Float32Array(CAP_PULSOS), 1));
        geoPulsos.setDrawRange(0, 0);
        matPulsos = new THREE.ShaderMaterial({
            vertexShader: VERT_PONTO, fragmentShader: FRAG_PONTO,
            uniforms: {
                uAudioLevel: { value: 0 },
                uEstadoCor: { value: new THREE.Color(1, 1, 1) },
                uEstadoIntensidade: { value: 0 }
            },
            transparent: true, blending: THREE.AdditiveBlending,
            depthTest: false, depthWrite: false
        });
        var pontosPulsos = new THREE.Points(geoPulsos, matPulsos);
        pontosPulsos.renderOrder = 3;
        grupoRaiz.add(pontosPulsos);

        // Referências rápidas
        bufPosNos = geoNos.getAttribute("position");
        bufCorNos = geoNos.getAttribute("color");
        bufSizeNos = geoNos.getAttribute("size");
        bufOpNos = geoNos.getAttribute("opacidade");
        bufPosArestas = geoArestas.getAttribute("position");
        bufCorArestas = geoArestas.getAttribute("color");
        bufPosPulsos = geoPulsos.getAttribute("position");
        bufCorPulsos = geoPulsos.getAttribute("cor");
        bufSizePulsos = geoPulsos.getAttribute("size");
        bufOpPulsos = geoPulsos.getAttribute("opacidade");

        // Eventos
        window.addEventListener("resize", aoRedimensionar);
        if (window.ResizeObserver) {
            observerTamanho = new ResizeObserver(aoRedimensionar);
            observerTamanho.observe(container);
        }
        aoRedimensionar();
        document.addEventListener("visibilitychange", function () {
            pausado = document.hidden;
            ultimoFrame = 0;
        });

        // Carga inicial + atualização periódica (sempre sincronizado com o Obsidian)
        carregarDados();
        setInterval(carregarDados, POLL_MS);

        requestAnimationFrame(animar);
    }

    // ── Responsivo ─────────────────────────────────────────
    function aoRedimensionar() {
        if (!renderer) return;
        var w = container.clientWidth || window.innerWidth;
        var h = container.clientHeight || window.innerHeight;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
        raioBase = (w < 768) ? 4.2 : 5.4;
        // Enquadramento fixo: usa SEMPRE a config do modo retrato (escala 3x + camera recuada)
        var enquadrarAmplo = true;
        escalaVisual = enquadrarAmplo ? 3 : 1;
        if (enquadrarAmplo) {
            var raio = raioBase * escalaVisual;
            var tangente = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
            // Enquadra a esfera em perspectiva e reserva espaço para a expansão máxima do áudio.
            var meiaAbertura = Math.atan(tangente * Math.min(1, camera.aspect));
            var distancia = (raio * 1.20) / Math.sin(meiaAbertura);
            camera.position.set(0, 0.8 * distancia / 13.5, distancia);
        } else {
            camera.position.set(0, 0.8, 13.5);
        }
        if (grupoRaiz) grupoRaiz.position.x = 0;
        if (nos.length) posicionar(nos);
    }

    // ── Carga de dados ─────────────────────────────────────
    async function carregarDados() {
        try {
            var res = await fetch(API_GRAPH, { headers: { "Authorization": "Bearer " + TOKEN } });
            var data = await res.json();
            if (data && data.ok && Array.isArray(data.nodes)) {
                console.log("[Cérebro Vivo] grafo recebido: " + data.nodes.length + " nós, " + ((data.edges || []).length) + " arestas");
                construir(data);
            }
        } catch (e) {
            console.error("[Cérebro Vivo] ERRO fetch grafo: " + (e && e.message ? e.message : e));
            // servidor indisponível — tenta na próxima rodada
        }
    }

    // ── Construção do grafo ────────────────────────────────
    function construir(dados) {
        var chave =
            dados.nodes.map(function (n) { return n.id + ":" + (n.grau || 0); }).join(",") +
            "|" +
            (dados.edges || []).map(function (e) { return e.fonte + ">" + e.destino; }).join(",");
        if (chave === ultimaChave && nos.length) return;
        ultimaChave = chave;

        var maxGrau = 1;
        dados.nodes.forEach(function (d) { if ((d.grau || 0) > maxGrau) maxGrau = d.grau; });

        var antigos = noPorId || {};
        var mapa = {};
        var novos = [];

        dados.nodes.forEach(function (d) {
            var n = antigos[d.id];
            if (!n) {
                n = {
                    id: d.id,
                    pos: new THREE.Vector3(
                        (Math.random() - 0.5) * 3,
                        (Math.random() - 0.5) * 3,
                        (Math.random() - 0.5) * 3
                    )
                };
            }
            n.grau = d.grau || 0;
            n.grauNorm = maxGrau ? Math.min(1, n.grau / maxGrau) : 0;
            mapa[d.id] = n;
            novos.push(n);
        });

        nos = novos;
        noPorId = mapa;
        posicionar(nos);

        // Arestas
        var novasArestas = [];
        dados.edges.forEach(function (e) {
            var na = mapa[e.fonte], nb = mapa[e.destino];
            if (na && nb && na !== nb) {
                novasArestas.push({ na: na, nb: nb, t: Math.random(), vel: 0.10 + Math.random() * 0.30 });
            }
        });
        arestas = novasArestas;

        // Pulsos (limitados para performance no celular)
        var qtd = Math.min(arestas.length, isMobile ? 180 : 420);
        pulsos = [];
        for (var i = 0; i < qtd; i++) {
            pulsos.push({ aresta: arestas[i], t: Math.random(), vel: 0.16 + Math.random() * 0.34 });
        }

        garantirCapacidade();
        preencherBuffers();
    }

    // Layout: casca esférica — hubs no núcleo, folhas na superfície
    function posicionar(lista) {
        var n = lista.length;
        if (!n) return;
        var golden = Math.PI * (3 - Math.sqrt(5));
        for (var i = 0; i < n; i++) {
            var no = lista[i];
            var y = 1 - (i / (n - 1)) * 2;
            var r = Math.sqrt(Math.max(0, 1 - y * y));
            var theta = golden * i;
            var raio = raioBase * (0.55 + 0.45 * (1 - (no.grauNorm || 0)));
            no.alvo = no.alvo || new THREE.Vector3();
            no.alvo.set(
                Math.cos(theta) * r * raio,
                y * raio * 0.92,
                Math.sin(theta) * r * raio
            );
        }
    }

    // ── Buffers ────────────────────────────────────────────
    function expande(geo, nome, itemSize, alvo) {
        var attr = geo.getAttribute(nome);
        if (attr.count >= alvo) return attr;
        var novo = new Float32Array(Math.max(alvo, Math.ceil(alvo * 1.25)));
        novo.set(attr.array.subarray(0, attr.count * itemSize));
        var novoAttr = new THREE.BufferAttribute(novo, itemSize);
        geo.setAttribute(nome, novoAttr);
        return novoAttr;
    }

    function garantirCapacidade() {
        bufPosNos = expande(geoNos, "position", 3, nos.length * 3);
        bufCorNos = expande(geoNos, "color", 3, nos.length * 3);
        bufSizeNos = expande(geoNos, "size", 1, nos.length);
        bufOpNos = expande(geoNos, "opacidade", 1, nos.length);
        bufPosArestas = expande(geoArestas, "position", 3, arestas.length * 6);
        bufCorArestas = expande(geoArestas, "color", 3, arestas.length * 6);
        bufPosPulsos = expande(geoPulsos, "position", 3, pulsos.length * 3);
        bufCorPulsos = expande(geoPulsos, "cor", 3, pulsos.length * 3);
        bufSizePulsos = expande(geoPulsos, "size", 1, pulsos.length);
        bufOpPulsos = expande(geoPulsos, "opacidade", 1, pulsos.length);
    }

    function preencherBuffers() {
        var i, j, k, no, cor, base;

        // Nós
        for (i = 0; i < nos.length; i++) {
            no = nos[i];
            cor = (no.grauNorm > 0.6)
                ? corInterp(C_MEIO, C_NUCLEO, (no.grauNorm - 0.6) / 0.4)
                : corInterp(C_COROA, C_MEIO, no.grauNorm / 0.6);
            bufCorNos.array[i * 3] = cor[0];
            bufCorNos.array[i * 3 + 1] = cor[1];
            bufCorNos.array[i * 3 + 2] = cor[2];
            bufSizeNos.array[i] = 2.2 + no.grauNorm * 5.5;
            bufOpNos.array[i] = 0.9;
        }
        geoNos.setDrawRange(0, nos.length);
        bufCorNos.needsUpdate = true;
        bufSizeNos.needsUpdate = true;
        bufOpNos.needsUpdate = true;

        // Arestas (degradê ciano → roxo)
        for (j = 0; j < arestas.length; j++) {
            base = j * 6;
            bufCorArestas.array[base] = C_ARESTA_A[0];
            bufCorArestas.array[base + 1] = C_ARESTA_A[1];
            bufCorArestas.array[base + 2] = C_ARESTA_A[2];
            bufCorArestas.array[base + 3] = C_ARESTA_B[0];
            bufCorArestas.array[base + 4] = C_ARESTA_B[1];
            bufCorArestas.array[base + 5] = C_ARESTA_B[2];
        }
        geoArestas.setDrawRange(0, arestas.length * 2);
        bufCorArestas.needsUpdate = true;

        // Pulsos
        for (k = 0; k < pulsos.length; k++) {
            bufCorPulsos.array[k * 3] = C_PULSO[0];
            bufCorPulsos.array[k * 3 + 1] = C_PULSO[1];
            bufCorPulsos.array[k * 3 + 2] = C_PULSO[2];
            bufSizePulsos.array[k] = 5.8;
            bufOpPulsos.array[k] = 0.62;
        }
        geoPulsos.setDrawRange(0, pulsos.length);
        bufCorPulsos.needsUpdate = true;
        bufSizePulsos.needsUpdate = true;
        bufOpPulsos.needsUpdate = true;
    }
    // ── Loop de animação ────────────────────────────────────
    function animar() {
        requestAnimationFrame(animar);
        var agora = performance.now();
        if (pausado || !visivel) { ultimoFrame = agora; return; }
        var dt = Math.min(0.05, (agora - (ultimoFrame || agora)) / 1000);
        ultimoFrame = agora;
        var tempo = agora / 1000;
        quadro = (quadro + 1) % 2;
        nivelAudio += (nivelAudioAlvo - nivelAudio) * 0.16;
        intensidadeEstado += (intensidadeEstadoAlvo - intensidadeEstado) * 0.08;
        velocidadeEstado += (velocidadeEstadoAlvo - velocidadeEstado) * 0.06;
        amplitudeEstado += (amplitudeEstadoAlvo - amplitudeEstado) * 0.08;
        var intensidadeIntermitente = atividadeAtual === "autorizacao"
            ? 0.58 + 0.42 * (0.5 + 0.5 * Math.sin(tempo * 3.2))
            : 1;
        for (var c = 0; c < 3; c++) {
            corEstado[c] += (corEstadoAlvo[c] - corEstado[c]) * 0.08;
        }

        // Cérebro "respirando" + rotação lenta
        var pulso = 1 + amplitudeEstado * intensidadeIntermitente * Math.sin(tempo * 1.5 * velocidadeEstado);
        grupoRaiz.scale.setScalar(pulso * escalaVisual * (1 + nivelAudio * 0.16));
        if (matNos) {
            var misturaEstado = intensidadeEstado * 0.84 * intensidadeIntermitente;
            matNos.color.setRGB(
                1 + (corEstado[0] - 1) * misturaEstado,
                1 + (corEstado[1] - 1) * misturaEstado,
                1 + (corEstado[2] - 1) * misturaEstado
            );
            matNos.size = (isMobile ? 13 : 16) * (1 + nivelAudio * 0.6 + intensidadeEstado * 0.08);
            matNos.opacity = 0.58 + nivelAudio * 0.10 + intensidadeEstado * 0.04;
        }
        if (matPulsos) {
            matPulsos.uniforms.uAudioLevel.value = nivelAudio;
            matPulsos.uniforms.uEstadoCor.value.setRGB(corEstado[0], corEstado[1], corEstado[2]);
            matPulsos.uniforms.uEstadoIntensidade.value = intensidadeEstado;
        }
        if (matArestas) {
            var misturaArestas = intensidadeEstado * 0.72 * intensidadeIntermitente;
            matArestas.color.setRGB(
                1 + (corEstado[0] - 1) * misturaArestas,
                1 + (corEstado[1] - 1) * misturaArestas,
                1 + (corEstado[2] - 1) * misturaArestas
            );
            matArestas.opacity = (isMobile ? 0.22 : 0.30) * (1 + nivelAudio * 0.7 + intensidadeEstado * 0.12);
        }
        grupoRaiz.rotation.y += dt * 0.06;

        // Movimento dos nós (transição suave entre atualizações)
        for (var i = 0; i < nos.length; i++) {
            var no = nos[i];
            no.pos.lerp(no.alvo, 0.05);
            bufPosNos.array[i * 3] = no.pos.x;
            bufPosNos.array[i * 3 + 1] = no.pos.y;
            bufPosNos.array[i * 3 + 2] = no.pos.z;
        }
        bufPosNos.needsUpdate = true;

        // Sinapses seguem os nós (no mobile, alterna frames p/ economizar)
        if (quadro === 0 || !isMobile) {
            for (var j = 0; j < arestas.length; j++) {
                var e = arestas[j];
                var base = j * 6;
                bufPosArestas.array[base] = e.na.pos.x;
                bufPosArestas.array[base + 1] = e.na.pos.y;
                bufPosArestas.array[base + 2] = e.na.pos.z;
                bufPosArestas.array[base + 3] = e.nb.pos.x;
                bufPosArestas.array[base + 4] = e.nb.pos.y;
                bufPosArestas.array[base + 5] = e.nb.pos.z;
            }
            bufPosArestas.needsUpdate = true;
        }

        // Pulsos de luz viajando
        var fatorEstado = 1 + (velocidadeEstado - 1) * (isMobile ? 0.4 : 1);
        for (var k = 0; k < pulsos.length; k++) {
            var p = pulsos[k];
            p.t += p.vel * dt * fatorEstado * (1 + nivelAudio * 0.85);
            if (p.t >= 1) p.t -= 1;
            var na = p.aresta.na.pos, nb = p.aresta.nb.pos;
            bufPosPulsos.array[k * 3] = na.x + (nb.x - na.x) * p.t;
            bufPosPulsos.array[k * 3 + 1] = na.y + (nb.y - na.y) * p.t;
            bufPosPulsos.array[k * 3 + 2] = na.z + (nb.z - na.z) * p.t;
        }
        bufPosPulsos.needsUpdate = true;

        renderer.render(cena, camera);
    }

    // ── Visibilidade (ligada à rota Início) ─────────────────
    function setVisivel(v) {
        visivel = !!v;
        console.log("[Cérebro Vivo] visivel=" + !!v);
        if (visivel) {
            container.classList.add("ativo");
            if (!iniciado) carregarThree(iniciarReal);
        } else {
            container.classList.remove("ativo");
        }
    }

    function setAudioLevel(nivel) {
        var valor = Number(nivel);
        // A resposta visual ao áudio é suave; o sinal bruto deixava o grafo forte demais na voz.
        nivelAudioAlvo = isFinite(valor) ? Math.max(0, Math.min(1, valor)) * 0.3 : 0;
    }

    api.init = function () {
        if (!iniciado && visivel) carregarThree(iniciarReal);
    };
    api.setVisivel = setVisivel;
    api.setAudioLevel = setAudioLevel;
    window.CerebroVivo = api;
})();
