# 1. Análise do problema e requisitos

> Responsável: Diogo.

O MetroIsJustABus foi especificado com 48 requisitos funcionais, 20 não-funcionais e 35 pressupostos (22 da M1, para as ambiguidades do enunciado, e 13 novos, A-23 a A-35, acrescentados na implementação; 1.6). Cada requisito está ligado ao excerto do enunciado (E-01 a E-18) ou ao pressuposto (A-xx) que o justifica, e todos os 18 excertos relevantes do enunciado estão cobertos por pelo menos um requisito.

## 1.1 O problema

O sistema apoia uma rede urbana de autocarros: consulta da rede e dos horários, gestão de perturbações, venda e validação de bilhetes, lotação das viagens, subscrições e notificações, e o backoffice do staff.

Ficaram fora do âmbito, por decisão documentada nos pressupostos: pagamentos reais (A-10), localização GPS dos autocarros (A-09) e validadores físicos (A-11).

## 1.2 Como analisámos o enunciado

1. **Divisão do enunciado em excertos.** O enunciado foi dividido em 18 excertos identificados (E-01 a E-18), para cada requisito poder apontar para a sua origem sem transcrever o texto.
2. **Extração dos requisitos.** Os requisitos foram extraídos dos excertos, agrupados por área, com um ID e uma prioridade MoSCoW (Must, Should, Could).
3. **Identificação das ambiguidades.** Cada ponto vago, incompleto ou com várias leituras ficou registado com um pressuposto proposto e o seu impacto.
4. **Rastreabilidade nos dois sentidos.** De cada requisito para a sua origem, e de cada excerto para os requisitos que o cobrem.
5. **Revisão pela equipa.** Os pressupostos, as prioridades e a decomposição em componentes foram revistos e decididos em grupo.

A análise teve apoio de um LLM (Claude). O processo, os erros da IA detetados pela equipa e as correções estão descritos na secção 8 da especificação da M1 e em `prompts/prompts.md`.

## 1.3 Atores

| Ator | O que faz no sistema | Origem |
| --- | --- | --- |
| Visitante | Consulta a rede, as linhas, as paragens, os horários e as perturbações, sem conta | E-03, A-22 |
| Passageiro | Tudo o que o visitante faz; compra e consulta bilhetes, gere subscrições e preferências, recebe notificações | E-05, E-09 |
| Staff operacional | Mantém a rede e os horários, gere os tipos de bilhete e as perturbações, consulta as validações e a lotação | E-07, E-08, E-10 |
| Administrador | Cria e gere as contas de staff | A-18 |
| Validador (simulado) | Sistema externo que submete validações de bilhetes a bordo | E-06, A-11 |
| Serviço de envio (simulado) | Entrega os emails de notificação, por exemplo um servidor SMTP de teste | A-12 |

## 1.4 Requisitos funcionais

48 requisitos em 8 áreas: 40 obrigatórios (M), 7 desejáveis (S) e 1 opcional (C). A lista completa, com a origem de cada um, está na secção 3 da especificação da M1.

| Área | Requisitos | Total | Exemplos |
| --- | --- | --- | --- |
| Consulta da rede e dos horários | RF-01 a RF-08 | 8 | lista de linhas; paragens de uma linha pela ordem; próximas passagens numa paragem |
| Perturbações | RF-10 a RF-14 | 5 | o staff regista e encerra perturbações; cada alteração gera um evento |
| Gestão da rede e dos horários (staff) | RF-15 a RF-19 | 5 | criar e alterar paragens, linhas e horários; uma alteração não apaga o histórico |
| Bilhetes | RF-20 a RF-26 | 7 | tipos de bilhete com preço e condições; compra idempotente; código único |
| Validação | RF-30 a RF-36 | 7 | aceitar ou recusar uma validação; só as aceites contam; simulador de validador |
| Lotação | RF-40 a RF-44 | 5 | cada validação aceite aumenta a ocupação; validações duplicadas não contam |
| Contas e subscrições | RF-50 a RF-55 | 6 | conta de passageiro; login do staff com outro papel; subscrever linhas e paragens |
| Notificações | RF-60 a RF-64 | 5 | notificar os subscritores de um evento relevante, no máximo uma vez por evento |

Os requisitos "Should" são RF-07, RF-14, RF-19, RF-36, RF-43, RF-63 e RF-64. O único "Could" é o RF-55 (apagar a conta).

## 1.5 Requisitos não-funcionais

20 requisitos, cada um com um critério de verificação que possa ser testado na pipeline.

