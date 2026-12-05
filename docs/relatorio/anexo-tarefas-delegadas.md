# Anexo da parte 4: tarefas delegadas ao agente, PR a PR

> Anexo da secção 4.3. Uma linha por pull request fundido na `main` entre 26/11 e 01/12 (PR #1 a PR #71). **Cobre até 01/12**: os PRs seguintes (até 05/12) só entram na parte 8.

Os dados vêm só do GitHub: o corpo de cada PR, os seus commits e as reviews. Nada é deduzido. Quando o PR não diz uma coisa, a célula diz "não registado no PR".

- **Autor e revisor:** o login no GitHub. `Fandango29` é o Diogo, `bernardoesperanca` o Bernardo e `tomascn24-hue` o Tomás (são os autores dos commits dos respetivos branches).
- **Trailer:** commits do PR com `Co-Authored-By: Claude Opus 5.5` / total de commits do PR (`gh pr view <n> --json commits`).
- **Como foi feito:** as caixas "Feito com o agente" e "Feito à mão" do modelo de PR (`.github/pull_request_template.md`), e o texto que as acompanha. Os PRs que não usam o modelo não têm esta informação.
- **Plano e correções:** o que o PR diz sobre o plano do agente e sobre o que foi corrigido ou recusado antes ou durante a execução.
- **Verificação fora dos testes automáticos:** o que o PR diz que foi verificado à mão, localmente ou depois do merge. Quando o PR não diz quem a fez, fica como está escrito.
- **Revisão:** todos os PRs têm uma aprovação (`APPROVED`) de outro membro. Nenhum tem comentários de revisão nem texto na aprovação. Só o PR #41 tem um comentário, do autor (a prova na metro-prod).

| PR | Issue | Autor | Revisor | Fundido | Trailer | Como foi feito | Plano e correções | Verificação fora dos testes automáticos |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| #1 | — | Fandango29 | bernardoesperanca | 26/11 | 0/1 | À mão | — | Pedido ao revisor: "Confirmar que os prompts estão iguais aos que foram enviados" |
| #3 | #2 | Fandango29 | bernardoesperanca | 26/11 | 0/1 | Com o agente (Claude Code) | Não registado no PR | "Testado à mão: RabbitMQ healthy, login nas duas consolas, a fila persiste depois de `down`/`up`, e o Core e o Bilhetes continuam a responder" |
| #5 | #4 | Fandango29 | bernardoesperanca | 26/11 | 0/1 | À mão | — | Não registado no PR |
| #7 | #6 | Fandango29 | bernardoesperanca | 27/11 | 4/4 | "Claude Code em plan mode com aprovação manual das edições. Três iterações" | O agente "ia testar 'com o .env fora do caminho', o que foi recusado: o .env não pode ser tocado"; acrescento do `chmod 600` | "Revisão manual do `deploy.sh` contra o `deploy.ps1`"; teste real depois do merge |
| #18 | #8 | bernardoesperanca | Fandango29 | 27/11 | 2/2 | Com o agente; "Plan mode com aprovação manual de cada edição e comando" | Plano corrigido (script novo e idempotente; âmbitos das perturbações de exemplo); "foi também recusada uma versão de um teste que passava quando devia falhar"; erro do agente no `CHECK` do `atraso_min` | SQL num PostgreSQL 16 descartável ("Verificado localmente"); `02` aplicado à mão na metro-dev depois do merge |
| #20 | #19 | bernardoesperanca | Fandango29 | 27/11 | 4/4 | Com o agente; plan mode e aprovação manual | Decisão do script SQL "tomada por nós, a pedido do agente"; "O auto mode ficou ligado por engano no início da sessão: só correram comandos de leitura, e foi desligado antes de qualquer edição" | "O diff do `deploy.sh` e do `servico.yml` foi revisto fora do agente, com `git diff`" |
| #30 | #21 | tomascn24-hue | Fandango29 | 27/11 | 4/4 | Com o agente e à mão; plan mode com aprovação manual | Plano corrigido: chave de idempotência por passageiro, coluna do preço pago, `CHECK` como igualdade de booleanos, teste do SQL obrigatório | "O diff do deploy.sh, do servico.yml e do compose foi revisto fora do agente"; SQL num PostgreSQL descartável |
| #31 | #22 | tomascn24-hue | Fandango29 | 28/11 | 3/3 | Com o agente e à mão; plan mode com aprovação manual | Realm escrito à mão e não exportado; sem volume; "O plano inicial propunha correr a verificação com as passwords dentro da sessão do agente; foi recusado" | "Por nós, à parte e com as credenciais fora da sessão do agente": `kcadm`, script dos utilizadores duas vezes, registo pelo browser |
| #33 | #23 | tomascn24-hue | Fandango29 | 28/11 | 6/6 | Com o agente e à mão; plan mode com aprovação manual | Plano corrigido: retirado um teste jsdom do RNF-19 que "passaria sempre"; versões exatas das imagens; lockfile gerado num contentor; nomes dos passos da pipeline | "Verificado localmente" (lint, testes, imagem final); browser na metro-dev depois do merge |
| #38 | #34 | Fandango29 | tomascn24-hue | 28/11 | 5/5 | Com o agente e à mão; plan mode com aprovação manual | "O agente mediu a cobertura antes de mudar nada e descobriu que, por omissão, o Vitest só conta os ficheiros importados pelos testes" (50%, não 100%) | Prova na pipeline num ramo descartável que falhou a 50% |
| #39 | #35 | Fandango29 | tomascn24-hue | 28/11 | 4/4 | Com o agente; plan mode com aprovação manual | Dois "desvios ao plano, durante a execução": `httpx` em WARNING (registava o URL com tokens); 500 com o ID de correlação | "Ponta a ponta (Core, local)" |
| #40 | #32, #36 | Fandango29 | tomascn24-hue | 28/11 | 6/6 | Não registado no PR | Não registado no PR | "Verificação local" com variáveis falsas; passos depois do merge (segredos, arranque, reboot da VM) |
| #41 | #37 | Fandango29 | tomascn24-hue | 29/11 | 6/6 | Não registado no PR | Não registado no PR | Teste de ponta a ponta local; prova na metro-prod num comentário do autor (falha simulada com rollback, duas promoções, SHA sem run recusado) |
| #42 | — | Fandango29 | tomascn24-hue | 29/11 | 1/1 | Não registado no PR | Convenção "acordada pelo grupo" | Não registado no PR |
| #44 | #43 | Fandango29 | tomascn24-hue | 29/11 | 6/6 | Não registado no PR | Não registado no PR | `docker compose config` só com ficheiros falsos; erros do `deploy.sh` numa cópia |
| #45 | #9 | bernardoesperanca | tomascn24-hue | 29/11 | 3/3 | Não registado no PR | Não registado no PR | "Teste local só com o Core e a base, com valores falsos" |
| #46 | #10 | bernardoesperanca | tomascn24-hue | 29/11 | 3/3 | Não registado no PR | Não registado no PR | "Teste local só com o Core e a base, com valores falsos" |
| #47 | #11 | bernardoesperanca | tomascn24-hue | 29/11 | 2/2 | Não registado no PR | Não registado no PR | "Teste local só com o Core e a base, com valores falsos" |
| #48 | #12 | bernardoesperanca | tomascn24-hue | 30/11 | 3/3 | Não registado no PR | Não registado no PR | "Teste local só com o Core e a base, com valores falsos" |
| #49 | #13 | bernardoesperanca | Fandango29 | 30/11 | 8/8 | Não registado no PR | Não registado no PR | "Teste local com a base real" |
| #50 | #14 | bernardoesperanca | Fandango29 | 30/11 | 6/6 | Não registado no PR | Não registado no PR | "Teste local com o PostgreSQL real e um JWKS de teste" |
| #51 | #15 | bernardoesperanca | Fandango29 | 30/11 | 4/4 | Não registado no PR | Não registado no PR | "Teste local com a base real" |
| #53 | #52 | bernardoesperanca | Fandango29 | 30/11 | 8/8 | Não registado no PR | Não registado no PR | "Prova de que os testes não passam sempre" (`FOR UPDATE` e `LEAST` retirados; "`git diff` vazio" no fim) |
| #54 | #16 | bernardoesperanca | Fandango29 | 30/11 | 6/6 | Não registado no PR | Não registado no PR | Não registado no PR (só testes automáticos, incluindo com o RabbitMQ real) |
| #56 | #55 | bernardoesperanca | Fandango29 | 30/11 | 7/7 | Não registado no PR | Não registado no PR | "Teste ponta a ponta com contentores descartáveis, sem compose nem `.env`" |
| #57 | — | bernardoesperanca | Fandango29 | 30/11 | 5/6 | Não registado no PR | Não registado no PR | Não registado no PR |
| #62 | #24 | tomascn24-hue | Fandango29 | 30/11 | 6/6 | Não registado no PR | Não registado no PR | `docker compose config` "com um projeto de teste e variáveis falsas" |
| #63 | #25 | tomascn24-hue | Fandango29 | 30/11 | 4/4 | Não registado no PR | Não registado no PR | "Prova de que os testes não passam sempre" (sem o `FOR UPDATE` e sem o script `02`) |
| #64 | #26 | tomascn24-hue | Fandango29 | 30/11 | 5/5 | Não registado no PR | Não registado no PR | "Prova de que os testes não passam sempre" (sem o `ON CONFLICT`, sem o `FOR SHARE`) |
| #65 | #27 | tomascn24-hue | Fandango29 | 30/11 | 4/4 | Não registado no PR | Não registado no PR | "Prova de falha": somar horas de relógio faz falhar 4 testes |
| #66 | #28 | tomascn24-hue | Fandango29 | 30/11 | 5/5 | Não registado no PR | Não registado no PR | "Prova de falha" (sem o filtro por passageiro, sem a comparação em UTC) |
| #67 | #59 | tomascn24-hue | Fandango29 | 30/11 | 8/8 | Não registado no PR | Não registado no PR | "Prova de falha": com o `_depois_de_emitir` vazio falham 11 dos 13 testes novos |
| #68 | #29 | tomascn24-hue | Fandango29 | 01/12 | 7/7 | Não registado no PR | Não registado no PR | "Teste manual no portátil, com o Keycloak real" (conta, login, PKCE, storage, RF-51 com tokens reais) |
| #69 | #61 | tomascn24-hue | Fandango29 | 01/12 | 8/8 | Não registado no PR | Não registado no PR | "Teste manual no portátil, com Keycloak local" (compra, repetição com a mesma chave, QR, 360 px) |
| #71 | #70 | Fandango29 | tomascn24-hue | 01/12 | 5/5 | Não registado no PR | Não registado no PR | "Teste manual" no portátil, "com Keycloak local" (menu e foco, pastilhas, compra, QR lido com o telemóvel, compra offline, só staff, 360 px) |

## Totais

| | Valor | Fonte |
| --- | --- | --- |
| PRs neste anexo | 35 | `gh pr list --state merged` |
| PRs com uma aprovação de outro membro | 35 | `gh pr view <n> --json reviews` |
| PRs com comentários de revisão | 0 | `gh api repos/…/pulls/<n>/comments` e `--json comments,reviews` |
| PRs que dizem que foram feitos com o agente | 9 (caixa marcada: #3, #18, #20, #30, #31, #33, #38, #39; em texto: #7) | corpo do PR |
| PRs que dizem "Feito à mão" sem o agente | 2 (#1, #5) | corpo do PR |
| PRs sem a secção "Como foi feito" | 24 | corpo do PR |
| PRs que registam correções ao plano, desvios durante a execução ou propostas do agente recusadas | 7 (#7, #18, #20, #30, #31, #33, #39) | corpo do PR |
| Commits com o trailer / commits nos 35 PRs | 158/162 | `gh pr view <n> --json commits` |
