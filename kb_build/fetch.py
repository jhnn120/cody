import argparse
import sys
from pathlib import Path

import requests

from .common import load_config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    raw = Path(cfg["raw_dir"])
    raw.mkdir(parents=True, exist_ok=True)

    failed = 0
    for item in cfg["documents"] + [cfg["table"]]:
        target = raw / item["file"]
        url = item.get("file_url") or ""
        if not url:
            if target.exists():
                print(f"[Skip] {target}: file_url 없음, 기존 파일 사용")
            else:
                print(f"[Fail] {target}: file_url 없음. 직접 내려받아 이 이름으로 저장")
                failed += 1
            continue
        try:
            res = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
            res.raise_for_status()
            if res.content[:200].lstrip().lower().startswith((b"<!doctype html", b"<html")):
                raise ValueError("파일이 아니라 HTML 페이지가 내려옴")
            target.write_bytes(res.content)
            print(f"[Pass] {target} ({len(res.content)} bytes)")
        except (requests.RequestException, ValueError) as e:
            print(f"[Fail] {target}: {e}")
            failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