| Categoria | Requisitos | O que garantem |
| --- | --- | --- |
| Disponibilidade | RNF-01, RNF-02 | a falha de um componente não derruba funcionalidades que não dependem dele |
| Fiabilidade | RNF-03 a RNF-05 | operações idempotentes; eventos que não se perdem; timeouts e tentativas nas chamadas entre serviços |
| Consistência | RNF-06 | a ocupação reflete uma validação aceite em 5 s ou menos |
| Desempenho | RNF-07, RNF-08 | p95 abaixo de 500 ms nas consultas de horários (50 utilizadores) e de 300 ms por validação |
| Segurança e privacidade | RNF-09 a RNF-11 | autorização por papel em cada endpoint; segredos fora do repositório; dados pessoais mínimos (RGPD) |
| Observabilidade | RNF-12 | health check, métricas e logs com ID de correlação em cada serviço |
| Histórico | RNF-13 | validações, perturbações e notificações conservadas depois de um redeploy |
| Interoperabilidade | RNF-14 | contratos OpenAPI e AsyncAPI ou JSON Schema entre componentes |
| Deploy | RNF-15, RNF-16 | cada componente implantado sozinho; rollback automático de um deploy falhado |
| Rastreabilidade | RNF-17 | cada versão em execução ligada ao commit que a gerou |
| Manutenibilidade | RNF-18 | lint sem erros e cobertura de testes de pelo menos 70% por serviço |
| Usabilidade | RNF-19 | a aplicação web funciona num ecrã de 360 px |
| Portabilidade | RNF-20 | os ambientes de dev e produção recriam-se só a partir do repositório |

Os valores numéricos (500 ms, 300 ms, 50 utilizadores, 360 px) não vêm do enunciado: foram propostos pela equipa (A-21).

## 1.6 Ambiguidades e pressupostos

Foram identificadas 22 ambiguidades ou lacunas, cada uma com um pressuposto proposto: 4 de impacto alto, 10 de impacto médio e 8 de impacto baixo. A lista completa está na secção 5 da especificação da M1. As de impacto alto foram as que mais condicionaram o design:

| ID | Ambiguidade | Pressuposto adotado |
| --- | --- | --- |
| A-01 | As "condições de uso" e a "validade" dos bilhetes não são definidas | Sem zonas; quatro tipos iniciais (simples, 10 viagens, passe de 24 h, passe mensal); sem transbordo gratuito |
| A-02 | O enunciado usa "journey" (deslocação do passageiro) e "trip" (viagem planeada) com sentidos diferentes | "Viagem planeada" = trip; uma utilização = uma validação aceite numa viagem planeada |
| A-04 | Só há validação à entrada, por isso não se sabe quando o passageiro sai | A ocupação é estimada pelas entradas e reposta a zero no fim da viagem; limitação documentada |
| A-13 | "Quando algo relevante muda" não é definido | Notificam-se perturbações (criadas, alteradas, encerradas), viagens canceladas e alterações de horário; a lotação não gera notificações |

**Pressupostos novos, acrescentados durante a implementação.** A especificação da M1 tem A-01 a A-22. Os seguintes surgiram depois, nas issues indicadas, e seguem a numeração.

| ID | Pressuposto adotado | Origem |
| --- | --- | --- |
| A-23 | Uma perturbação de âmbito `periodo` é a rede inteira durante esse período (sem `elemento_id`). Ver 2.6.2 | #11, PR #18 e PR #49 |
| A-24 | A sequência das paragens de uma linha só se substitui enquanto a linha não tiver viagens (ativas ou inativas); com viagens, dá 409. Um percurso novo é uma linha nova e a antiga desativa-se (P-a no CLAUDE.md) | #91 |
| A-25 | Desativar uma paragem que está na sequência de uma linha ativa dá 409. Um fecho temporário regista-se como perturbação (P-b no CLAUDE.md) | #91 |
| A-26 | Uma perturbação numa linha chega às subscrições da linha e às das viagens dessa linha que circulam hoje | #96 |
| A-27 | Uma perturbação de âmbito `periodo` notifica todos os passageiros com pelo menos uma subscrição ativa, uma vez cada um, segundo as preferências | #96 |
| A-28 | Os eventos publicados antes de a fila das notificações existir não chegam (o relay não declara filas) | #96 |
| A-29 | A ocupação de uma viagem é uma estimativa a partir das validações (só há validação à entrada, A-04): a percentagem pode passar de 100. O passageiro vê só um nível (RF-43, A-35) | #93 |
| A-30 | Validade dos bilhetes: nos bilhetes com viagens começa na compra; nos passes, na primeira validação (diário 24 h reais, mensal até às 00:00 do dia 1 do mês seguinte, em Lisboa); um passe nunca validado não expira | #27 |
| A-31 | Janela do instante de uma validação: entre 24 h antes e 5 min depois da receção (limites incluídos); fora dela, 422 | #86 |
| A-32 | Precedência da revalidação (precisa A-03): se o bilhete já foi validado com sucesso na mesma viagem e data, a nova validação é aceite como revalidação, sem consumir viagem. Vem antes do esgotado e do expirado | #86 |
| A-33 | O histórico de perturbações (RF-14) mostra as "passadas" como o complemento do RF-12: as encerradas e também as que passaram o fim previsto sem serem encerradas | #113, PR #114 |
| A-34 | A pesquisa pública de paragens só mostra as ativas (A-15); a de linhas, como o RF-01, mostra todas | #113, PR #114 |
| A-35 | O nível de lotação para o passageiro (RF-43) sai da ocupação sobre a capacidade da viagem no dia de serviço: abaixo de 50 % é baixa, de 50 % a 84 % é média e a partir de 85 % é alta (também acima de 100 %). A conta é feita com inteiros, sem usar a percentagem arredondada. O passageiro vê só o nível, nunca a ocupação nem a capacidade, e sem login | #155 |
| A-21 (nota) | Os limites do RNF-07 (p95 500 ms, 50 utilizadores) e do RNF-08 (p95 300 ms) são propostas da especificação, não confirmadas pelo docente. | #117, PR #118 |

