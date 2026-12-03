import csv
import hashlib
import json
from pathlib import Path

import yaml

SOURCE_FIELDS = ("source_url", "license", "retrieved_at")
EXCLUDED_DIRS = ("index", "invalid_cases")


def load_config(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hashed_files(kb_dir):
    """manifest.json에 기록할 파일(경로순). index/, invalid_cases/, manifest.json 제외."""
    kb_dir = Path(kb_dir)
    found = []
    for path in kb_dir.rglob("*"):
        rel = path.relative_to(kb_dir)
        if path.is_file() and rel.parts[0] not in EXCLUDED_DIRS \
                and rel.as_posix() != "manifest.json" and not path.name.startswith("."):
            found.append(rel.as_posix())
    return sorted(found)


def write_text(path, text):
    Path(path).write_bytes(text.encode("utf-8"))  # 줄바꿈을 \n으로 고정


def write_json(path, obj):
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path, rows):
    write_text(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)
