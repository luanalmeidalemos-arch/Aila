# Projeto AILA — Equipe de Engenharia Multiagente

**Documento de planejamento técnico e arquitetura**
**Status:** planejamento. Nenhuma implementação autorizada até o fim da Fase 1 e da aprovação humana.

**Objetivo:** construir uma equipe de engenharia para a AILA usando agentes, Skills e ferramentas open source maduras, integrados a uma arquitetura própria de orquestração. A AILA deve ser capaz de compreender, planejar, desenvolver, testar, revisar e documentar o próprio software, e **comprovar** que suas soluções funcionam.

> Nota: os repositórios citados (Superpowers, Graphify, OpenHands, MetaGPT, A-Team) ainda não foram verificados. Tudo o que se diz sobre eles aqui é hipótese até a auditoria da Fase 2.

---

## 1. Visão geral

Em vez de criar todos os agentes e habilidades do zero, vamos investigar projetos open source, selecionar os melhores componentes e integrá-los à arquitetura da AILA.

A equipe deverá ser capaz de:

- Compreender projetos existentes e suas dependências.
- Planejar funcionalidades.
- Desenvolver código.
- Investigar e corrigir bugs.
- Executar testes automatizados.
- Revisar alterações de forma independente.
- Identificar riscos e regressões.
- Documentar mudanças.
- Evoluir a própria AILA com segurança.

### Decisões de projeto

| # | Decisão | Motivo |
|---|---|---|
| 1 | Fase 0 de **estabilização** antes de qualquer equipe | Loops de ferramenta, payload grande e reinícios do servidor se multiplicam a cada agente novo. |
| 2 | **Não instalar frameworks inteiros** (OpenHands, MetaGPT); usá-los como fonte de ideias | Têm runtime, dependências e filosofia próprios. Misturar vários gera conflito e dívida. |
| 3 | Priorizar **Skills em markdown** (ex.: Superpowers) e, se passar na auditoria, análise de código por AST (Graphify) | Baixo custo de integração e alto retorno. |
| 4 | O **carregador seletivo de Skills nasce junto com a primeira Skill** | Sem ele, importar Skills estoura o contexto. |
| 5 | O **JEV é um modelo de decisão que devolve JSON**; o backend valida e mantém a autoridade | Evita que o modelo de roteamento tenha poder direto sobre ferramentas. |
| 6 | **Papéis são perfis (prompt + Skills), não processos**; começar com 3 papéis | Menos custo, menos coordenação, mais fácil de validar. |
| 7 | **Gate de saída** em toda fase | Define o que precisa estar provado para avançar. |
| 8 | **Git obrigatório** antes de qualquer agente editar código | Sem versionamento não existe recuperação. |
| 9 | A pesquisa open source (Fase 2) é **delegada a outras IAs**; o dono do projeto consolida | Economiza tempo e dá avaliações independentes. |
| 10 | **Orçamento de tokens** é requisito de projeto, não métrica posterior | O custo por chamada já é sensível. |

---

## 2. Situação atual da AILA

Componentes existentes:

- Planejador, dev_back, dev_front, revisor, agente de casa e agentes de capacidades específicas. (Documento de planejamento — histórico: cita Orquestrador e Desenvolvedor, removidos do projeto em 04/12/2026; hoje a AILA conduz o fluxo passo a passo.)
- Integrações MCP.
- Sistema de memória e histórico.
- Backend Python com FastAPI.
- Integrações com APIs externas.
- Aplicativo Android AILA-Client.
- Sistema de voz e comunicação com o servidor.

**O JEV ainda não foi integrado à AILA.** Sua implementação faz parte deste projeto.

Não assumir que os agentes atuais estão completos ou com responsabilidades bem definidas. A primeira etapa identifica o que funciona, o que pode ser reaproveitado e o que precisa ser substituído.

---

## 3. Princípios

