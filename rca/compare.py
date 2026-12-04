"""python -m rca.compare --before ... --after ... --fixlog ... --output outputs/rca"""
import argparse
import json
from collections import Counter
from pathlib import Path

from kb_build.common import read_csv, write_json

from .common import CAUSES, read_rows


def load_run(run, analysis):
    metrics = json.loads((run / "eval_metrics.json").read_text(encoding="utf-8"))
    failed = {r["question_id"] for r in read_csv(run / "failures.csv")[1]}
    count = Counter(r["root_cause"] for r in analysis)
    overall = metrics["overall"]
    summary = {"answer_accuracy": overall["answer_accuracy"],
               "groundedness": overall["groundedness"],
               "calc_accuracy": overall.get("calc_accuracy"),
               "by_qtype": metrics["by_qtype"],
               "failures_by_cause": {c: count[c] for c in CAUSES}}
    return metrics, failed, summary


def main():
    ap = argparse.ArgumentParser(prog="python -m rca.compare")
    for name in ("--before", "--after", "--fixlog", "--output"):
        ap.add_argument(name, required=True)
    args = ap.parse_args()
    before, after, out = Path(args.before), Path(args.after), Path(args.output)

    rows_before = [r for r in read_rows(out / "failure_analysis.csv") if r["split"] == "eval"]
    rows_after = read_rows(out / "failure_analysis_after.csv")
    m_before, failed_before, s_before = load_run(before, rows_before)
    m_after, failed_after, s_after = load_run(after, rows_after)
    recorded = json.loads((before / "eval_run_before.json").read_text(encoding="utf-8"))

    classified = {r["question_id"] for r in rows_before if r["root_cause"] in CAUSES}
    gates = [
        {"name": "rca_coverage", "passed": failed_before <= classified},
        {"name": "comparison_valid",
         "passed": m_before["gold_sha256"] == m_after["gold_sha256"] == recorded["gold_sha256"]
         and all(set(s["failures_by_cause"]) == set(CAUSES) for s in (s_before, s_after))},
    ]
    targets = {r["root_cause"].strip() for r in read_csv(args.fixlog)[1]}
    result = {
        "before": s_before, "after": s_after,
        "regressions": sorted(failed_after - failed_before),
        "gates": gates,
        "improvement": {
            "accuracy_not_lower": s_after["answer_accuracy"] >= s_before["answer_accuracy"],
            "reduced_causes": [c for c in CAUSES if c in targets
                               and s_after["failures_by_cause"][c]
                               < s_before["failures_by_cause"][c]]},
        "passed": all(g["passed"] for g in gates),
    }
    write_json(out / "compare_summary.json", result)
    print(f"정답률 {s_before['answer_accuracy']} → {s_after['answer_accuracy']}")
    print(f"회귀: {result['regressions']}")
    for g in gates:
        print(f"gate {g['name']}: passed={g['passed']}")
    print(f"passed={result['passed']} → {(out / 'compare_summary.json').as_posix()}")


if __name__ == "__main__":
    main()
