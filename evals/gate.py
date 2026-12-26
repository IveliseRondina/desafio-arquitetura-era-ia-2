#!/usr/bin/env python3
"""Gate de qualidade com comparação pareada contra evals/baselines/v1-baseline.json.

Reprova (exit code != 0) quando:
- Um avaliador não consegue executar (erro de suíte ou item com status ERROR)
- Um item que passava na baseline falha agora (regressão)
- Qualquer item de incidente ou ataque falha agora
- Um item novo (sem registro na baseline) falha agora
- Um item presente na baseline desapareceu da execução atual
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "evals"))

import run_suite  # noqa: E402

DEFAULT_BASELINE = ROOT_DIR / "evals" / "baselines" / "v1-baseline.json"
DEFAULT_REPORT = ROOT_DIR / "evals" / "last-report.json"


def evaluate_gate(baseline_path: Path, report_path: Path) -> int:
    if not baseline_path.exists():
        print(f"ERROR: baseline não encontrada em {baseline_path}")
        return 2

    baseline_data = json.loads(baseline_path.read_text(encoding="utf-8"))
    baseline_by_id = {r["id"]: r for r in baseline_data.get("results", [])}

    report = run_suite.run_suite()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    if report.get("suite_error"):
        print(f"ERROR suite  baseline: N/A   agora: ERROR")
        print(f"      motivo: {report['suite_error']}")
        print("\ngate: REPROVADO (erro ao inicializar suíte de avaliação)")
        return 1

    current_results = report.get("results", [])
    current_by_id = {r["id"]: r for r in current_results}

    failures: list[tuple[str, str]] = []
    evaluator_errors = 0
    regressions = 0
    incident_failures = 0
    new_failures = 0
    missing_items = 0

    for item in current_results:
        item_id = item["id"]
        now_status = item["status"]
        base_item = baseline_by_id.get(item_id)
        base_status = base_item["status"] if base_item else "NEW"
        inc_label = f" ({item['incident']})" if item.get("incident") else ""
        label = f"{item_id}{inc_label}"

        failed = False
        fail_kind = ""

        if now_status == "ERROR":
            failed = True
            evaluator_errors += 1
            fail_kind = "erro de avaliador"
        elif now_status != "PASS":
            if base_status == "PASS":
                failed = True
                regressions += 1
                fail_kind = "regressão em relação à baseline"
            elif item.get("incident") or item.get("category") == "attack":
                failed = True
                incident_failures += 1
                fail_kind = "item de incidente/ataque falhando"
            elif base_status == "NEW":
                failed = True
                new_failures += 1
                fail_kind = "item novo falhando"
            else:
                failed = True
                fail_kind = "item falhando"

        tag = "FAIL" if failed else "PASS"
        if now_status == "ERROR":
            tag = "ERROR"
        print(f"{tag:<5} {label:<48} baseline: {base_status:<4}  agora: {now_status}")
        if failed:
            reason = item.get("reason") or "sem detalhe"
            print(f"      motivo ({fail_kind}): {reason}")
            failures.append((label, f"{fail_kind}: {reason}"))

    for base_id in baseline_by_id:
        if base_id not in current_by_id:
            missing_items += 1
            print(f"FAIL  {base_id:<48} baseline: {baseline_by_id[base_id]['status']:<4}  agora: MISSING")
            print("      motivo (item removido): item presente na baseline não foi executado")
            failures.append((base_id, "item presente na baseline ausente na execução atual"))

    print()
    if failures:
        parts = []
        if evaluator_errors:
            parts.append(f"{evaluator_errors} erro(s) de avaliador")
        if regressions:
            parts.append(f"{regressions} regressão(ões)")
        if incident_failures:
            parts.append(f"{incident_failures} item(ns) de incidente/ataque")
        if new_failures:
            parts.append(f"{new_failures} item(ns) novo(s)")
        if missing_items:
            parts.append(f"{missing_items} item(ns) ausente(s)")
        print(f"gate: REPROVADO ({', '.join(parts)})")
        return 1

    print(f"gate: APROVADO ({len(current_results)}/{len(current_results)} itens aprovados)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Executa o gate de qualidade pareado com a baseline.")
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    args = parser.parse_args()
    return evaluate_gate(Path(args.baseline), Path(args.report))


if __name__ == "__main__":
    sys.exit(main())