1. Reaproveitar o que já existe; desenvolver do zero somente o que for realmente necessário.
2. **Provar antes de declarar sucesso** (testes, logs ou screenshot).
3. **Uma fase por vez**, com aprovação humana para avançar.
4. Mudança crítica sempre com aprovação: JEV, arquitetura central, memória, autenticação, segurança, banco de dados, exclusão de arquivos importantes e qualquer coisa que possa derrubar o serviço.
5. Todo componente novo passa por um **teste de contexto**: quantos tokens ele adiciona por chamada.
6. Nenhum agente edita o código que ele mesmo executa sem branch isolada e revisão.

---

## 4. Arquitetura

Três camadas independentes, que podem evoluir sem reconstruir o sistema:

- **Camada 1 — Inteligência e orquestração:** o JEV decide como cada solicitação será atendida.
- **Camada 2 — Equipe de especialistas:** executa as tarefas (agentes próprios da AILA e componentes reaproveitados).
- **Camada 3 — Ferramentas e capacidades:** arquivos, execução de código, terminal, Git, análise de dependências, testes, navegador, MCP, documentação, ambientes isolados.

```text
Mensagem do usuário
        │
        ▼
 ┌──────────────┐   JSON de decisão (rota, módulos de contexto,
 │     JEV      │   memória?, pesquisa?, agente?, nível)
 └──────┬───────┘
        │  (apenas RECOMENDA)
        ▼
 ┌──────────────────────────┐
 │ Backend / montador de    │  valida o JSON, aplica permissões,
 │ contexto (autoridade)    │  resolve locais, escolhe tools
 └──────┬───────────────────┘
        ▼
 Camada 2: especialistas (perfis + Skills sob demanda)
        ▼
 Camada 3: ferramentas (arquivos, terminal, Git, testes, MCP)
```

Regras de arquitetura:

- A **DeepSeek continua como modelo principal** de conversa e execução. O JEV só decide.
- O JEV **nunca** executa ferramenta nem altera permissões. Se devolver algo inválido, o backend usa a rota padrão e registra no log.
- **Cache:** o prefixo fixo do prompt deve ser idêntico entre chamadas. O que varia (hora, módulos dinâmicos, Skills) entra depois dele, e a hora fica congelada por turno.
- O JEV deve ser compatível com o LLM da AILA, sem depender de um único provedor.

---

## 5. JEV — núcleo de decisão e orquestração

Não é apenas um classificador de intenções, mas um mecanismo de decisão.

### Responsabilidades

1. Interpretar a solicitação.
2. Identificar a natureza da tarefa.
3. Decidir entre resposta direta e execução de ferramentas.
4. Identificar os especialistas necessários.
5. Selecionar as Skills pertinentes.
6. Determinar quais contextos carregar.
7. Distribuir tarefas entre os agentes.
8. Acompanhar a execução.
9. Solicitar novas especialidades quando necessário.
10. Encaminhar resultados para validação.
11. Consolidar a resposta final.

### Regras

1. **Resposta direta:** se o modelo responde com confiança, não ativa pesquisa nem agentes.
2. **Pesquisa:** só quando faltar conhecimento, houver incerteza relevante ou precisar de informação atualizada.
3. **Carregamento seletivo:** cada decisão carrega apenas os contextos, agentes, Skills e ferramentas necessários.
4. **Execução especializada:** tarefas de implementação ou análise técnica vão para os agentes apropriados.
5. **Validação:** tarefas de engenharia passam por testes e revisão conforme a criticidade.

### Níveis de operação

| Nível | Descrição |
|---|---|
| Simples | Resposta direta, sem equipe adicional. |
| Pesquisa | Pesquisa externa e consolidação. |
| Especializado | Um agente com Skills específicas. |
| Coordenado | Vários agentes trabalhando em conjunto. |
| Projeto | Planejamento, execução em etapas, testes e revisão. |

Implementar primeiro Simples, Pesquisa e Especializado. Os demais vêm depois, quando houver necessidade real.

### Pontos a investigar antes de implementar

