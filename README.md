<<<<<<< HEAD
# AILA — Assistente de Inteligência Local Adaptativa

> Uma IA pessoal estilo JARVIS que roda em qualquer máquina — sem GPU, sem hardware caro — usando o poder da nuvem para processar e sua máquina local para agir.

---

## O problema que este projeto resolve

A maioria das soluções de IA pessoal exige hardware caro: GPUs potentes, muita RAM, SSDs rápidos. Isso coloca esse tipo de tecnologia fora do alcance de quem tem um PC básico ou intermediário.

A AILA nasceu de uma limitação real e se tornou uma arquitetura inteligente:

> **E se a IA ficasse na nuvem — rápida, poderosa e gratuita — mas ainda assim conseguisse ver, aprender e agir no seu computador pessoal?**

Esse projeto é a resposta.

---

## Como funciona a arquitetura

A AILA separa duas responsabilidades:

### O que fica na nuvem (processamento pesado)
- **Modelo de linguagem** — Groq API (LLaMA, Gemini, DeepSeek) processa suas mensagens em milissegundos, sem custo para seu hardware
- **Transcrição de voz** — Whisper via Groq converte sua fala em texto com precisão em português
- **Raciocínio e memória** — toda a inteligência da AILA roda nos servidores da Groq/OpenRouter

### O que fica local (ações no seu PC)
- **Interface** — Open WebUI roda via Docker, leve e acessível pelo navegador
- **Memória pessoal** — suas notas do Obsidian ficam no seu PC, nunca saem dele
- **Voz** — Edge TTS gera áudio localmente, offline, sem custo
- **Ações locais** — scripts Python que monitoram, sincronizam e executam tarefas no seu computador

```
                    NUVEM
         ┌─────────────────────────────┐
         │  Groq API — LLM + Whisper   │
         │  OpenRouter — modelos livres│
         └──────────────┬──────────────┘
                        │ API calls
         ┌──────────────▼──────────────┐
         │         SEU PC              │
         │                             │
         │  Open WebUI (Docker)        │
         │  ├── Interface de chat      │
         │  └── Base de conhecimento   │
         │                             │
         │  Serviços locais (Python)   │
         │  ├── Watchdog Obsidian      │
         │  ├── Servidor TTS           │
         │  └── Servidor HTTP          │
         │                             │
         │  Obsidian (segundo cérebro) │
         │  └── Suas notas .md         │
         └─────────────────────────────┘
```

---

## Como a memória funciona

Um dos maiores desafios de uma IA pessoal é a memória persistente — fazer ela lembrar de você entre conversas, aprender com o tempo e nunca esquecer o que foi dito.

A AILA resolve isso com três camadas:

### Camada 1 — Memória de conversa
Durante cada conversa, a AILA registra automaticamente:
- Pessoas mencionadas e informações sobre elas
- Seus hábitos, preferências e rotinas
- Projetos ativos e atualizações
- Curiosidades e tópicos de interesse
- Datas e compromissos importantes

### Camada 2 — Obsidian como segundo cérebro
Todas as memórias são estruturadas em notas Markdown no Obsidian:
```
segundo_cerebro/
├── CONHECIMENTO-IA/
│   ├── Pessoas/          → quem você conhece
│   ├── Sobre Mim/        → seus hábitos e preferências
│   ├── Projetos/         → o que você está construindo
│   ├── Curiosidades/     → o que te interessa
│   └── Registros/        → resumos de conversas
├── INPUT/                → conhecimento que você adiciona
├── RECURSOS/             → referências e links úteis
└── REGISTROS/            → histórico de interações
```

### Camada 3 — Sincronização automática
Um script Python com watchdog monitora sua vault do Obsidian em tempo real. Qualquer nota criada ou editada é automaticamente enviada para as coleções do Open WebUI.

```
Você edita uma nota no Obsidian
           ↓
Watchdog detecta a mudança (< 2 segundos)
           ↓
Script envia para a coleção do Open WebUI
           ↓
AILA lê o conteúdo no próximo chat
           ↓
Ela já sabe — sem você precisar fazer nada
```

---

## Por que não integrar Obsidian diretamente ao Open WebUI?

