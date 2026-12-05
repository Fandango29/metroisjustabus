# Métricas do processo

Dados para a análise crítica do relatório (parte 8). Duas fontes: `tarefas.csv` (uma linha por tarefa) e `pipeline.md` (gerado a partir do histórico de execuções do GitHub).

## Como foram obtidos (importante para a parte 8)

O registo contínuo das tarefas **falhou**: não se foi escrevendo no dia em que cada tarefa fechava. As linhas de `tarefas.csv` foram **reconstruídas a 05/12/2026** a partir do plano de tarefas e do GitHub (`dados/issues.json`, `dados/prs.json`, `dados/runs.json`). Por isso:

- não há horas de início e de fim, por isso não se mede a duração das tarefas: o esforço vê-se pelas `iteracoes` e pelo `retrabalho`, e é descrito por pessoa na parte 9 do relatório;
- as notas sobre defeitos apanhados por humanos vêm da memória de quem supervisionou, não de um registo da altura;
- o número de prompts por tarefa não existe; a coluna `iteracoes` conta PRs.

## `tarefas.csv`

A justificação dos `defeitos_revisao` está na secção 8.5 do relatório (`docs/relatorio/08-analise-critica.md`). Já não há coluna `notas` nem ficheiro `notas.md`.

| Coluna | Significado |
| --- | --- |
| `tarefa` | Número da issue (`a;b` se a tarefa fecha várias). `—` se não há issue |
| `semana` | `S1` a `S4`, a do plano |
| `descricao` | O que se fez (a do plano) |
| `requisitos` | IDs cobertos, separados por `;` |
| `responsavel` | Quem supervisionou. É o autor do PR (pode diferir do que o plano previa) |
| `agente` | `Claude Code` nas tarefas de código e de documentos; `—` se não houve agente |
| `pr` | PR(s) que fecham ou referem a issue (`Closes`/`Refs #N` no corpo, ou o ramo), separados por `;`. Vazio se não há |
| `iteracoes` | Número de PRs da tarefa (o principal mais os de correção) |
| `autonomia` | Ver a regra abaixo. `—` sem PR |
| `defeitos_pipeline` | Execuções com `conclusion=failure` no ramo do PR antes do merge, mais as falhas na `main` atribuídas à tarefa |
| `defeitos_revisao` | Problemas apanhados por humanos (plano, revisão ou teste manual), a partir das notas de quem supervisionou; a justificação, tarefa a tarefa, está na secção 8.5 do relatório |
| `retrabalho` | PRs de correção posteriores ao merge; `0` se nenhum |

### Regra da autonomia (fixa)

- **alta**: sem falhas de pipeline, sem defeitos de revisão e sem retrabalho;
- **media**: falhas ou defeitos corrigidos no próprio PR;
- **baixa**: precisou de retrabalho num PR posterior.

### Atribuição das falhas

- Falha num ramo: à tarefa do PR com esse ramo.
- Falha na `main`: à tarefa do último PR integrado nos 30 minutos anteriores (critério mecânico). Sem PR nesse intervalo fica por atribuir (a falha de `Promover para produção` de 02/12 às 22:48 e as de 05/11 não estão em nenhuma tarefa).
- O ramo `teste/34-cobertura-abaixo` falhou de propósito, para provar o limite de cobertura: não conta como defeito.
- Os dados só guardam as últimas execuções listadas e só o resultado global de cada uma, não os jobs.

## `pipeline.md` e figuras

Gerados por `analisar.py` (só biblioteca padrão e matplotlib). Não editar à mão.

```bash
gh run list --limit 500 --json workflowName,conclusion,createdAt,updatedAt,headBranch,headSha,event,databaseId,displayTitle,status > metricas/dados/runs.json
gh pr list --state all --limit 200 --json number,title,body,author,headRefName,createdAt,mergedAt,state > metricas/dados/prs.json
gh issue list --state all --limit 200 --json number,title,state,assignees,createdAt,closedAt > metricas/dados/issues.json
python metricas/analisar.py
```

Escreve `metricas/pipeline.md` e os gráficos em `docs/relatorio/figuras/` (`pipeline-*.png` e `tarefas-*.png`).
