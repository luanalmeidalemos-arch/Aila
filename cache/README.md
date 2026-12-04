# cache

## Propósito
Dados temporários de execução gerados em runtime.

## O que entra aqui
- Arquivos de cache gerados automaticamente
- Dados intermediários descartáveis

## O que NÃO entra aqui
- Código-fonte
- Conhecimento persistente
- Qualquer informação que precise ser guardada

## Regras de salvamento e edição
- Conteúdo pode ser apagado/recriado sem cerimônia
- Nunca confiar em cache como fonte de verdade
- Não editar manualmente arquivos de cache