O Open WebUI roda dentro do Docker — um container isolado do sistema operacional. Ele não enxerga os arquivos do seu PC diretamente.

Para resolver isso, a AILA usa o Obsidian Local REST API — um plugin que cria uma API local na porta 27123. Os scripts Python (que rodam fora do Docker) se comunicam com essa API para ler e escrever notas, e sincronizam com o Open WebUI via sua própria API.

```
Open WebUI (Docker) ←→ Scripts Python ←→ Obsidian Local API ←→ Suas notas
```

---

## Requisitos mínimos

Este projeto foi construído e testado em uma máquina sem GPU dedicada. Funciona em:

- Qualquer PC com Windows 10/11
- 8GB de RAM ou mais
- Conexão com internet (para APIs na nuvem)
- Docker Desktop instalado
- Python 3.11+

Não é necessário GPU dedicada, placa NVIDIA/AMD, hardware caro ou servidor próprio.

---

## Stack completa

| Componente | Tecnologia | Onde roda |
|---|---|---|
| Interface | Open WebUI (Docker) | Local |
| Modelo LLM | Groq API / OpenRouter | Nuvem |
| STT (voz → texto) | Whisper via Groq | Nuvem |
| TTS (texto → voz) | Edge TTS pt-BR-FranciscaNeural | Local |
| Memória | Obsidian + coleções Open WebUI | Local |
| Sincronização | Python Watchdog | Local |
| API do Obsidian | Local REST API plugin | Local |
| Grafo de notas | D3.js + Obsidian API | Local |

---

## Instalação

### Pré-requisitos
- Python 3.11+
- Docker Desktop
- Obsidian com plugin Local REST API ativo na porta 27123
- Conta gratuita no Groq (console.groq.com) ou OpenRouter (openrouter.ai)

### 1. Clone o repositório
```bash
git clone https://github.com/seu-usuario/aila.git
cd aila
```

### 2. Crie o ambiente virtual
```bash
python -m venv venv
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac
```

### 3. Instale as dependências
```bash
pip install -r requirements.txt
```

### 4. Configure o ambiente
```bash
cp .env.example .env
# Edite o .env com suas chaves e caminhos
```

### 5. Inicie o Open WebUI
```bash
docker run -d -p 3000:8080 \
  --add-host=host.docker.internal:host-gateway \
  -v open-webui:/app/backend/data \
  --name open-webui \
  --restart always \
  ghcr.io/open-webui/open-webui:main
```

### 6. Inicie os serviços da AILA
```bash
python main.py
```

### 7. Acesse
- AILA: http://localhost:3000
- Interface customizada: http://localhost:8000

---

## Serviços

| Serviço | Porta | Função |
|---|---|---|
| Open WebUI | 3000 | Interface principal da AILA |
| TTS Server | 5050 | Voz feminina brasileira |
| HTTP Server | 8000 | Interface customizada |
| Obsidian API | 27123 | Leitura e escrita de notas |

---

## Próximos passos

- [ ] Interface visual customizada estilo JARVIS
- [ ] Grafo interativo do Obsidian integrado à interface
- [ ] Ferramenta de memória autônoma com escrita direta no Obsidian
- [ ] Automação residencial via Home Assistant
- [ ] Agentes autônomos para tarefas complexas
- [ ] Visão computacional via câmera

---

## Sobre o projeto

Este projeto nasceu de uma limitação de hardware e se tornou uma filosofia: democratizar o acesso a assistentes de IA pessoais poderosos, sem depender de equipamentos caros.

Qualquer pessoa com um PC básico e conexão à internet pode ter uma IA que a conhece, aprende com ela e age no seu computador — com privacidade, controle total e custo zero.

---

## Autor

**Luan De Almeida Lemos** (Black)
Desenvolvedor · Rio de Janeiro, Brasil

[GitHub](https://github.com/luanalmeidalemos-arch) · [LinkedIn](https://linkedin.com/in/devluanlemos/)
=======
# Aila
Uma inteligência Artificial, em teste para se tornar local futuramente, no momento está sendo adaptada para uma maquina menos potente para evolução de estudo e pesquisas.
>>>>>>> 8e5cbe4cfde76038f8df94d7dbbd79ca67e37bfb