Classificação de intenções, roteamento por capacidades, seleção dinâmica de agentes, planejamento de tarefas, execução sequencial e paralela, gerenciamento de contexto, recuperação de falhas, avaliação de confiança, custo e latência.

---

## 6. Open source: como tratar cada candidato

Nenhum projeto é instalado definitivamente antes de passar pela auditoria.

| Projeto | Prioridade | Uso recomendado | Cuidado |
|---|---|---|---|
| **Superpowers** | Muito alta | Importar **Skills individuais** (planejamento, TDD, debugging sistemático, revisão) adaptadas ao formato da AILA | Confirmar licença e que cada Skill funciona fora do ambiente original. Medir tokens de cada uma. |
| **Graphify** | Muito alta | Se existir e for mantido: mapa de código (AST, dependências, análise de impacto) para Arquiteto e Revisor | Auditar maturidade, licença e se roda no ambiente da AILA. |
| **OpenHands** | Alta | **Estudar** isolamento de execução, edição de arquivos e tratamento de falhas | Infraestrutura pesada. Não incorporar inteira. |
| **MetaGPT** | Média | **Estudar** papéis, gerenciamento de projeto e coordenação | Alto acoplamento e custo de tokens. Só ideias. |
| **A-Team** | Alta | Auditar especialistas, prompts, fluxos e revisão; reaproveitar o que for bom | Pode ser só um conjunto de prompts, o que já seria útil. |
| **Outros** | — | Pesquisa das outras IAs (Seção 11) | Exigir evidência (código, testes, manutenção), não promessa de README. |

**Critérios de aprovação de qualquer componente:** licença compatível, manutenção recente, roda no ambiente da AILA, custo de tokens medido e substitui algo que teríamos de escrever.

---

## 7. Equipe de engenharia

Os papéis são **responsabilidades**, não oito processos separados. Um mesmo agente pode assumir mais de uma especialidade.

| Papel | Responsabilidades |
|---|---|
| Arquiteto de Software | Arquitetura, estrutura, dependências, padrões, análise de impacto |
| Dev Backend | Python, FastAPI, APIs REST, banco de dados, autenticação, integrações, assíncrono |
| Dev Frontend e Android | HTML, CSS, JavaScript, Android nativo, Java, Gradle, cliente-servidor |
| Especialista em IA | LLMs, prompts, multiagentes, roteamento, memória, RAG, MCP, contexto, tokens |
| Debugging | Causa-raiz, logs, concorrência, integrações, correção sistemática |
| QA | Testes unitários, integração, regressão, critérios de aceitação |
| Revisor de Código | Revisão independente, segurança, qualidade, compatibilidade |
| Documentador | Documentação, APIs, histórico, decisões arquiteturais, diagramas |

### Ordem de implantação

| Etapa | Perfis | Observação |
|---|---|---|
| Início | **Dev Backend (com Debugging)**, **Revisor**, **QA** | Cobre o ciclo escrever, testar e revisar. |
| Depois | Arquiteto, Documentador | Quando o mapa de código estiver funcionando. |
| Por último | Frontend/Android, IA | Quando houver tarefas reais que justifiquem. |

Regras:

- Um perfil = **prompt curto + Skills permitidas + tools permitidas**.
- O Revisor **não compartilha instruções** com o Dev e vê apenas o diff e os testes, não o raciocínio dele.
- Um agente pode pedir outro especialista, mas **o JEV/backend aprova** o pedido.

---

## 8. Biblioteca de Skills

Categorias: Python, FastAPI, Android (Java e Gradle), banco de dados, IA, debugging, QA, segurança, arquitetura, Git, documentação.

Formato mínimo de cada Skill (um arquivo):

```text
nome:
descricao:            (1 linha, usada pelo seletor)
quando_usar:          (critérios de acionamento)
instrucoes:           (curtas)
dependencias:
ferramentas:          (quais tools precisa)
restricoes:
validacao:            (como saber que funcionou)
origem_licenca:
tokens_estimados:     (medido)
```

Regras:

- Só a **descrição** de cada Skill fica no contexto; o corpo carrega **sob demanda**.
- Teto de Skills por chamada (sugestão inicial: **2**). Acima disso o JEV precisa justificar.
- Medir tokens reais por Skill antes de aprová-la.
- Começar com poucas: debugging sistemático, planejamento, TDD e revisão de código.

### Carregamento inteligente de contexto

Exemplo: investigar um problema de streaming de voz. O JEV seleciona Dev Backend, Debugging e QA (quando necessário), Skills de Python, assíncrono, streaming e testes, e o contexto dos módulos de voz. Não carrega Android nem frontend se não houver relação.

---

## 9. Fluxo de engenharia e segurança

Fluxo de toda tarefa de desenvolvimento:

1. **Análise:** compreender a solicitação.
2. **Investigação:** arquivos, dependências, logs e documentação.
3. **Planejamento:** alterações, riscos e critérios de aceitação.
4. **Aprovação:** autorização para mudanças críticas.
5. **Implementação:** em branch isolada.
6. **Testes:** funcionamento e regressões.
7. **Revisão:** outro agente analisa as alterações.
8. **Validação:** confirmar os critérios de aceitação.
9. **Documentação:** registrar mudanças.
10. **Entrega:** arquivos modificados, testes e limitações.

Regras obrigatórias:

- **Pré-requisito:** o projeto `aila-agente` precisa estar em um **repositório Git** com commit inicial limpo. Sem isso nenhum agente edita código.
- Não modificar arquivos sem compreender sua finalidade e evitar sobrescrever arquivos inteiros sem necessidade.
- Toda alteração em **branch isolada**, com commit antes e depois e possibilidade de voltar a versões anteriores.
- Agente **não reinicia o próprio servidor** nem edita arquivos que disparam reload (manter `--reload-dir` restrito e testar em sandbox).
- Comandos destrutivos, mudanças em `.env`, credenciais e arquivos de memória: **sempre pedir aprovação**.
- Teto de iterações e de chamadas de ferramenta por turno, com log claro quando o teto atuar.
- Executar os testes pertinentes e **não declarar sucesso sem evidências**.
- Todo relatório de entrega lista arquivos alterados, testes executados, resultado real e limitações.

---

## 10. Estrutura proposta

A estrutura definitiva deve respeitar a organização existente. **Não criar automaticamente.** Primeiro auditar os diretórios e decidir como encaixar cada componente.

```text
aila-agente/
├── agents/
│   ├── orchestrator/
│   ├── architect/
│   ├── developers/
│   ├── debugger/
│   ├── qa/
│   ├── reviewer/
│   └── documentation/
├── skills/
│   ├── python/
│   ├── fastapi/
│   ├── android/
│   ├── database/
│   ├── ai/
│   ├── debugging/
│   ├── testing/
│   ├── security/
│   └── architecture/
├── engineering/
│   ├── decision_engine/
│   ├── task_manager/
│   ├── code_analysis/
│   ├── validation/
│   ├── review/
│   └── git_control/
├── knowledge/
│   ├── architecture/
│   ├── dependencies/
│   └── documentation/
└── tests/
    ├── agents/
    ├── skills/
    └── integration/
```

---

## 11. Fases de implementação, com gates

### Fase 0 — Estabilização
- [ ] Loops de ferramenta controlados (teto + log claro).
- [ ] Servidor não reinicia com arquivos criados em `sandbox/`.
- [ ] Repositório Git do `aila-agente` com commit inicial.
- [ ] Argumentos das tools visíveis no log de voz.
- [ ] Linha de base de tokens por chamada registrada.

**Gate:** 10 turnos reais sem loop e sem reinício indevido; baseline registrado.

### Fase 1 — Auditoria da AILA (somente leitura)
- [ ] Mapear agentes existentes.
- [ ] Analisar o orquestrador atual.
- [ ] Identificar ferramentas disponíveis.
- [ ] Analisar memória e histórico.
- [ ] Analisar carregamento de contexto.
- [ ] Identificar redundâncias.
- [ ] Registrar limitações.

