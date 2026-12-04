"""평가셋 파일의 SHA-256을 data/eval/manifest.json에 기록한다."""
import argparse
import json
from pathlib import Path

from kb_build.common import load_config, sha256, write_json

from .gold import SPLIT_COUNTS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    eval_dir = Path(load_config(ap.parse_args().config)["eval_dir"])
    manifest_path = eval_dir / "manifest.json"
    old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    new = {}
    for split in SPLIT_COUNTS:
        for kind in ("questions", "gold"):
            path = eval_dir / f"{kind}_{split}.jsonl"
            if path.is_file():
                new[path.as_posix()] = sha256(path)
    # 한 번 동결한 eval 정답은 바꿀 수 없다
    key = (eval_dir / "gold_eval.jsonl").as_posix()
    if key in old and old[key] != new.get(key):
        raise SystemExit("[Fail] 동결한 gold_eval.jsonl이 바뀌었음. 원래 파일로 되돌려야 함")
    write_json(manifest_path, new)
    print(f"{len(new)}개 파일 기록: {manifest_path}")


if __name__ == "__main__":
    main()