Os pressupostos da especificação que o código aplica (A-03, A-07, A-08, A-10, A-11, A-15, A-17, A-18, A-19, A-20) estão na secção 5 da especificação da M1. Em resumo:

| ID | Pressuposto da especificação |
| --- | --- |
| A-03 | A segunda validação do mesmo bilhete na mesma viagem é aceite, sem consumir nova viagem nem aumentar a ocupação |
| A-07 | Tipos de dia: útil, sábado, domingo/feriado, mais um calendário de exceções (por exemplo, feriados) |
| A-08 | Desvio = lista de paragens não servidas, com paragens alternativas opcionais e descrição livre |
| A-10 | Pagamento simulado, sempre aprovado (com opção de forçar falha para testes) |
| A-11 | Bilhete identificado por código único (QR); um simulador envia validações por API |
| A-15 | Os elementos são desativados, nunca apagados; os subscritores são notificados e a subscrição fica marcada como inativa |
| A-17 | Fuso Europe/Lisbon; as viagens depois da meia-noite pertencem ao dia de serviço anterior (ex.: 24:30) |
| A-18 | Dois papéis: `staff` (operação e bilhetes) e `administrador` (gere contas de staff) |
| A-19 | Aplica-se o RGPD: dados mínimos (nome, email); o passageiro pode apagar a conta |
| A-20 | As recusas ficam num registo separado, só para métricas e auditoria; não contam como validações |

## 1.7 Conflitos e alterações aos requisitos durante o projeto

**Conflitos identificados.** O enunciado pede que só as validações aceites sejam registadas, mas o staff quer consultar a "atividade de validação". O pressuposto A-20 resolve-o: as recusas ficam num registo separado, só para métricas e auditoria, e não contam como validações.

**Alterações depois da M1.** Só há alterações ao âmbito e aos valores dos requisitos; os pressupostos novos (A-23 a A-35) estão na tabela da 1.6, e a rastreabilidade final na parte 3 (3.3).

| Requisito ou pressuposto | Alteração | Porquê | Origem |
| --- | --- | --- | --- |
| A-01 | A 26/11 o serviço Bilhetes tinha 3 dos 4 tipos previstos (faltava o passe mensal). **Resolvido:** o passe mensal (40,00 €) entrou com os restantes na base de dados do Bilhetes, e os 4 tipos existem | Decisão do grupo no plano da #21 | #21, PR #30 (27/11) |
| RF-43 (nível de lotação para o passageiro) | Tinha ficado **fora do âmbito** ("Should"; a #93 cobriu só o RF-40 a RF-42 e o RF-44). **Passou a implementado** na #155, com um nível (baixa, média ou alta) e os limiares do A-35 | Havia tempo para a parte do passageiro, que reaproveita a leitura do RF-42 | A-35; #93; #155 |
| RF-55 (apagar a conta e os dados) | **Não implementado** ("Could", o único) | Prioridade mais baixa e falta de tempo; nenhuma issue foi aberta | 3.3 |
| RF-19 (uma alteração não apaga o histórico) | **Parcial:** desativar não apaga, mas os PATCH de nome e horas e o PUT de exceções substituem o valor anterior, e não há consulta do histórico de alterações | O histórico de alterações não foi desenhado | 3.3 |
| RNF-07 (p95 dos horários) | **Parcial:** no pior caso (50 utilizadores sem pausa) o p95 foi 519,3 ms, 19 ms acima do limite; com pausa de 1 s cumpre (87,5 ms) | Resultado da prova de carga, registado como tal | #117, PR #118; 5.4 |
| RNF-07 e RNF-08 (limites) | Os limites (p95 de 500 ms com 50 utilizadores, e de 300 ms por validação) são **propostas** da especificação, não confirmadas pelo docente | Não vêm do enunciado (A-21) | A-21 (nota); #117 |
| A-23 a A-35 | 13 pressupostos novos (perturbação de âmbito `periodo`, sequência de paragens, notificações, ocupação, validade dos bilhetes, janela das validações, revalidação, histórico, pesquisa e níveis de lotação) | Regras que a especificação não dizia e que a implementação teve de fixar | 1.6 |
