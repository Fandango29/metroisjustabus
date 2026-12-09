# 3. Rastreabilidade

> Responsável: Bernardo. O enunciado pede a ligação entre requisitos, decisões de design, tarefas de implementação, verificação e artefactos de software.

## 3.1 Como a rastreabilidade é mantida

A ligação entre um requisito e o código que o cumpre não depende de um documento à parte: está nos próprios artefactos, em quatro pontos, cada um com o identificador do anterior.

| Elo | Regra | Onde se vê |
| --- | --- | --- |
| Requisito → issue | Cada requisito implementado tem uma issue no GitHub com os critérios de aceitação. O título começa pelo ID quando a issue é de um requisito (por exemplo "RF-22 e RF-23: compra de bilhete com chave de idempotência", #26) | Lista de issues |
| Issue → ramo e commits | Uma tarefa = um ramo (`feat/<n.º da issue>-<descrição>`) = um pull request. As mensagens de commit levam o número da issue (`#NN`) | `git log`, nome do ramo |
| Ramo → pull request | O pull request diz que requisitos cobre e o que foi testado, e fecha a issue com `Closes #NN` (ou `Refs #NN` quando a issue fica aberta para outra parte). O merge só se faz por pull request, com a aprovação de outro membro (ver a proteção da `main`, abaixo) | Corpo e revisões do pull request |
| Requisito → teste | Cada teste tem o ID do requisito no nome, quando há um: `test_rf22_compra_devolve_201_com_o_bilhete_emitido`. Na Web App, o ID está no `describe` do Vitest (`describe('RF-22: comprar um bilhete', …)`) | `services/*/tests/`, `services/web/src/**/*.test.js(x)`, `tests-sistema/` |
| Requisito → código | Cada endpoint tem um docstring que começa pelo ID do requisito (`"""RF-22, RF-23: o passageiro compra um bilhete…"""`), e os módulos citam os requisitos que implementam | `services/*/app/`, `services/web/src/` |

**Proteção da `main`.** O elo ramo → pull request é garantido no GitHub por um ruleset ("Proteger main", ativo) com três regras: (1) o merge na `main` só se faz por pull request, com 1 aprovação de outro membro (o autor nunca aprova o próprio pull request); (2) não há force push (`non_fast_forward`); (3) a `main` não pode ser apagada. O ruleset não exige a verificação da pipeline: o merge só se faz com a pipeline verde por regra da equipa, não por configuração. A pipeline de cada serviço só corre quando esse serviço muda, por isso a verificação obrigatória não foi ativada: os pull requests só de documentação ficariam bloqueados à espera de uma verificação que nunca corre.

Como os merges na `main` são feitos por squash, cada pull request aparece na `main` como um só commit, com o número do pull request e o da issue no título (por exemplo `2316907 RF-22, RF-23: compra de bilhete com chave de idempotência (#26) (#64)`). Os requisitos não-funcionais de operação (deploy, rollback, portabilidade) não têm testes unitários: a ligação faz-se pelos scripts e workflows, que citam o requisito no cabeçalho (`deploy/prod/bluegreen.sh`, `.github/workflows/promover-prod.yml`).

**Como a matriz foi construída.** A matriz da secção 3.2 foi montada com pesquisas no repositório, sem ler os ficheiros inteiros: a lista de issues (número, estado, título) e a de pull requests (número, título, `Closes`/`Refs`) foram exportadas do GitHub; os testes saem de `grep -E "def test_rn?f[0-9]+"` nos serviços Python e em `tests-sistema/`, e de `grep "RF-"` nos testes da Web App; o código sai de `grep "RN?F-[0-9]+"` em `services/*/app/`, `services/web/src/`, `deploy/` e `.github/workflows/`. Uma issue só aparece ligada a um requisito se o título da issue, o docstring do código ou o cabeçalho de um script a ligar a esse requisito; a ligação issue → pull request vem só do `Closes`/`Refs`. Onde nenhuma destas fontes liga um requisito, a célula tem "—" e o caso está explicado na secção 3.3.

## 3.2 Matriz requisito → issue → pull request → testes → código

Abreviaturas das pastas: **C** = `services/core/`, **B** = `services/bilhetes/`, **N** = `services/notificacoes/`, **W** = `services/web/src/`, **S** = `tests-sistema/`, `int/` = `tests/integracao/`. Na coluna dos testes, o número entre parênteses é a quantidade de funções `test_rfNN_*` (ou `test_rnfNN_*`) nos serviços Python e nos testes de sistema; os ficheiros da Web App são os que têm o ID num `describe`. "Implementado" quer dizer que há código e testes com o ID; o estado não foi confirmado a correr os testes para este relatório (os resultados da pipeline estão na parte 5).

### Consulta da rede e dos horários (Core)

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-01 Lista de linhas | — (Core: sem issue própria; feito no commit inicial do Core, `3be1b7e`); #55 (Web) | — (Core); #56 (Web) | (6) C `tests/test_core.py`, C `int/test_integracao_consultas.py`, C `int/test_integracao_esquema.py`, S `test_core.py`; W `paginas/Linhas.test.jsx` | C `app/main.py`; W `paginas/Linhas.jsx`, `api/core.js` | Implementado |
| RF-02 Paragens de uma linha, por ordem | — (Core: sem issue própria; feito no commit inicial do Core, `3be1b7e`); #55 (Web) | — (Core); #56 (Web) | (6) C `tests/test_core.py`, C `int/test_integracao_consultas.py`, S `test_core.py`; W `paginas/Linha.test.jsx` | C `app/main.py`; W `paginas/Linha.jsx` | Implementado |
| RF-03 Paragem e linhas que a servem | #9, #55 | #45, #56 | (11) C `tests/test_core.py`, `tests/test_dados.py`, `int/test_integracao_consultas.py`, S `test_core.py`; W `paginas/Paragem.test.jsx` | C `app/main.py`; W `paginas/Paragem.jsx` | Implementado |
| RF-04 Horário de uma linha para uma data | #10, #55 | #46, #56 | (23) C `tests/test_core.py`, `tests/test_dados.py`, `int/test_integracao_consultas.py`, `int/test_integracao_esquema.py`, S `test_core.py`; W `paginas/Linha.test.jsx` | C `app/main.py`, `app/repositorio.py`; W `paginas/Linha.jsx`, `componentes/Passagens.jsx` | Implementado |
| RF-05 Próximas passagens numa paragem | #11, #55 | #47, #56 | (28) C `tests/test_core.py`, `tests/test_dados.py`, `int/test_integracao_consultas.py`; W `paginas/Paragem.test.jsx` | C `app/main.py`, `app/repositorio.py`; W `paginas/Paragem.jsx` | Implementado |
| RF-06 Detalhe e estado de uma viagem | #12, #55 | #48, #56 | (16) C `tests/test_core.py`, `int/test_integracao_consultas.py`; W `paginas/Viagem.test.jsx` | C `app/main.py`, `app/repositorio.py`; W `paginas/Viagem.jsx` | Implementado |
| RF-07 Pesquisar paragens e linhas (S) | #113 | #114 | (18) C `tests/test_rf07_pesquisa.py`, `int/test_integracao_rf07_rf14.py`; W `paginas/Paragens.test.jsx`, `paginas/Linhas.test.jsx`; `services/web/e2e/publico.spec.js` | C `app/pesquisa.py`, `app/main.py`, `app/repositorio.py`; W `paginas/Linhas.jsx`, `paginas/Paragens.jsx`, `componentes/CaixaPesquisa.jsx`, `hooks/usePesquisa.js`, `api/core.js` | Implementado |
| RF-08 Horários e viagens refletem as perturbações ativas | #13 | #49 | (75) C `tests/test_rf08_perturbacoes.py`, `int/test_integracao_perturbacoes.py`, `int/test_integracao_esquema.py`; W `paginas/Linha.test.jsx`, `Paragem.test.jsx`, `Viagem.test.jsx` | C `app/repositorio.py`, `app/main.py`; W `componentes/Etiquetas.jsx` | Implementado |

### Perturbações (Core)

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-10 O staff regista uma perturbação | #14 | #50 | (37) C `tests/test_rf10_rf11_perturbacoes.py`, `tests/test_rf10_rf11_repositorio.py`, `tests/test_dados.py`, `int/test_integracao_escritas.py`, `int/test_integracao_esquema.py` | C `app/perturbacoes.py`, `app/repositorio.py`, `app/main.py` | Implementado |
| RF-11 O staff altera e encerra uma perturbação | #14 | #50 | (34) C `tests/test_rf10_rf11_perturbacoes.py`, `tests/test_rf10_rf11_repositorio.py`, `int/test_integracao_escritas.py` | C `app/perturbacoes.py`, `app/repositorio.py`, `app/main.py` | Implementado |
| RF-12 Consultar perturbações ativas e planeadas | #15, #55 | #51, #56 | (39) C `tests/test_rf12_perturbacoes.py`, `int/test_integracao_escritas.py`, `int/test_integracao_perturbacoes.py`, S `test_core.py`; W `paginas/Perturbacoes.test.jsx` | C `app/perturbacoes.py`, `app/repositorio.py`; W `paginas/Perturbacoes.jsx` | Implementado |
| RF-13 Evento `PerturbacaoAlterada` (outbox) | #16 | #54 | (27) C `tests/test_rf13_outbox.py`, `int/test_integracao_outbox.py`, `int/test_integracao_rabbitmq.py`, `int/test_integracao_esquema.py` | C `app/eventos.py`, `app/envelope.py`, `app/relay.py`, `app/repositorio.py` | Implementado |
| RF-14 Histórico de perturbações passadas para o staff (S) | #113 | #114 | (15) C `tests/test_rf14_historico_perturbacoes.py`, `int/test_integracao_rf07_rf14.py`; W `paginas/HistoricoPerturbacoes.test.jsx` | C `app/main.py`, `app/repositorio.py`, `app/perturbacoes.py`; W `paginas/HistoricoPerturbacoes.jsx`, `api/core.js` | Implementado |

### Gestão da rede e dos horários pelo staff (Core e Web App)

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-15 Criar, alterar e desativar paragens | #91, #94 | #98, #104 | (49) C `tests/test_rf15_paragens.py`, `tests/test_rf15_rf16_rede_alterada.py`, `tests/test_rf15_rf16_rf17_gestao_leituras.py`, `tests/test_rf16_linhas.py`, `tests/test_dados.py`, `int/test_integracao_rf15_rf16.py`, `int/test_integracao_rf15_rf16_rf17_leituras.py`, `int/test_integracao_esquema.py`; W `paginas/GestaoRede.test.jsx` | C `app/rede.py`, `app/repositorio.py`, `app/eventos.py`; W `componentes/gestao/Paragens.jsx`, `api/gestao.js` | Implementado |
| RF-16 Criar, alterar e desativar linhas e a sequência de paragens | #91, #94 | #98, #104 | (36) C `tests/test_rf16_linhas.py`, `tests/test_rf15_rf16_rede_alterada.py`, `int/test_integracao_rf15_rf16.py`; W `paginas/GestaoRede.test.jsx` | C `app/rede.py`, `app/repositorio.py`, `app/eventos.py`; W `componentes/gestao/Linhas.jsx` | Implementado |
| RF-17 Tipos de dia, exceções do calendário e viagens | #91, #94 | #98, #104 | (36) C `tests/test_rf17_tipos_dia.py`, `tests/test_rf17_viagens.py`, `tests/test_rf15_rf16_rf17_gestao_leituras.py`, `int/test_integracao_rf17_rf18.py`, `int/test_integracao_rf15_rf16_rf17_leituras.py`; W `paginas/GestaoRede.test.jsx` | C `app/rede.py`, `app/repositorio.py`; W `componentes/gestao/TiposDia.jsx`, `componentes/gestao/Viagens.jsx` | Implementado |
| RF-18 Alterações publicadas logo, evento `HorarioAlterado` | #91 | #98 | (7) C `tests/test_rf18_eventos_do_horario.py`, `tests/test_rf17_rf18_horario_alterado.py`, `int/test_integracao_rabbitmq.py` | C `app/eventos.py`, `app/repositorio.py` | Implementado |
| RF-19 Uma alteração não apaga o histórico (S) | — | — | — | — | Parcial (ver 3.3) |

### Bilhetes

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-20 Consultar os tipos de bilhete | — (sem issue própria; feito no commit `8b2995e`, que cria o serviço Bilhetes) | — | (11) B `tests/test_bilhetes.py`, B `int/test_integracao_rf21.py`, S `test_bilhetes.py`; W `paginas/TiposBilhete.test.jsx`, `utils/bilhetes.test.js` | B `app/tipos_bilhete.py`, `app/main.py`; W `paginas/TiposBilhete.jsx` | Implementado |
| RF-21 O staff cria, altera e desativa tipos de bilhete | #25 | #63 | (58) B `tests/test_rf21_tipos_bilhete.py`, `tests/test_rf21_repositorio.py`, `int/test_integracao_rf21.py` | B `app/tipos_bilhete.py`, `app/repositorio.py` | Implementado |
| RF-22 Compra de um bilhete com pagamento simulado | #26, #59, #61 | #64, #67, #69 | (43) B `tests/test_rf22_compra.py`, `tests/test_rf22_pedido_compra.py`, `tests/test_rf23_repositorio_compra.py`, `tests/test_rf22_bilhete_emitido.py`, `int/test_integracao_rf22.py`, `int/test_integracao_rf22_outbox.py`, `int/test_integracao_rabbitmq.py`; W `paginas/Comprar.test.jsx`, `api/bilhetes.test.js` | B `app/compra.py`, `app/pagamento.py`, `app/repositorio.py`, `app/eventos.py`; W `paginas/Comprar.jsx`, `api/bilhetes.js` | Implementado |
| RF-23 Compra repetida com a mesma chave não duplica | #26, #61 | #64, #69 | (23) B `tests/test_rf22_compra.py`, `tests/test_rf23_repositorio_compra.py`, `int/test_integracao_rf22.py`, `int/test_integracao_rf22_outbox.py`; W `paginas/Comprar.test.jsx`, `api/cliente.test.js` | B `app/compra.py`, `app/repositorio.py`; W `paginas/Comprar.jsx` | Implementado |
| RF-24 Os meus bilhetes | #28, #61 | #66, #69 | (47) B `tests/test_rf24_meus_bilhetes.py`, `tests/test_rf24_repositorio.py`, `int/test_integracao_rf24.py`; W `paginas/MeusBilhetes.test.jsx`, `utils/bilhetes.test.js` | B `app/repositorio.py`, `app/bilhetes.py`; W `paginas/MeusBilhetes.jsx`, `paginas/Bilhete.jsx` | Implementado |
| RF-25 Estado do bilhete | #27 | #65 | (33) B `tests/test_rf25_estado.py`, `int/test_integracao_rf25.py`; W `componentes/Etiquetas.test.jsx`, `paginas/MeusBilhetes.test.jsx` | B `app/bilhetes.py` | Implementado |
| RF-26 Código único do bilhete (QR) | #27 | #65 | (11) B `tests/test_rf26_codigo.py`, `int/test_integracao_rf25.py`, `int/test_integracao_rf22.py`; W `utils/qr.test.js`, `estilos/estilos.test.js` | B `app/bilhetes.py`; W `componentes/CodigoQR.jsx`, `utils/qr.js` | Implementado |

### Validação (Bilhetes)

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-30 Pedido de validação | #86 | #97 | (16) B `tests/test_rf30_pedido_validacao.py` | B `app/validacao.py`, `app/repositorio.py`, `app/main.py` | Implementado |
| RF-31 Decisão sobre o bilhete, viagem, paragem e instante | #86 | #97 | (14) B `tests/test_rf31_rf34_decisao.py`, `tests/test_rf32_resposta.py`, `int/test_integracao_rf30_validacao.py` | B `app/bilhetes.py` (`decidir_validacao`) | Implementado |
| RF-32 Resposta da validação | #86 | #97 | (5) B `tests/test_rf32_resposta.py` | B `app/validacao.py`, `app/bilhetes.py` | Implementado |
| RF-33 Só as aceites contam, sem duplicar | #86 | #97 | (14) B `tests/test_rf33_idempotencia.py`, `tests/test_rf30_pedido_validacao.py`, `int/test_integracao_rf33_concorrencia.py`, `int/test_integracao_rf30_validacao.py` | B `app/repositorio.py` (`validar_bilhete`) | Implementado |
| RF-34 Motivos de recusa e evento `BilheteValidado` | #86 | #97 | (18) B `tests/test_rf31_rf34_decisao.py`, `tests/test_rf34_bilhete_validado.py`, `tests/test_rf32_resposta.py`, `int/test_integracao_rf30_validacao.py` | B `app/bilhetes.py`, `app/eventos.py`, `app/repositorio.py` | Implementado |
| RF-35 Atividade de validação para o staff | #86, #88 | #97, #103 | (15) B `tests/test_rf35_atividade.py`, `int/test_integracao_rf35.py`; W `paginas/AtividadeValidacao.test.jsx` | B `app/repositorio.py`, `app/validacao.py`; W `paginas/AtividadeValidacao.jsx` | Implementado |
| RF-36 Simulador de validador (S) | #87 | #102 | (17) B `tests/test_rf36_simulador.py` | B `simulador/nucleo.py` | Implementado |

### Lotação (Core)

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-40 Capacidade de cada viagem | #93, #94 | #100, #104 | (10) C `tests/test_rf40_capacidade.py`, `int/test_integracao_lotacao.py` | C `app/rede.py`, `app/repositorio.py`; W `componentes/gestao/Viagens.jsx` | Implementado |
| RF-41 Cada validação aceite aumenta a ocupação | #93 | #100 | (13) C `tests/test_rf41_rf42_rf44_lotacao.py`, `int/test_integracao_lotacao.py` | C `app/lotacao.py`, `app/repositorio.py` | Implementado |
| RF-42 O staff consulta a ocupação | #93, #94 | #100, #104 | (10) C `tests/test_rf41_rf42_rf44_lotacao.py`, `int/test_integracao_lotacao.py`; W `componentes/Ocupacao.test.jsx` | C `app/main.py`, `app/repositorio.py`; W `componentes/Ocupacao.jsx` | Implementado |
| RF-43 Nível de lotação para o passageiro (S) | #155 | (por abrir) | (28) C `tests/test_rf43_lotacao_passageiro.py`, `int/test_integracao_lotacao.py`; W `componentes/NivelLotacao.test.jsx` | C `app/main.py`, `app/lotacao.py`; W `componentes/NivelLotacao.jsx` | Implementado |
| RF-44 Validações duplicadas não contam | #93 | #100 | (5) C `tests/test_rf41_rf42_rf44_lotacao.py`, `int/test_integracao_lotacao.py` | C `app/lotacao.py`, `app/repositorio.py` (`contar_validacao`) | Implementado |

### Contas e subscrições (Keycloak, Notificações e Web App)

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-50 Criar conta de passageiro e autenticar-se | #22, #29 | #31, #68 | (indireto) B `tests/test_autenticacao.py` (validação do token emitido pelo Keycloak; os nomes levam `rnf09`, não `rf50`); W `autenticacao/sessaoKeycloak.test.js`, `autenticacao/configuracao.test.js`, `autenticacao/RotaProtegida.test.jsx`, `main.test.jsx`, `componentes/Estados.test.jsx` | W `autenticacao/sessaoKeycloak.js`, `autenticacao/RotaProtegida.jsx`; realm em `deploy/dev/keycloak/` | Implementado |
| RF-51 O staff autentica-se com um papel distinto | #24 | #62 | (8) B `tests/test_rf51_papeis.py`, N `tests/test_rf51_papeis.py`; W `autenticacao/RotaProtegida.test.jsx`, `paginas/Comprar.test.jsx`, `paginas/AtividadeValidacao.test.jsx` | `app/autenticacao.py` (C, B e N); W `autenticacao/RotaProtegida.jsx`, `rotas.jsx` | Implementado |
| RF-52 Subscrever uma linha, uma paragem ou uma viagem | #92, #94 | #99, #104 | (16) N `tests/test_rf52_subscricoes.py`, `int/test_integracao_rf52_rf54.py`; W `componentes/BotaoSubscrever.test.jsx`, `paginas/Subscricoes.test.jsx` | N `app/subscricoes.py`, `app/repositorio.py`; W `componentes/BotaoSubscrever.jsx`, `paginas/Subscricoes.jsx` | Implementado |
| RF-53 Listar e remover as subscrições | #92 | #99 | (9) N `tests/test_rf52_subscricoes.py`, `int/test_integracao_rf52_rf54.py` | N `app/subscricoes.py`, `app/repositorio.py`; W `api/notificacoes.js` | Implementado |
| RF-54 Preferências de notificação | #92, #94 | #99, #104 | (10) N `tests/test_rf54_preferencias.py`, `int/test_integracao_rf52_rf54.py`; W `paginas/Subscricoes.test.jsx` | N `app/subscricoes.py`, `app/repositorio.py`; W `paginas/Subscricoes.jsx` | Implementado |
| RF-55 Apagar a conta e os dados (C) | — | — | — | — | Não implementado |

### Notificações

| Requisito | Issue(s) | PR(s) | Testes | Código | Estado |
| --- | --- | --- | --- | --- | --- |
| RF-60 Determinar os passageiros afetados por um evento | #96 | #101 | (32) N `tests/test_rf60_rf62_notificacoes.py`, `int/test_integracao_rf60_rf62.py` | N `app/consumidor.py`, `app/eventos.py`, `app/clientecore.py` | Implementado |
| RF-61 Envio segundo as preferências e os canais | #94, #96 | #101, #104 | (14) N `tests/test_rf60_rf62_notificacoes.py`, `int/test_integracao_rf60_rf62.py`; W `paginas/Notificacoes.test.jsx` | N `app/repositorio.py` (`notificar`), `app/envio.py`; W `paginas/Notificacoes.jsx` | Implementado |
| RF-62 No máximo uma notificação por passageiro e evento | #96 | #101 | (5) N `tests/test_rf60_rf62_notificacoes.py`, `int/test_integracao_rf60_rf62.py` | N `app/repositorio.py`, `app/envio.py` | Implementado |
| RF-63 Histórico das notificações na aplicação (S) | #94, #96, #115 | #101, #104 | (2) N `tests/test_rf63_rf64_historico_e_recuperacao.py`; W `paginas/Notificacoes.test.jsx` | N `app/main.py` (`GET /notificacoes`), `app/repositorio.py`; W `paginas/Notificacoes.jsx` | Implementado |
| RF-64 Eventos produzidos com as Notificações em baixo são processados depois (S) | #96, #115 | #101 | (3) N `tests/test_rf63_rf64_historico_e_recuperacao.py` | N `app/consumidor.py` | Implementado |

### Requisitos não-funcionais

| Requisito | Issue(s) | PR(s) | Testes | Código ou artefacto | Estado |
| --- | --- | --- | --- | --- | --- |
| RNF-01 A falha de um componente não derruba o que não depende dele | #109 | #110 | (18) C e B `tests/test_relay.py`, B `int/test_integracao_rabbitmq.py`, B `tests/test_rf22_bilhete_emitido.py`; `deploy/dev/testes-falha/testar.sh` | `app/relay.py` (C, B), C `app/lotacao.py`, N `app/consumidor.py`, `app/metricas.py` | Implementado |
| RNF-02 Com o Bilhetes parado, a consulta da rede continua | — | — | — | — | Parcial (ver 3.3) |
| RNF-03 Operações com efeitos são idempotentes | — (sem issue própria; feito em #26 e #86) | #64, #97 | (11) B `tests/test_rf22_compra.py`, `tests/test_rf23_repositorio_compra.py`, `tests/test_rf33_idempotencia.py`, `int/test_integracao_rf22.py`, `int/test_integracao_rf33_concorrencia.py`, C `int/test_integracao_escritas.py`, `int/test_integracao_rf15_rf16.py` | B `app/repositorio.py`, `app/main.py`; C `app/repositorio.py` | Implementado |
| RNF-04 Os eventos entre serviços não se perdem | #16, #59, #109 | #54, #67, #110 | (24) C e B `tests/test_relay.py`, C e B `int/test_integracao_rabbitmq.py`; `deploy/dev/testes-falha/testar.sh` | `app/envelope.py`, `app/relay.py` (C, B); `docs/convencao-eventos.md` | Implementado |
| RNF-05 Chamadas síncronas com timeout e retries com backoff | — | — | N `tests/test_rf60_rf62_notificacoes.py` (`test_rf60_core_em_baixo_nao_confirma_a_mensagem_e_nao_grava_nada`; só o Core em baixo, não o prazo nem o backoff) | N `app/clientecore.py` (`TEMPO_LIMITE_S = 5`) | Parcial (ver 3.3) |
| RNF-06 A ocupação reflete uma validação em ≤ 5 s | — | — | — | — | Parcial (ver 3.3) |
| RNF-07 p95 < 500 ms nas consultas de horários | #117 | — | `deploy/dev/testes-carga/` (`carga.js`, `testar.sh`) | `deploy/dev/testes-carga/` | Parcial (ver 3.3) |
| RNF-08 p95 < 300 ms por validação | #117 | — | `deploy/dev/testes-carga/` (`carga.js`, `testar.sh`) | `deploy/dev/testes-carga/` | Implementado |
| RNF-09 Autorização por papel em cada endpoint protegido | #24 | #62 | (164) `tests/test_autenticacao.py` (C, B, N), B `tests/test_rnf09_papeis_validacao.py`, `tests/test_rf51_papeis.py` (B, N), C `int/test_integracao_escritas.py`, S `test_rnf09_recusa.py` | `app/autenticacao.py` (C, B, N); W `autenticacao/RotaProtegida.jsx` | Implementado |
| RNF-10 Segredos fora do repositório | #32, #36, #76, #77 | #40, #80, #81, #84, #85 | C, B e N `tests/test_autenticacao.py` (`test_rnf09_token_e_cabecalhos_nunca_vao_para_os_logs`), C e B `tests/test_metricas.py`; os segredos fora do repositório só se verificam à mão | `deploy/prod/README.md`, `deploy/dev/keycloak/`, `app/autenticacao.py` | Implementado |
| RNF-11 Dados pessoais mínimos | — (sem issue própria; feito em #59 e #86) | #67, #97 | (6) C e B `tests/test_relay.py`, B `tests/test_rf22_bilhete_emitido.py`, `tests/test_rf32_resposta.py`, `tests/test_rf34_bilhete_validado.py` | B `app/eventos.py`, `app/validacao.py`; N `app/envio.py`; `app/observabilidade.py` | Implementado |
| RNF-12 Health check, métricas e logs com ID de correlação | #35, #74 | #39, #78 | (90) `tests/test_observabilidade.py` e `tests/test_metricas.py` (C, B, N), B `tests/test_rnf12_metricas_bilhetes.py`, `tests/test_core.py`, `test_bilhetes.py`, `test_notificacoes.py`, S `test_saude.py`; W `api/cliente.test.js` | `app/observabilidade.py`, `app/metricas.py` (C, B, N); `deploy/dev/prometheus/` | Implementado |
| RNF-13 Histórico conservado depois de um redeploy | — | — | — | C `app/main.py`, `app/repositorio.py` | Parcial (ver 3.3) |
| RNF-14 Contratos OpenAPI e AsyncAPI ou JSON Schema | — | — | — | `docs/convencao-eventos.md` | Parcial (ver 3.3) |
| RNF-15 Cada componente implantado sozinho | #36, #76, #77 | #40, #80, #81, #84, #85 | sem teste automático; prova pelo `ci-cd-<serviço>.yml` de cada serviço (ver 3.3) | `deploy/dev/deploy.sh`, `deploy/prod/README.md` | Implementado |
| RNF-16 Rollback automático de um deploy falhado | #77 | #81, #84, #85 | `deploy/prod/testes-bluegreen/testar.sh` | `deploy/prod/bluegreen.sh`, `.github/workflows/promover-prod.yml`, `.github/workflows/rollback-prod.yml` | Implementado |
| RNF-17 Cada versão ligada ao commit | #36, #76, #77 | #40, #80, #81, #84, #85 | (6) `tests/test_core.py`, `test_bilhetes.py`, `test_notificacoes.py`, S `test_saude.py` | `app/main.py` (`/version`, C, B, N), `.github/workflows/promover-prod.yml` | Implementado |
| RNF-18 Lint sem erros e cobertura ≥ 70% | #34 | #38 | (6) B `int/test_integracao_rf21.py`, C `int/test_integracao_esquema.py`; limite na pipeline | `.github/workflows/servico.yml`, `services/web/vite.config.js` | Implementado |
| RNF-19 A Web App funciona a 360 px | #89 | #105, #108 | `services/web/e2e/publico.spec.js`, `sessao-passageiro.spec.js`, `sessao-staff.spec.js` | `services/web/e2e/apoio.js`, W `estilos/app.css` | Implementado |
| RNF-20 Ambientes recriados só a partir do repositório | #22, #36, #76, #77 | #31, #40, #80, #81, #84, #85 | sem teste automático; `deploy/prod/testes-bluegreen/testar-ativacao.sh` recria o ambiente a partir do repositório (ver 3.3) | `deploy/dev/`, `deploy/prod/`, `deploy/dev/keycloak/` | Implementado |

**Totais.** Dos 48 requisitos funcionais, 46 estão implementados, 1 parcial (RF-19) e 1 não implementado (RF-55); nenhum ficou fora do âmbito. Dos 20 não-funcionais, 14 estão implementados, 6 parciais (RNF-02, RNF-05, RNF-06, RNF-07, RNF-13, RNF-14) e nenhum não implementado.

## 3.3 Requisitos que ficaram por fazer e lacunas assumidas

| Requisito | Estado | Motivo |
| --- | --- | --- |
| RF-19 | Parcial | Desativar não apaga, mas os PATCH de nome e horas e o PUT de exceções substituem o valor anterior e não há consulta do histórico de alterações. |
| RF-55 | Não implementado | "Could" (o único); nenhuma issue foi aberta, por falta de tempo e por ter a prioridade mais baixa. |
| RNF-02 | Parcial | O Core não chama o Bilhetes, mas não há um teste de falha automático com o Bilhetes parado (a prova da #109 para o RabbitMQ, o Core e as Notificações). |
| RNF-05 | Parcial | A única chamada síncrona (Notificações → Core) tem 5 s de tempo limite, acima dos 2 s do critério; a repetição é a reentrega da mensagem, sem um teste com o serviço lento. |
| RNF-06 | Parcial | A ocupação é atualizada pelo consumidor do `BilheteValidado` (#93), mas o prazo de 5 s não é medido em nenhum teste. |
| RNF-07 | Parcial | No pior caso (50 utilizadores sem pausa) o p95 foi 519,3 ms, 19 ms acima do limite; com pausa de 1 s cumpre (87,5 ms). Ver 5.4. |
| RNF-13 | Parcial | As migrações não apagam dados (#76), mas não há um teste que faça um redeploy completo e confirme os dados. |
| RNF-14 | Parcial | Os eventos seguem a convenção em `docs/convencao-eventos.md`, mas não há especificação AsyncAPI nem testes de contrato. |

**Lacunas assumidas na verificação** (o requisito está cumprido, mas sem teste automático com o seu ID):

- RNF-15 e RNF-20: só scripts e documentação (`deploy/`, `.github/workflows/`); a prova é a própria pipeline e o `testar-ativacao.sh`, não um teste com o ID.
- RNF-10: os testes cobrem só os logs (nunca o token nem os cabeçalhos); que não há segredos no repositório verifica-se à mão e pelo `.gitignore`.
- RF-50: a conta e o login são do Keycloak (realm em `deploy/dev/keycloak/`); em Python só há os testes da validação do token, com o ID `rnf09`.
- RNF-03 e RNF-11 não têm issue própria: são propriedades transversais, feitas dentro de #26, #59 e #86.
- RF-01, RF-02 e RF-20 (Core e Bilhetes) vêm do código inicial dos serviços, anterior às issues, por isso não têm issue nem pull request.

## 3.4 Como se verifica

**De um requisito ao teste e ao código.** Para qualquer RF ou RNF, três pesquisas no repositório chegam a todos os artefactos:

```bash
gh issue list --state all --search "RF-22 in:title"      # a issue e os critérios de aceitação
grep -rn "def test_rf22_" services tests-sistema          # os testes Python
grep -rln "RF-22" services/*/app services/web/src         # o código (docstrings) e os testes da Web App
```

A partir da issue, o pull request é o que tem `Closes #NN` no corpo; a partir do pull request, o commit na `main` é o que tem `(#PR)` no título.

**Exemplo completo: RF-22 e RF-23, compra com `Idempotency-Key`.**

1. **Requisito.** RF-22 (o passageiro autenticado compra um bilhete, com pagamento simulado) e RF-23 (um pedido de compra repetido com a mesma chave não cria outro bilhete), na especificação da M1 e na parte 1.
2. **Issue.** #26, "RF-22 e RF-23: compra de bilhete com chave de idempotência", com os critérios de aceitação (201 na compra nova, 200 com o mesmo bilhete na repetição, 409 com a mesma chave e outro tipo, 400 sem chave).
3. **Pull request e commit.** #64, "RF-22, RF-23: compra de bilhete com chave de idempotência (#26)", com `Closes #26`; na `main`, o commit `2316907`. O evento `BilheteEmitido` da compra veio depois, na #59 (pull request #67), e a página da Web App na #61 (pull request #69).
4. **Código.**
   - `services/bilhetes/app/main.py:226`, `comprar_bilhete`, com o docstring `"""RF-22, RF-23: o passageiro compra um bilhete…"""`.
   - `services/bilhetes/app/compra.py:32`, `ler_chave`: formato do cabeçalho `Idempotency-Key`.
   - `services/bilhetes/app/repositorio.py:372`, `comprar_bilhete`: a transação com `ON CONFLICT (passageiro_id, chave_idempotencia) DO NOTHING`.
   - `services/bilhetes/app/repositorio.py:268`, `_depois_de_emitir`: o evento no outbox.
   - Na Web App, `services/web/src/paginas/Comprar.jsx` gera a chave e repete-a depois de um erro de rede.
5. **Testes.**
   - Unitários em `services/bilhetes/tests/test_rf22_compra.py`, por exemplo `test_rf22_compra_devolve_201_com_o_bilhete_emitido`, `test_rf23_sem_chave_da_400`, `test_rf23_mesma_chave_mesmo_tipo_devolve_200_com_o_mesmo_bilhete` e `test_rf23_mesma_chave_outro_tipo_da_409`.
   - Integração com o PostgreSQL real em `tests/integracao/test_integracao_rf22.py`: `test_rf22_compra_pela_api_escreve_o_bilhete` e `test_rf23_dois_passageiros_com_a_mesma_chave_dois_bilhetes`.
   - O evento em `tests/test_rf22_bilhete_emitido.py`: `test_rf22_compra_nova_escreve_exatamente_um_bilhete_emitido`.
   - Na Web App, `services/web/src/paginas/Comprar.test.jsx`: `describe('RF-22: comprar um bilhete')` e `describe('RF-23: chave de idempotência por tentativa de compra')`.
6. **Verificação contínua.** Estes testes correm no job "Lint e testes" do `ci-cd-bilhetes.yml` em cada push; um teste partido impede o merge do pull request.
