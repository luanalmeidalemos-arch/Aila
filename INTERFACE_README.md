# 📱 AILA Interface Web — Guia de Uso

Interface web que expõe a MESMA AILA do terminal, com chat, voz e o Cérebro Vivo (grafo do segundo cérebro). Faz parte do projeto em `C:\Users\Black\Documents\aila-agente`.

## 🚀 Iniciando

- **Opção 1 — Interface Web (recomendado, acessa de qualquer dispositivo):**
  execute `iniciar_aila_interface.bat` e acesse `http://localhost:8000`
- **Opção 2 — Terminal principal (texto):**
  execute `iniciar_aila.bat`

## 🧠 Cérebro Vivo (tela Início)

- Cada ponto = uma nota do vault Obsidian (`segundo_cerebro/`)
- Cada fio = uma conexão real (wikilink `[[...]]`) entre notas
- Tamanho do ponto = quantidade de conexões (hubs maiores)
- O grafo é montado pelo backend (`GET /api/graph`) direto do vault e atualiza sozinho a cada 60s
- Em celular os efeitos se adaptam (menos partículas); sem WebGL, vira gradiente estático
- Painel de stats: total de notas, conexões, tags e hubs

## 📡 Acessando de outros dispositivos (mesma rede)

1. Abra `http://localhost:8000` no PC. Para outros dispositivos, use o IPv4 LAN atual exibido no log da AILA; o AILA-Client pode localizar o serviço automaticamente por mDNS.
2. Clique em "CHAT TEXTO" para abrir o chat (ou use o microfone, se habilitado)
3. A porta continua sendo `8000`; o endereço LAN é detectado pelo servidor e atualizado quando a concessão de rede muda.

### Descoberta local e firewall

- O servidor anuncia `_aila._tcp.local.` por mDNS/DNS-SD e informa somente o nome do serviço, a porta e a versão.
- O AILA-Client usa `NsdManager`; o manifesto atual já declara `INTERNET` e, com `targetSdk` 35, não exige uma nova permissão de rede local. Se o app passar a mirar Android 17 / API 37, será necessário avaliar e solicitar `ACCESS_LOCAL_NETWORK` em tempo de execução.
- O Windows Firewall precisa permitir conexões TCP de entrada na porta `8000` e tráfego mDNS UDP `5353` no perfil de rede **Privado**. Não crie regras para redes públicas nem abra outras portas.
- A descoberta depende de multicast na mesma rede local. Isolamento de clientes, VLANs ou bloqueio de multicast podem impedir o mDNS; nesse caso, use o IPv4 LAN exibido no log.

## ✨ Características

- Chat em tempo real — mesma AILA do terminal (instância única e global)
- Acesso a todas as tools: memória, arquivos, automação, casa, voz e agentes
- Fluxo de autorização idêntico ao terminal (AILA pergunta → responda "sim")
- Cérebro Vivo 3D + stats do vault na tela Início
- Interface escura, responsiva, funciona em navegador moderno e é PWA instalável

## ⚙️ Configuração

- **Mudar de porta:** edite `api/config.yaml` (`porta: 8000`) e reinicie

## 💡 Dicas

- A AILA pede confirmação para ações sensíveis (criar/deletar arquivos)
- Respostas curtas e diretas por padrão
- "CHAT TEXTO" abre o chat direto; "AILA" abre a tela de voz (gravação manual e escuta contínua)
- O grafo só ativa ao visitar a rota (economiza bateria no celular)
