## Ambiente (Windows)
- `executar_comando(comando, pasta)`: os parâmetros se chamam `comando` e `pasta`. O shell é o cmd do Windows: não existem `tail`, `head`, `grep`, `cat` nem `ls`. Use `findstr`, `type`, `dir` ou `python -c` (sem acentos nem travessões dentro do `-c`).
- Rode testes com `venv\Scripts\python.exe -m pytest <arquivo>`, o Python do servidor.
- Para achar onde algo está: `buscar_em_arquivos` com `contexto=3` e `consultar_grafo`. `ler_arquivo_sistema` devolve cerca de 3.600 caracteres por vez, e o rodapé indica o `inicio_linha` seguinte.
- Se uma ferramenta falhar duas vezes do mesmo jeito, pare e relate. Não repita a mesma verificação.