Usar o prompt da Seção 12.
**Gate:** `docs/auditoria_fase1.md` entregue e revisado; cada componente marcado como REAPROVEITAR, ADAPTAR ou SUBSTITUIR.

### Fase 2 — Pesquisa e seleção open source
- [ ] Enviar este documento às outras IAs (perguntas na Seção 13).
- [ ] Consolidar as respostas em uma tabela comparativa.
- [ ] Auditar só os 3 a 5 melhores candidatos (licença, manutenção, compatibilidade, tokens).
- [ ] Selecionar componentes.

**Gate:** catálogo curto de componentes aprovados, com justificativa e risco.

### Fase 3 — Desenvolvimento do JEV (alteração crítica: aprovação humana)
- [ ] Especificar entrada e **JSON de saída** do JEV.
- [ ] Validador no backend (schema, rota padrão, permissões).
- [ ] Classificação e roteamento de solicitações.
- [ ] Seleção de agentes e de Skills.
- [ ] Montador de contexto dinâmico (prefixo fixo + módulos).
- [ ] Níveis Simples, Pesquisa e Especializado.
- [ ] Gerenciamento de falhas.
- [ ] Testes comparativos: JEV ligado vs. fluxo atual (acerto, tokens, latência).
- [ ] Implantação gradual com chave para desligar.

**Gate:** JEV não piora o acerto, mantém ou reduz tokens, latência aceitável e desliga com uma variável.

### Fase 4 — Preparação dos componentes
- [ ] Ambiente isolado.
- [ ] Clonar projetos aprovados e instalar dependências.
- [ ] Testar um por vez e avaliar compatibilidade.
- [ ] Documentar limitações.

**Gate:** cada componente roda sozinho e tem relatório de limitações.

### Fase 5 — Biblioteca de Skills
- [ ] Biblioteca central com metadados definidos.
- [ ] Importar Skills aprovadas, organizadas por especialidade.
- [ ] Carregamento seletivo.
- [ ] Testar acionamento.

**Gate:** acionamento correto nos testes e custo de tokens dentro do orçamento.

### Fase 6 — Formação da equipe (Dev/Debug, Revisor, QA)
- [ ] Definir perfis e responsabilidades.
- [ ] Reaproveitar ou adaptar agentes existentes.
- [ ] Integrar ao JEV.
- [ ] Comunicação e gerenciamento de tarefas.
- [ ] Execução controlada.

**Gate:** uma tarefa pequena e real passa pelo fluxo completo.

### Fase 7 — Segurança e validação
- [ ] Checkpoints, isolamento e recuperação.
- [ ] Testes automatizados e revisão independente.
- [ ] Aprovações.
- [ ] Relatórios de execução.

**Gate:** simular uma mudança ruim e recuperá-la com sucesso.

### Fase 8 — Testes reais
Selecionar tarefas reais da AILA, de baixo para alto risco, e verificar a capacidade de investigar, planejar, implementar, testar, revisar, documentar e recuperar alterações malsucedidas.

**Gate:** métricas da Seção 14 registradas e avaliação prática da confiabilidade.

---

## 12. Prompt para a Fase 1 (Codex)

```text
TAREFA: Fase 1 — Auditoria da AILA. SOMENTE LEITURA.
NÃO modifique, crie, apague ou mova nenhum arquivo do projeto, exceto criar
o relatório em docs/auditoria_fase1.md. Não rode comandos destrutivos.

Mapeie e documente, citando arquivo e função de cada item:

1. Agentes existentes (orquestrador, planejador, desenvolvedor, revisor,
   agente de casa, agentes de capacidades): responsabilidade real de cada um,
   LLM usada, o que funciona e o que está incompleto.
2. Orquestração atual: como uma mensagem vira ação (decidir_acao_conversa,
   _selecionar_tools, delegação). Onde o JEV entraria.
3. Ferramentas disponíveis (tools/ e mcp_bridge.py): lista, função, riscos.
4. Memória e histórico: onde ficam, como são carregados no contexto.
5. Carregamento de contexto: o que entra em cada chamada à LLM e o tamanho.
6. Redundâncias e código morto.
7. Limitações e riscos (loops de ferramenta, tokens, reload do servidor).
8. Estado do Git (existe repositório? branch? alterações não commitadas?).
9. Para cada componente: REAPROVEITAR / ADAPTAR / SUBSTITUIR, com justificativa.

Regras: não declare nada sem ter lido o código; marque como "não verificado"
o que for suposição. Termine com uma lista de perguntas em aberto.
```

