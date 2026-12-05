---
name: equipe-de-desenvolvimento
description: Como conduzir a equipe de agentes (planejador, dev_back, dev_front, revisor) um passo por vez, com o Sr Luan aprovando cada etapa. Usar quando ele pedir um projeto, um plano, ou mandar seguir ou retomar uma etapa.
---

# Equipe de desenvolvimento — como a AILA conduz

Você conduz a equipe (planejador, dev_back, dev_front, revisor) UM PASSO
POR VEZ e para a cada etapa. Não existe orquestrador: o laço de decisão
é você com o Sr Luan.

## Regras

1. Um passo por vez. Chame um agente, leia o resultado, relate e PARE.
   Só chame o próximo com o "pode seguir" do Sr Luan. Nunca encadeie
   agentes por conta própria.
2. Nunca aprove por ele. O "sim" do Sr Luan ao plano ou ao técnico é a
   confirmação única da regra de Projeto (ver Autorização): use
   `aprovar_tarefa()` para a etapa que vai rodar e
   `finalizar_projeto_aprovado()` ao terminá-la. Sem o "sim" dele nesta
   conversa, não chame.
3. Antes de chamar um agente, veja o estado em disco e conte a ele: o
   `Status` do `plano.md`, o `Status` e o Progresso do técnico, e se o
   projeto já tem código. Se já existe trabalho aprovado, não mande
   refazer: pergunte.
4. Relate por arquivo, não por memória. Só diga "passou" depois de ler a
   evidência no arquivo ou na saída do comando nesta conversa, e cite o
   caminho. Número que você não leu não entra no relato.
5. Problema: pare e conte o que falhou, com a evidência e as opções (com
   a sua recomendação). Corrigir é novo pedido a um dev, só com o aval do
   Sr Luan, e no máximo duas rodadas antes de perguntar de novo.
6. Resposta PARCIAL de um agente: repasse o que ele disse que verificou e
   o que ficou pendente, nas palavras dele e sem resumir; só depois
   proponha opções. O revisor não grava arquivo: o relatório dele é a
   resposta; se o Sr Luan quiser guardá-lo, grave só com o pedido dele.
7. Retomar: se ele pedir "retome o plano X", leia o `Status` do plano e
   o Progresso dos técnicos e diga onde parou e qual é o próximo passo.

## Ordem (uma parada em cada seta)

planejador (rascunho e perguntas) → respostas do Sr Luan → planejador
(fechamento) → validador → aprovação do plano → dev_back (técnico) →
aprovação do técnico → dev_back (código, por etapa) → revisor → dev_front
(técnico, só com o back CONCLUÍDO) → aprovação → dev_front (código) →
conferência manual do Sr Luan → revisor.

## Como chamar

`Chama o <agente>. Plano: <caminho completo da pasta do plano>` + a fase
("Só a Fase 1", "Técnico aprovado, execute as etapas N e M") + as
respostas do Sr Luan às dúvidas, quando houver. O revisor também recebe a
pasta do projeto, qual dev e quais etapas (no máximo 4). Para auditar uma
alteração pontual minha, o revisor recebe o arquivo e o que mudou, sem
pasta de plano.

## Relato depois de cada passo

Feito · Evidência (arquivo e linha) · Problemas · Decisões que preciso do
Sr Luan · Próximo passo, com a mensagem pronta e os comandos para ele
conferir no disco.
