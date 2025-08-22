#!/usr/bin/env python3
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SRC_PATH = DATA_DIR / "tr-en.json"


def load_json(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def to_dict_format(payload) -> dict[str, str]:
    # Accept list of {tr, en} or already dict
    out: dict[str, str] = {}
    if isinstance(payload, list):
        for it in payload:
            if not isinstance(it, dict):
                continue
            tr = (it.get("tr") or "").strip()
            en = (it.get("en") or "").strip()
            if tr and en:
                out.setdefault(tr, en)
    elif isinstance(payload, dict):
        # normalize keys/values to str and strip
        for k, v in payload.items():
            tr = (str(k) if k is not None else "").strip()
            en = (str(v) if v is not None else "").strip()
            if tr and en:
                out.setdefault(tr, en)
    else:
        raise ValueError("Unsupported input structure. Expect list[{tr,en}] or {tr: en}")
    return out


def reverse_map(m: dict[str, str]) -> dict[str, str]:
    r: dict[str, str] = {}
    for tr, en in m.items():
        r.setdefault(en, tr)
    return r


def main():
    ap = argparse.ArgumentParser(description="Convert data/tr-en.json to dict format and optionally reverse it")
    ap.add_argument("--input", type=Path, default=SRC_PATH, help="Input JSON path (default: data/tr-en.json)")
    ap.add_argument("--output", type=Path, default=SRC_PATH, help="Output JSON path (default: overwrite input)")
    ap.add_argument("--backup", action="store_true", help="Write a .bak backup next to the output before overwriting")
    ap.add_argument("--reverse", action="store_true", help="Also write reversed map as <output>.rev.json (en->tr)")
    args = ap.parse_args()

    payload = load_json(args.input)
    if payload is None:
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    out_map = to_dict_format(payload)

    if args.backup and args.output.exists():
        bak = args.output.with_suffix(args.output.suffix + ".bak")
        shutil.copy2(args.output, bak)
        print(f"Backup written: {bak}")

    save_json(args.output, out_map)
    print(f"Wrote dict map with {len(out_map)} entries to {args.output}")

    if args.reverse:
        rev_path = args.output.with_suffix(args.output.suffix.replace('.json', '') + ".rev.json")
        save_json(rev_path, reverse_map(out_map))
        print(f"Wrote reversed map to {rev_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