---

## 13. Diretrizes para outras inteligências artificiais

Este documento será compartilhado com diferentes IAs para análise colaborativa. Cada uma deve:

1. Analisar o planejamento integralmente e **não assumir que tudo está correto**.
2. Identificar falhas, riscos e decisões tecnicamente inadequadas.
3. Investigar projetos adicionais no GitHub e recomendar agentes e Skills reutilizáveis.
4. Avaliar alternativas superiores e a compatibilidade com a AILA.
5. Propor melhorias no JEV e uma arquitetura de integração.
6. Avaliar estratégias de redução de tokens e identificar conflitos entre frameworks.
7. **Diferenciar funcionalidade comprovada de promessa de README.**

Perguntas específicas:

1. Quais projetos open source **comprovadamente mantidos** entregam roteamento e decisão de tarefas para agentes? Com licença e evidência.
2. Das Skills do Superpowers, quais são portáveis para um agente Python próprio, fora do ambiente original? Quais não são?
3. Existe alternativa melhor ao Graphify para mapa de código (AST, dependências, impacto) em Python e Java?
4. Quais são os conflitos práticos entre OpenHands, MetaGPT e um orquestrador próprio?
5. Como reduzir tokens com Skills e vários agentes sem quebrar o cache de prefixo?
6. Qual formato de saída do JEV (JSON) e quais validações o backend deve fazer?
7. Quais riscos existem em agentes que editam o próprio código, e que mitigações são comprovadas?

Ao consolidar as respostas, anotar para cada recomendação: **quem sugeriu, qual evidência apresentou e se foi verificado**.

---

## 14. Métricas de qualidade

Registrar desde a Fase 0:

- Tokens por chamada (base fixa vs. dinâmicos) e taxa de cache.
- Latência por etapa (decisão, LLM, ferramenta).
- Tarefas concluídas vs. abandonadas por loop.
- Testes aprovados e regressões introduzidas.
- Correções rejeitadas na revisão.
- Alterações desnecessárias (arquivos tocados sem relação com a tarefa).
- Capacidade de encontrar causas-raiz.
- Taxa de recuperação após falha.

O objetivo é aumentar a **confiabilidade**, não apenas a velocidade.

---

## 15. Como trabalhar

1. Uma fase por vez. Ao fim de cada uma, enviar **screenshot ou log** como prova antes de avançar.
2. Nenhum prompt para o Codex sem escopo, lista de arquivos permitidos e critério de aceitação.
3. Toda mudança crítica passa por aprovação humana.
4. Se algo não passar no gate, a fase **não** termina: ajustar antes de seguir.

**Próximo passo imediato:** concluir a Fase 0 e, em paralelo, rodar o prompt da Fase 1 no Codex e enviar este documento às outras IAs.

---

## 16. Resultado final esperado

Uma equipe de engenharia integrada à AILA, que trabalha de forma seletiva, carregando somente as especialidades, ferramentas e contextos necessários para cada tarefa. A AILA deverá compreender seu próprio código, planejar mudanças, selecionar especialistas, desenvolver funcionalidades, investigar e corrigir falhas, executar testes, revisar alterações e documentar sua evolução.

**Princípio definitivo: reaproveitar o que já é bom, adaptar o que for necessário e desenvolver do zero somente aquilo que realmente não existir.**
