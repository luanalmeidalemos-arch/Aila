Status: PRONTO PARA APROVAÇÃO
# Controle de empréstimo de equipamentos — para o Sr Luan

## O que vai existir no final
- Uma página só, em http://127.0.0.1:5000, com o formulário de retirada, a lista
  "Em aberto" e o "Histórico"; os dados ficam num banco na pasta do projeto e
  continuam lá ao fechar o navegador ou reiniciar a máquina.
- A hora da retirada já vem preenchida com a hora atual e você só corrige para
  mais cedo; hora no futuro é recusada. A devolução é sempre o carimbo do clique,
  sem edição.
- Quem pegou: Ana, Bruno, Carla ou Diego como sugestão, ou um nome digitado em
  "Outro nome…" — a lista não restringe.
- Equipamentos vêm de `data\equipamentos.json`, já com notebook, projetor, câmera
  e cabo HDMI; você edita o arquivo depois, sem tela de cadastro. Um equipamento
  não fica com duas pessoas: a segunda retirada é recusada com aviso dizendo com
  quem ele está.

## O que ficou fora do escopo
- Login, senha, permissão e registro de quem lançou.
- Editar ou apagar empréstimo (por isso retirada errada não se corrige pela tela).
- Cadastro de equipamento ou de pessoa pela tela; lista fechada de nomes.
- Reserva futura, fila, multa, aviso de atraso, quantidade, filtro, busca,
  exportação, e-mail, notificação, deploy, Docker, HTTPS e backup automático.
- Nenhum projeto seu existente é alterado.

## Etapas
1. **backend** — Nasce a pasta do projeto, o banco e as duas listas fixas.
2. **backend** — A API registra a retirada, aceita nome digitado e recusa hora
   futura ou equipamento já emprestado.
3. **backend** — A API entrega os em aberto e o histórico dos devolvidos.
4. **backend** — A API marca a devolução pelo número do empréstimo, com carimbo do
   servidor.
5. **frontend** — A página fica pronta no visual: formulário, "Em aberto" e
   "Histórico".
6. **frontend** — A página conversa com a API: registrar, listar e devolver.

## Decisões que dependem de você
Nenhuma pendente. As três que estavam abertas você decidiu em 26/11/2026: lista
fixa de equipamentos no arquivo, nome livre além dos quatro da equipe, e os
horários como descritos acima.

## Riscos
- Sem login, qualquer pessoa na sua máquina registra em nome de outra.
- Retirada errada não se corrige pela tela nesta versão (editar e apagar ficaram
  fora).
- Equipamento novo na lista exige editar o arquivo e reiniciar o programa.

## Como você vai saber que ficou pronto
- Escolhe notebook e Ana, vê a hora já preenchida, registra e o item aparece em
  "Em aberto"; fecha e abre o navegador e ele continua lá.
- Escolhe "Outro nome…", digita "Fernanda" e o empréstimo entra com esse nome.
- Tenta registrar com a hora de amanhã: a tela avisa e nada é gravado.
- Clica em "Devolver": o item vai para o histórico com a data e a hora do clique.
- Tenta emprestar o mesmo notebook de novo: aparece o aviso com quem está com ele.

## Onde as coisas ficam
- Projeto: C:\Users\Black\Documents\LUAN\Projetos\controle-emprestimos
- Plano completo: C:\Users\Black\Documents\aila-agente\docs\planos\controle-emprestimos\
