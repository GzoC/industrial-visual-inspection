"""Comparación congelada. Ejecutar desde la raíz del clon."""

import argparse
import csv
import json
import subprocess
from collections import Counter
from pathlib import Path

import cv2

from inspection.cli import evaluate
from inspection.contract import dumps
from inspection.data import digest, new_output, study_inventory
from inspection.model import load, train
from inspection.synthetic import GENERATOR_VERSION, generate
from inspection.vision import read_recipe

HOLDOUT_SEED = 73129
ROOT = Path(__file__).resolve().parents[1]


def audit_csv(out):
    with (out / "inspections.csv").open(encoding="utf8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    events = [json.loads(s) for s in (out / "events.jsonl").read_text(encoding="utf8").splitlines()]
    payload = json.loads(
        (out / "report.html").read_text(encoding="utf8").split('id="payload">')[1].split("</script>")[0]
    )
    summary = json.loads((out / "summary.json").read_text(encoding="utf8"))
    assert payload["summary"] == summary and payload["rows"] == events
    for row, event in zip(rows, events, strict=True):
        for key, value in event.items():
            expected = (
                dumps(value, ensure_ascii=False)
                if isinstance(value, (bool, dict))
                else ""
                if value is None
                else str(value)
            )
            assert row[key] == expected, (event["inspection_id"], key)
    for method, stats in summary["methods"].items():
        matrix = Counter((r["label"], r[method]) for r in rows)
        assert matrix == Counter(
            {
                (label, state): count
                for label, states in stats["matrix"].items()
                for state, count in states.items()
            }
        )
    masks = [float(r["mask_iou"]) for r in rows if r["mask_iou"]]
    assert len(masks) == summary["localization"]["scored"]
    assert abs(sum(masks) / len(masks) - summary["localization"]["mean_iou"]) < 1e-12
    return {
        "methods": summary["methods"],
        "localization": summary["localization"],
        "counts": len(rows),
        "model_id": summary["context"]["model_id"],
    }


def main(out):
    cv2.setNumThreads(1)
    out = new_output(out)
    rows = generate(out / "data", HOLDOUT_SEED)
    study_inventory(rows, require_readable=True, check_masks=True)
    result = {
        "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "seed": HOLDOUT_SEED,
        "generator": GENERATOR_VERSION,
        "manifest_sha256": digest((out / "data/manifest.csv").read_bytes()),
        "methods": {},
    }
    for name, path in [("anterior", None), ("candidato", ROOT / "experiments/nut-surface.json")]:
        recipe = read_recipe(path)
        dest = out / name / "model"
        meta = train([r for r in rows if r.split in ("train", "cal")], recipe, dest, seed=HOLDOUT_SEED)
        result["methods"][name] = {
            "recipe_version": recipe["version"],
            "thresholds": meta["thresholds"],
        }
    for name in result["methods"]:
        dest = out / name / "model"
        model = load(dest)
        for split in ("test", "shift"):
            batch = out / name / split
            evaluate(
                rows, model, batch, split, f"Sintético G{GENERATOR_VERSION} · {name} · {split}", dest
            )
            result["methods"][name][split] = audit_csv(batch)
    (out / "comparison.json").write_text(dumps(result, indent=2, ensure_ascii=False), encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, type=Path)
    main(p.parse_args().out)
