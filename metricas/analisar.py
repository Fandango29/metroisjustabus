"""Métricas da pipeline e das tarefas (#121).

Lê metricas/dados/runs.json e metricas/tarefas.csv; escreve metricas/pipeline.md
e os gráficos PNG em docs/relatorio/figuras/. Só biblioteca padrão e matplotlib.

    python metricas/analisar.py
"""
import csv
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = Path(__file__).resolve().parent
FIGURAS = RAIZ.parent / "docs" / "relatorio" / "figuras"
# Paleta Okabe-Ito (distinguível por daltónicos)
AZUL, LARANJA, VERDE, VERMELHO, CINZA = "#0072B2", "#E69F00", "#009E73", "#D55E00", "#999999"
PROMOCOES = {"Promover para produção", "Arranque da produção", "Rollback da produção"}


def instante(texto):
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def percentil(valores, p):
    v = sorted(valores)
    if not v:
        return 0.0
    k = (len(v) - 1) * p
    i = int(k)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (k - i)


def semana(texto):
    d = instante(texto).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def guardar(fig, nome):
    FIGURAS.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(FIGURAS / nome, dpi=150)
    plt.close(fig)


def tabela(cabecalho, linhas):
    out = ["| " + " | ".join(cabecalho) + " |", "| " + " | ".join("---" for _ in cabecalho) + " |"]
    out += ["| " + " | ".join(str(c) for c in l) + " |" for l in linhas]
    return "\n".join(out)


