"""Archive a source-reviewed scanner observation without overwriting prior evidence."""

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path


def record(item, root):
    fields = ("case_id", "engine_version", "engine_sha", "old_sha", "new_sha",
              "ascend_sha", "scenario", "profile", "stage", "kind", "symbol",
              "actual", "expected", "reason", "reason_status", "evidence")
    for field in fields:
        if field != "evidence" and not (isinstance(item.get(field), str) and item[field].strip()):
            raise ValueError(f"Missing or empty text field: {field}")
    for field in ("engine_sha", "old_sha", "new_sha", "ascend_sha"):
        if not re.fullmatch(r"[a-f0-9]{40}", item[field]):
            raise ValueError(f"Expected full Git SHA: {field}")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", item["engine_version"]):
        raise ValueError("Expected numeric engine version")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,95}", item["case_id"]):
        raise ValueError("Expected a stable lowercase case ID")
    if item["stage"] not in {"scan-review", "implementation", "review", "ci"}:
        raise ValueError("Invalid discovery stage")
    if item["kind"] not in {"false_positive", "false_negative", "incorrect_evidence", "analysis_gap"}:
        raise ValueError("Invalid feedback kind")
    if item["reason_status"] not in {"verified", "hypothesis", "unknown"}:
        raise ValueError("Invalid reason status")
    if not isinstance(item["evidence"], list) or not item["evidence"] or not all(
        isinstance(x, str) and x.strip() for x in item["evidence"]
    ):
        raise ValueError("Expected nonempty list of evidence references")
    data = (json.dumps(item, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    directory = root / item["engine_version"] / item["case_id"]
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / (hashlib.sha256(data).hexdigest()[:20] + ".json")
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as temp:
        path = Path(temp.name)
        try:
            temp.write(data)
        except BaseException:
            temp.close()
            path.unlink(missing_ok=True)
            raise
    try:
        if dest.exists() and dest.read_bytes() != data:
            raise ValueError(f"Conflicting record: {dest}")
        os.replace(path, dest)
    finally:
        path.unlink(missing_ok=True)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observation", type=Path)
    parser.add_argument("--root", type=Path, help="Override the feedback archive directory")
    args = parser.parse_args()
    codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    root = args.root or Path(os.environ.get("MAIN2MAIN_FEEDBACK_ROOT") or codex / "scanner-feedback")
    print(record(json.loads(args.observation.read_text(encoding="utf-8-sig")), root.resolve()))
