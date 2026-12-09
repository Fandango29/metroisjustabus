# Anexo da parte 4: tarefas delegadas ao agente, PR a PR

> Anexo da secção 4.3. Uma linha por pull request fundido na `main` entre 26/11 e 01/12 (PR #1 a PR #71). **Cobre até 01/12**: os PRs seguintes (até 05/12) só entram na parte 8.

Os dados vêm só do GitHub (corpo, commits e reviews de cada PR); nada é deduzido. **n.r.** = não registado no PR.

- **Autor e revisor:** `Fandango29` é o Diogo, `bernardoesperanca` o Bernardo e `tomascn24-hue` o Tomás.
- **Trailer:** commits com `Co-Authored-By: Claude Opus 5.5` / total de commits do PR.
- **Como foi feito:** caixas do modelo de PR (`.github/pull_request_template.md`) e o seu texto; **Plano e correções** e **Verificação fora dos testes automáticos:** o que o PR diz.
- **Revisão:** todos têm uma aprovação de outro membro, sem comentários nem texto; só o #41 tem um comentário do autor (a prova na metro-prod).

| PR | Issue | Autor | Revisor | Fundido | Trailer | Como foi feito | Plano e correções | Verificação fora dos testes automáticos |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| #1 | — | Fandango29 | bernardoesperanca | 26/11 | 0/1 | À mão | — | Revisor confirma os prompts |
| #3 | #2 | Fandango29 | bernardoesperanca | 26/11 | 0/1 | Com o agente (Claude Code) | n.r. | À mão: RabbitMQ healthy, login nas consolas, fila persiste após `down`/`up`, Core e Bilhetes respondem |
| #5 | #4 | Fandango29 | bernardoesperanca | 26/11 | 0/1 | À mão | — | n.r. |
| #7 | #6 | Fandango29 | bernardoesperanca | 27/11 | 4/4 | Plan mode, edições aprovadas à mão, três iterações | Recusado testar "com o .env fora do caminho"; acrescentado o `chmod 600` | Revisão manual do `deploy.sh` contra o `deploy.ps1`; teste real depois do merge |
| #18 | #8 | bernardoesperanca | Fandango29 | 27/11 | 2/2 | Agente; plan mode, cada edição e comando aprovados | Plano corrigido (script idempotente; âmbitos de exemplo); recusado um teste que passava quando devia falhar; erro do agente no `CHECK` do `atraso_min` | SQL num PostgreSQL 16 descartável; `02` aplicado à mão na metro-dev |
| #20 | #19 | bernardoesperanca | Fandango29 | 27/11 | 4/4 | Agente; plan mode e aprovação manual | Decisão do script SQL "tomada por nós"; auto mode ligado por engano no início (só leituras, desligado antes de editar) | Diff do `deploy.sh` e do `servico.yml` revisto com `git diff` |
| #30 | #21 | tomascn24-hue | Fandango29 | 27/11 | 4/4 | Agente e à mão; plan mode | Plano corrigido: idempotência por passageiro, preço pago, `CHECK` como igualdade de booleanos, teste do SQL | Diff do deploy.sh, servico.yml e compose revisto; SQL num PostgreSQL descartável |
| #31 | #22 | tomascn24-hue | Fandango29 | 28/11 | 3/3 | Agente e à mão; plan mode | Realm escrito à mão; sem volume; recusado correr a verificação com passwords na sessão do agente | Pelo grupo, com credenciais fora da sessão: `kcadm`, script dos utilizadores duas vezes, registo no browser |
| #33 | #23 | tomascn24-hue | Fandango29 | 28/11 | 6/6 | Agente e à mão; plan mode | Plano corrigido: retirado um teste jsdom do RNF-19 que "passaria sempre"; versões exatas; lockfile num contentor; passos da pipeline | Local (lint, testes, imagem final); browser na metro-dev |
| #38 | #34 | Fandango29 | tomascn24-hue | 28/11 | 5/5 | Agente e à mão; plan mode | O agente descobriu que o Vitest só contava ficheiros importados pelos testes (50%, não 100%) | Ramo descartável falhou a 50% |
| #39 | #35 | Fandango29 | tomascn24-hue | 28/11 | 4/4 | Agente; plan mode | Dois desvios: `httpx` em WARNING (registava o URL com tokens); 500 com o ID de correlação | Ponta a ponta (Core, local) |
| #40 | #32, #36 | Fandango29 | tomascn24-hue | 28/11 | 6/6 | n.r. | n.r. | Local com variáveis falsas; depois do merge: segredos, arranque, reboot da VM |
| #41 | #37 | Fandango29 | tomascn24-hue | 29/11 | 6/6 | n.r. | n.r. | Ponta a ponta local; prova na metro-prod (rollback simulado, duas promoções, SHA sem run recusado) |
| #42 | — | Fandango29 | tomascn24-hue | 29/11 | 1/1 | n.r. | Convenção "acordada pelo grupo" | n.r. |
| #44 | #43 | Fandango29 | tomascn24-hue | 29/11 | 6/6 | n.r. | n.r. | `docker compose config` com ficheiros falsos; erros do `deploy.sh` numa cópia |
| #45 | #9 | bernardoesperanca | tomascn24-hue | 29/11 | 3/3 | n.r. | n.r. | Local só com Core e base, valores falsos |
| #46 | #10 | bernardoesperanca | tomascn24-hue | 29/11 | 3/3 | n.r. | n.r. | Local só com Core e base, valores falsos |
| #47 | #11 | bernardoesperanca | tomascn24-hue | 29/11 | 2/2 | n.r. | n.r. | Local só com Core e base, valores falsos |
| #48 | #12 | bernardoesperanca | tomascn24-hue | 30/11 | 3/3 | n.r. | n.r. | Local só com Core e base, valores falsos |
| #49 | #13 | bernardoesperanca | Fandango29 | 30/11 | 8/8 | n.r. | n.r. | Local com a base real |
| #50 | #14 | bernardoesperanca | Fandango29 | 30/11 | 6/6 | n.r. | n.r. | Local com PostgreSQL real e JWKS de teste |
| #51 | #15 | bernardoesperanca | Fandango29 | 30/11 | 4/4 | n.r. | n.r. | Local com a base real |
| #53 | #52 | bernardoesperanca | Fandango29 | 30/11 | 8/8 | n.r. | n.r. | Prova de que os testes não passam sempre (sem `FOR UPDATE` e `LEAST`; `git diff` vazio no fim) |
| #54 | #16 | bernardoesperanca | Fandango29 | 30/11 | 6/6 | n.r. | n.r. | n.r. (só testes automáticos, incluindo com o RabbitMQ real) |
| #56 | #55 | bernardoesperanca | Fandango29 | 30/11 | 7/7 | n.r. | n.r. | Ponta a ponta com contentores descartáveis, sem compose nem `.env` |
| #57 | — | bernardoesperanca | Fandango29 | 30/11 | 5/6 | n.r. | n.r. | n.r. |
| #62 | #24 | tomascn24-hue | Fandango29 | 30/11 | 6/6 | n.r. | n.r. | `docker compose config` com projeto de teste e variáveis falsas |
| #63 | #25 | tomascn24-hue | Fandango29 | 30/11 | 4/4 | n.r. | n.r. | Testes não passam sempre (sem `FOR UPDATE` e sem o script `02`) |
| #64 | #26 | tomascn24-hue | Fandango29 | 30/11 | 5/5 | n.r. | n.r. | Testes não passam sempre (sem `ON CONFLICT`, sem `FOR SHARE`) |
| #65 | #27 | tomascn24-hue | Fandango29 | 30/11 | 4/4 | n.r. | n.r. | Prova de falha: somar horas de relógio faz falhar 4 testes |
| #66 | #28 | tomascn24-hue | Fandango29 | 30/11 | 5/5 | n.r. | n.r. | Prova de falha (sem filtro por passageiro, sem comparação em UTC) |
| #67 | #59 | tomascn24-hue | Fandango29 | 30/11 | 8/8 | n.r. | n.r. | Prova de falha: `_depois_de_emitir` vazio faz falhar 11 dos 13 testes novos |
| #68 | #29 | tomascn24-hue | Fandango29 | 01/12 | 7/7 | n.r. | n.r. | Manual no portátil, Keycloak real (conta, login, PKCE, storage, RF-51) |
| #69 | #61 | tomascn24-hue | Fandango29 | 01/12 | 8/8 | n.r. | n.r. | Manual no portátil, Keycloak local (compra, repetição, QR, 360 px) |
| #71 | #70 | Fandango29 | tomascn24-hue | 01/12 | 5/5 | n.r. | n.r. | Manual no portátil, Keycloak local (menu e foco, pastilhas, compra, QR no telemóvel, offline, só staff, 360 px) |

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
