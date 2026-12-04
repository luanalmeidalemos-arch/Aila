# agents

## Propósito
Agentes especializados, registry e prompts de sistema.

## O que entra aqui
- Código de agentes (ex: *_agent.py)
- Registry de agentes
- Prompts de sistema dos agentes

## O que NÃO entra aqui
- Conhecimento pessoal ou notas do usuário
- Dados de configuração sensíveis (.env)

## Regras de salvamento e edição
- Um arquivo por agente, nome claro terminando em _agent.py
- Todo agente novo deve ser registrado no registry para ficar delegável
- Ao mudar prompt de um agente, atualizar também a documentação de capacidades