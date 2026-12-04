Status: PRONTO PARA APROVAÇÃO

# Ocorrências da equipe — resumo para o Sr Luan

## O que vai existir no final
Uma página no seu navegador (http://127.0.0.1:5000) onde você escolhe a data do
fato, escolhe quem registrou (Ana, Bruno, Carla ou Diego) e escreve a descrição.
Ao clicar em Registrar, a ocorrência entra numa lista, com a mais recente no topo.
As ocorrências ficam guardadas num arquivo de banco no seu PC — fechar o
navegador não apaga nada.

## Etapas
1. Criar o projeto, o banco e a lista da equipe (Ana, Bruno, Carla, Diego).
2. Fazer o servidor aceitar e guardar uma ocorrência nova.
3. Fazer o servidor devolver a lista, da mais recente para a mais antiga.
4. Desenhar a página: formulário e área da lista, no seu padrão visual.
5. Ligar a página ao servidor: o select com os nomes, o botão Registrar e a lista.

## Decisões que dependem de você
1. **Data.** O pedido tinha "data" só. Travei como a **data do fato**, digitada
   por você (o campo vem com hoje já preenchido), e o sistema guarda à parte o
   momento em que o registro foi feito, mostrado como "registrado em 25/11/2026
   21:40". Se você quis dizer "carimbo automático do servidor e nada digitado",
   me diga: muda um campo e uma validação.
2. **Quantidade de texto da descrição:** mínimo 10, máximo 1000 caracteres,
   com quebra de linha permitida (até 10 linhas de ~100 caracteres).
3. **Ordem e filtro:** mais recente no topo, sem nenhum filtro ou busca nesta
   versão.
4. **Visual:** reaproveitei a cara do projeto de escala — fundo `#0F1419`,
   cards `#171D24`, botão âmbar `#D9A441`, texto `#EDEFF2`; fontes Inter e
   IBM Plex Mono.
5. **Pasta nova:** `C:\Users\Black\Documents\LUAN\Projetos\ocorrencias-equipe`,
   sem tocar em nenhum projeto que já existe.

## Riscos
- Não tem login: qualquer pessoa no seu PC pode registrar no nome de outra.
- É só registrar e listar: erro de digitação (data ou nome errado) não pode ser
  corrigido pela tela nesta versão.

## Como você vai saber que ficou pronto
Você abre a página, escolhe Bruno, deixa a data de hoje, escreve duas linhas,
clica em Registrar: a ocorrência aparece no topo em dd/mm/aaaa, com as duas
linhas, o contador sobe e, ao recarregar o navegador, ela continua lá.
