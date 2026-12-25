"""Write consented user designs where tools/train.py build reads them.

    .venv/Scripts/python.exe tools/export_training.py

Rewrites synthetic_users.jsonl (recipes) and user_drawings/ (uploaded drawings) from the
database on every run, so a withdrawn consent disappears from the next training set too.
Run it right before every `train.py build`. Output stays in output/, which git ignores.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def eval_prompts() -> set[str]:
    """The measuring set must stay unseen, or the next score means nothing."""
    import json

    data = json.loads((ROOT / "tools" / "ai_eval_prompts.json").read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else data["prompts"]
    return {" ".join(str(r["prompt"]).lower().split()) for r in rows}


def export(out: Path, *, include_providers: bool = False, dxf: bool = True) -> Counter:
    import training_data as td

    owners = td.consenting_owners()
    held_out = eval_prompts()
    rows = td.all_rows()  # read first: a failed read must not wipe the last export
    out.mkdir(parents=True, exist_ok=True)
    drawings = out / "user_drawings"
    drawings.mkdir(exist_ok=True)
    for old in drawings.glob("*"):
        if re.fullmatch(r"[0-9a-f-]{36}\.(svg|dxf)", old.name) or old.name == "drawings.jsonl":
            old.unlink()
    counts: Counter = Counter()
    examples, index = [], []
    for row in rows:
        if row.get("consent_version") != td.CONSENT_VERSION or row.get("owner_hash") not in owners:
            counts["no_current_consent"] += 1
            continue
        if not include_providers and not td.own_source(str(row.get("source"))):
            counts["provider_or_unknown"] += 1
            continue
        if " ".join(str(row.get("prompt") or "").lower().split()) in held_out:
            counts["evaluation_prompt"] += 1
            continue
        label, _ = td.quality_label(row)
        counts[label] += 1
        if label == "good":
            examples.append(td.dumps(td.to_example(row)))
        if label != "rejected" and row.get("svg"):
            name = str(row["id"])
            (drawings / f"{name}.svg").write_text(row["svg"], encoding="utf-8")
            files = [f"{name}.svg"]
            if dxf:
                try:
                    from dxf_export import svg_bytes_to_dxf

                    (drawings / f"{name}.dxf").write_bytes(svg_bytes_to_dxf(row["svg"].encode("utf-8")))
                    files.append(f"{name}.dxf")
                except Exception:
                    counts["dxf_failed"] += 1
            index.append(td.dumps({"id": name, "prompt": row.get("prompt"), "source": row.get("source"), "files": files}))
    (out / "synthetic_users.jsonl").write_text("".join(line + "\n" for line in examples), encoding="utf-8")
    (drawings / "drawings.jsonl").write_text("".join(line + "\n" for line in index), encoding="utf-8")
    return counts


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default=str(ROOT / "output" / "train"))
    p.add_argument("--include-providers", action="store_true",
                   help="also export designs written by Claude/ChatGPT or an unknown client (check their terms first)")
    p.add_argument("--local", action="store_true", help="read local test data instead of Supabase")
    args = p.parse_args()
    import server  # noqa: F401  (loads .env)
    from persist.env import uses_supabase_app_db

    if not uses_supabase_app_db() and not args.local:
        print("Supabase settings are missing, so there is nothing to export. Use --local for local test data.")
        return 1
    for key, n in sorted(export(Path(args.out), include_providers=args.include_providers).items()):
        print(f"{key}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
