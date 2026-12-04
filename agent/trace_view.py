"""python -m agent.trace_view --trace outputs/dry_run/traces/<question_id>.jsonl"""
import argparse
import json

from kb_build.common import read_jsonl


def short(value, limit=120):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def line(s):
    head = f"{s['step']:>2} {s['kind']:<10}"
    if s["kind"] == "question":
        return f"{head} {short(s['text'])}"
    if s["kind"] == "model_call":
        cached = " (cache)" if s["cache_hit"] else ""
        return f"{head} 요청={s['requested']} {s['duration_ms'] / 1000:.1f}s{cached}"
    if s["kind"] == "tool_call":
        return (f"{head} {s['tool']} args={short(s['args'], 80)} 오류={s['error']} "
                f"결과={short(s['result'], 80)}")
    return (f"{head} abstained={s['abstained']} value={s['final_value']} "
            f"citations={s['citations']} {short(s['answer_text'], 80)}")


def main():
    ap = argparse.ArgumentParser(prog="python -m agent.trace_view")
    ap.add_argument("--trace", required=True)
    for span in read_jsonl(ap.parse_args().trace):
        print(line(span))


if __name__ == "__main__":
    main()
