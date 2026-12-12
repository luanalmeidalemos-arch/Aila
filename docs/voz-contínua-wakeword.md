# Modo de voz contínuo no PC

## O que faz

Na tela **AILA**, o botão **Ligar escuta contínua** abre uma única captura no navegador. O navegador converte o áudio para PCM16 mono, 16 kHz, em blocos de 80 ms e envia os blocos à API local por WebSocket.

1. `core/wakeword/detector.py` executa o modelo local AILA/openWakeWord.
2. Após dois quadros acima do limiar, `core/stt/nemotron.py` recebe os próximos blocos e reconhece a fala em `pt-BR`.
3. Os parciais ficam visíveis enquanto você fala. O Nemotron acumula trechos finais e espera 3 s sem nova fala antes de encaminhar o texto ao agente.
4. Durante o processamento e a resposta falada, o envio do microfone é pausado. Quando a fala da AILA termina, a ação `continuar` mantém a conversa aberta; `encerrar` volta a aguardar “AILA”.
5. Na conversa ativa, a interface mostra um aviso visual após 15 s de silêncio e retorna à espera de AILA após mais 30 s. Neste primeiro estágio, esse aviso não é falado em voz alta.

O antigo botão de gravação manual do painel de voz foi removido em 11/12/2026 (código morto limpo no `api/chat/script.js`). A escuta contínua é o caminho de voz da tela **AILA**. Sair da tela AILA encerra a escuta contínua; fechar a página ou desligar o botão também libera o microfone.

## Requisitos locais

- Windows e o ambiente virtual do projeto.
- Arquivos do modelo em `models/wakeword/aila-v2/` e `models/sherpa-onnx/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11/`.
- Dependências opcionais do wake word no venv, listadas em `requirements-wakeword-test.txt`.
- A interface aberta em `http://localhost:8000` ou em uma origem HTTPS. Navegadores bloqueiam acesso ao microfone em páginas HTTP comuns servidas pelo IP da rede local.
- Token WebSocket correspondente ao token que a interface envia à API. A interface e o app AILA-Client enviam o mesmo valor de `AILA_API_TOKEN`, definido no `.env` (sem valor fixo no código desde 04/12/2026).

Se o venv ainda não tiver as dependências opcionais, instale-as nele com `.\venv\Scripts\python.exe -m pip install -r requirements-wakeword-test.txt`. O arquivo `requirements.txt` principal não é alterado por essa instalação.

O detector e o STT rodam localmente no PC. A chamada ao agente e a síntese de voz seguem os provedores já configurados pela AILA; portanto, este fluxo não torna a conversa inteira offline. O endpoint WebSocket aceita uma sessão simultânea e valida o token da API usando subprotocolos WebSocket.

## Uso

1. Inicie a API como de costume e abra `http://localhost:8000` no próprio PC.
2. Abra a tela **AILA** e clique **Ligar escuta contínua**. Conceda permissão ao microfone.
3. Aguarde a mensagem de que os modelos estão prontos. Diga “AILA”, espere a confirmação e fale a frase.
4. O texto reconhecido e a resposta aparecem no registro de voz. Se a resposta mantiver a conversa, fale novamente sem repetir “AILA”; agradecimentos/despedidas podem encerrar a conversa conforme a ação retornada pelo agente.
5. Clique **Parar escuta contínua** para desligar.

O modo mostra parciais do Nemotron no status e segue as decisões de conversa já usadas pelo cliente Android. O limiar de wake word começa em `0.45` (`WAKE_THRESHOLD` no `.env`), exige dois quadros consecutivos de 80 ms e aplica intervalo de 1,5 s.

## Limites

- A captura é feita pelo navegador e usa o microfone padrão do Windows. Se necessário, altere o dispositivo padrão do Windows/navegador antes de iniciar.
- A resposta falada usa o TTS já configurado. Se a reprodução automática for bloqueada pelo navegador, o modo apresenta um player manual e só retoma a escuta após a reprodução.
- O microfone fica aberto enquanto o botão está ativo, mas o código pausa a transmissão durante a resposta da AILA.
- Não há wake word executando enquanto a página está fechada ou o modo está desligado.
- Serviços CPU concorrentes podem aumentar o atraso entre a fala, os parciais e a resposta. O detector local usa uma thread de inferência; o Nemotron usa a configuração padrão de duas threads.

## Arquivos principais

- `core/wakeword/detector.py`: adaptador de inferência openWakeWord.
- `api/wakeword.py`: autenticação e estado da sessão WebSocket.
- `api/chat/pcm-worklet.js`: captura, downmix, reamostragem e empacotamento PCM16.
- `api/chat/wake-mode.js`: controles de interface, estados, parciais e reprodução.
- `core/stt/nemotron.py`: reconhecedor local de streaming e reinício de turno.
