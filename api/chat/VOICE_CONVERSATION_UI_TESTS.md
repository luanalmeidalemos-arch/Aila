# Verificações do chat de voz com conversas

O projeto não inclui executor de testes de navegador/DOM. Os testes abaixo precisam ser feitos manualmente com a API ativa, token válido e microfone disponível. Use conversas de desenvolvimento.

1. Enviar texto, gravar uma fala manual, voltar ao chat e confirmar que transcrição e resposta aparecem na mesma conversa e na ordem correta.
2. Enviar texto, ligar a escuta contínua, falar e confirmar que a resposta e a transcrição aparecem no mesmo histórico.
3. Iniciar por gravação manual e depois enviar texto; repetir iniciando pela escuta contínua e depois enviar texto.
4. Abrir uma conversa antiga, usar os dois modos de voz e confirmar que o ID não muda.
5. Com nenhuma conversa selecionada, iniciar cada modo de voz; confirmar criação explícita pela API e seleção do ID retornado.
6. Inspecionar a requisição HTTP manual (`X-Conversation-ID`) e a URL WebSocket (`conversation_id`); conferir o evento inicial `conversation`.
7. Simular resposta com ID diferente e confirmar que não altera o histórico visível.
8. Desconectar o WebSocket e observar as tentativas limitadas de reconexão usando o mesmo ID; depois selecionar outra conversa durante a reconexão e confirmar que a sessão passa a usar o ID novo.
9. Durante gravação, processamento e reprodução, tentar selecionar, criar, renomear ou excluir uma conversa; os controles devem aguardar até ser seguro.
10. Durante uma fala, trocar de conversa quando a escuta contínua estiver ociosa; confirmar que a conexão anterior fecha, eventos atrasados são descartados e a nova sessão confirma o novo ID.
11. Cancelar gravação, interromper fala e simular falha de TTS; confirmar que áudio, estado e controles são recuperados e que mensagens não duplicam.
12. Testar ID apagado/arquivado, autenticação inválida, falha de rede, falha ao recuperar histórico e bloqueio de autoplay; confirmar mensagem de erro e possibilidade de selecionar/criar conversa.
13. Confirmar que o texto da resposta de voz continua oculto no painel de voz quando `MOSTRAR_TEXTO_RESPOSTA_VOZ` está desativado, mas permanece no histórico do chat.

Verificações automatizadas executadas: `node --check api/chat/script.js` e `node --check api/chat/wake-mode.js` (sintaxe válida); `python -m pytest tests/test_conversation_api.py tests/test_voice_streaming.py -q` (22 passaram); `git diff --check` (sem erros de whitespace). Os testes de API exercitam os contratos de ID HTTP/SSE do backend; não substituem os testes manuais da interface e do microfone.
