# Verificações manuais da interface de conversas

O projeto não possui infraestrutura de testes automatizados de frontend. Não foi adicionada dependência de navegador ou DOM. Use um banco de conversas de desenvolvimento e autenticação válida para estes cenários:

1. Abrir a página e confirmar que a lista carrega da mais recente para a mais antiga; testar também falha de rede e token inválido.
2. Criar uma conversa, enviar uma mensagem e confirmar que a conversa anterior continua na lista.
3. Criar duas conversas e trocar entre elas; confirmar que cada histórico e cada resposta permanecem na conversa correta.
4. Abrir uma conversa com mais de 100 mensagens e confirmar que o histórico completo aparece em ordem.
5. Atualizar a página e confirmar que a conversa selecionada é restaurada; remover no servidor a conversa salva e confirmar que a interface escolhe uma conversa válida ou mostra o início vazio.
6. Durante uma resposta em streaming, confirmar que seleção, criação, renomeação e exclusão ficam indisponíveis; conferir que o evento SSE `conversation` não aparece como texto.
7. Renomear e excluir conversas; cancelar o diálogo de exclusão e confirmar que não há alteração. Repetir exclusão na conversa selecionada.
8. Repetir os cenários de seleção e uso da lista em viewport móvel, incluindo a rolagem independente da lista.

Verificação automatizada executada nesta etapa: `node --check api/chat/script.js` (sintaxe válida).