def main():
    runs = json.loads((RAIZ / "dados" / "runs.json").read_text(encoding="utf-8"))
    for r in runs:
        r["min"] = (instante(r["updatedAt"]) - instante(r["createdAt"])).total_seconds() / 60
    concluidas = [r for r in runs if r["conclusion"] in ("success", "failure")]
    nomes = sorted({r["workflowName"] for r in concluidas})

    linhas, duracoes = [], {}
    for n in nomes:
        rs = [r for r in concluidas if r["workflowName"] == n]
        f = sum(r["conclusion"] == "failure" for r in rs)
        d = [r["min"] for r in rs]
        duracoes[n] = d
        linhas.append([n, len(rs), len(rs) - f, f, f"{100 * f / len(rs):.1f}%",
                       f"{statistics.median(d):.1f}", f"{percentil(d, 0.9):.1f}"])
    total_f = sum(r["conclusion"] == "failure" for r in concluidas)
    linhas.append(["**Total**", len(concluidas), len(concluidas) - total_f, total_f,
                   f"{100 * total_f / len(concluidas):.1f}%", "", ""])

    # Deploys em dev: execuções com sucesso dos CI/CD de serviço na main (só aí corre o deploy-dev)
    dev = [r for r in concluidas if r["workflowName"].startswith("CI/CD") and r["headBranch"] == "main"
           and r["event"] == "push"]
    dev_ok = sum(r["conclusion"] == "success" for r in dev)
    prod = [r for r in concluidas if r["workflowName"] in PROMOCOES]
    cont = Counter((r["workflowName"], r["conclusion"]) for r in prod)
    linhas_prod = [[n, cont[(n, "success")], cont[(n, "failure")]] for n in sorted(PROMOCOES)]

    por_sem = defaultdict(lambda: [0, 0])
    for r in concluidas:
        s = semana(r["createdAt"])
        por_sem[s][0] += 1
        por_sem[s][1] += r["conclusion"] == "failure"
    semanas = sorted(por_sem)
    falhas = [r for r in concluidas if r["conclusion"] == "failure"]

    md = ["# Métricas da pipeline", "",
          "Gerado por `python metricas/analisar.py` a partir de `metricas/dados/runs.json` "
          f"({len(runs)} execuções, de {min(r['createdAt'] for r in runs)[:10]} a "
          f"{max(r['createdAt'] for r in runs)[:10]}). Não editar à mão.", "",
          "A duração é `updatedAt − createdAt` da execução (inclui a espera por um runner). "
          "Contam-se só as execuções terminadas com sucesso ou falha.", "",
          "## Por workflow", "",
          tabela(["Workflow", "Execuções", "Sucesso", "Falha", "Taxa de falha", "Duração mediana (min)", "p90 (min)"], linhas),
          "", "## Deploys em dev", "",
          f"Os deploys em dev são o job `deploy-dev`, que só corre nas execuções `CI/CD*` na `main`. "
          f"Os dados não trazem os jobs, por isso contam-se as execuções desses workflows na `main` por `push`: "
          f"**{len(dev)}**, das quais **{dev_ok}** com sucesso e **{len(dev) - dev_ok}** com falha (falha em qualquer job, não só no deploy).",
          "", "## Produção", "",
          tabela(["Workflow", "Com sucesso", "Com falha"], linhas_prod), "",
          "Os dados não dizem o serviço nem o SHA de cada promoção, nem se a falha foi uma prova de falha "
          "(`simular_falha`) pedida de propósito. O número de rollbacks automáticos não aparece aqui: "
          "fica no `historico-promocoes.jsonl` da VM, que não faz parte destes dados.", "",
          "## Falhas por semana", "",
          "Semanas ISO (segunda-feira indicada). As semanas S1 a S4 do plano não coincidem com semanas de calendário.", "",
          tabela(["Semana (segunda)", "Execuções", "Falhas", "Taxa"],
                 [[s, por_sem[s][0], por_sem[s][1], f"{100 * por_sem[s][1] / por_sem[s][0]:.1f}%"] for s in semanas]),
          "", "## Execuções falhadas", "",
          tabela(["Data (UTC)", "Workflow", "Ramo"], [[r["createdAt"][:16].replace("T", " "), r["workflowName"], r["headBranch"]]
                                                       for r in sorted(falhas, key=lambda x: x["createdAt"])]), ""]
    (RAIZ / "pipeline.md").write_text("\n".join(md), encoding="utf-8")

    # Gráfico 1: execuções e falhas por semana
    fig, ax = plt.subplots(figsize=(7, 3.8))
    x = range(len(semanas))
    ax.bar(x, [por_sem[s][0] - por_sem[s][1] for s in semanas], color=AZUL, label="Sucesso")
    ax.bar(x, [por_sem[s][1] for s in semanas], bottom=[por_sem[s][0] - por_sem[s][1] for s in semanas],
           color=VERMELHO, label="Falha")
    ax.set_xticks(list(x), semanas, rotation=30, ha="right")
    ax.set_ylabel("Execuções")
    ax.set_title("Execuções da pipeline por semana")
    ax.legend(frameon=False)
    guardar(fig, "pipeline-execucoes-por-semana.png")

    # Gráfico 2: duração por workflow
    ns = [n for n in nomes if len(duracoes[n]) >= 2]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.boxplot([duracoes[n] for n in ns], vert=False, tick_labels=ns, showfliers=True)
    ax.set_xlabel("Duração (min)")
    ax.set_title("Duração das execuções por workflow")
    guardar(fig, "pipeline-duracao-por-workflow.png")

    # Gráfico 3: promoções em produção por semana
    ps = sorted({semana(r["createdAt"]) for r in prod})
    fig, ax = plt.subplots(figsize=(7, 3.8))
    base = [0] * len(ps)
    for nome, cor in (("Promover para produção", AZUL), ("Arranque da produção", VERDE), ("Rollback da produção", LARANJA)):
        v = [sum(1 for r in prod if r["workflowName"] == nome and semana(r["createdAt"]) == s and r["conclusion"] == "success") for s in ps]
        ax.bar(range(len(ps)), v, bottom=base, color=cor, label=nome + " (sucesso)")
        base = [a + b for a, b in zip(base, v)]
    vf = [sum(1 for r in prod if semana(r["createdAt"]) == s and r["conclusion"] == "failure") for s in ps]
    ax.bar(range(len(ps)), vf, bottom=base, color=VERMELHO, label="Falha")
    ax.set_xticks(range(len(ps)), ps, rotation=30, ha="right")
    ax.set_ylabel("Execuções")
    ax.set_title("Workflows de produção por semana")
    ax.legend(frameon=False, fontsize=8)
    guardar(fig, "pipeline-promocoes-producao.png")

    # Gráficos das tarefas
    with open(RAIZ / "tarefas.csv", encoding="utf-8", newline="") as f:
        tarefas = list(csv.DictReader(f))
    com_pr = [t for t in tarefas if t["pr"]]

    sems = sorted({t["semana"] for t in com_pr})
    fig, ax = plt.subplots(figsize=(6, 3.8))
    base = [0] * len(sems)
    for nivel, cor in (("alta", VERDE), ("media", LARANJA), ("baixa", VERMELHO)):
        v = [sum(1 for t in com_pr if t["semana"] == s and t["autonomia"] == nivel) for s in sems]
        ax.bar(sems, v, bottom=base, color=cor, label=nivel)
        base = [a + b for a, b in zip(base, v)]
    ax.set_ylabel("Tarefas com PR")
    ax.set_title("Autonomia do agente por semana")
    ax.legend(frameon=False)
    guardar(fig, "tarefas-autonomia-por-semana.png")

    pessoas = sorted({t["responsavel"] for t in com_pr})
    dp = [sum(int(t["defeitos_pipeline"] or 0) for t in com_pr if t["responsavel"] == p) for p in pessoas]
    dr = [sum(int(t["defeitos_revisao"] or 0) for t in com_pr if t["responsavel"] == p) for p in pessoas]
    fig, ax = plt.subplots(figsize=(6, 3.8))
    larg = 0.38
    ax.bar([i - larg / 2 for i in range(len(pessoas))], dp, larg, color=AZUL, label="Apanhados pela pipeline")
    ax.bar([i + larg / 2 for i in range(len(pessoas))], dr, larg, color=LARANJA, label="Apanhados na revisão")
    ax.set_xticks(range(len(pessoas)), pessoas)
    ax.set_ylabel("Defeitos")
    ax.set_title("Defeitos da pipeline e da revisão por responsável")
    ax.legend(frameon=False)
    guardar(fig, "tarefas-defeitos-por-pessoa.png")
    print("escrito: metricas/pipeline.md e", len(list(FIGURAS.glob("*.png"))), "figuras")


if __name__ == "__main__":
    main()
