import csv
import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest

from inspection.data import Sample, check_splits, fitting_rows, manifest, write_image, write_manifest
from inspection.evaluation import balance
from inspection.model import independent, load
from inspection.run import mask_iou
from inspection.synthetic import render
from inspection.vision import ACCEPT, INVALID, REJECT, REVIEW, decision, fuse, observe, read_recipe


def cli(*args, ok=True):
    p = subprocess.run(
        [sys.executable, "-m", "inspection.cli", *map(str, args)],
        capture_output=True,
        text=True,
        errors="replace",
    )
    assert (p.returncode == 0) == ok, p.stdout + p.stderr
    return p


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    root = tmp_path_factory.mktemp("ensayo") / "demo"
    cli("demo", "--out", root)
    return root


def read_events(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


@pytest.mark.parametrize("value,state", [(0.99, ACCEPT), (1, REVIEW), (1.999, REVIEW), (2, REJECT)])
def test_threshold_boundaries(value, state):
    assert decision(value, [1, 2], "senal")[0] == state


def test_rule_precedence():
    r = read_recipe()
    assert observe(None, r).stop == (INVALID, "archivo_ilegible")
    assert observe(np.zeros((192, 192, 3), np.uint8), r).stop == (INVALID, "iluminacion")
    empty, _ = render(1729, 42, 0, condition="vacia")
    assert observe(empty, r).stop == (REJECT, "pieza_ausente")
    for cond, result in [
        ("desenfoque", (INVALID, "desenfoque_o_soporte_sin_textura")),
        ("sobreexpuesta", (INVALID, "iluminacion")),
        ("desplazada", (REVIEW, "fuera_de_posicion")),
    ]:
        assert observe(render(1729, 42, 0, condition=cond)[0], r).stop == result
    assert fuse((REVIEW, "g"), (REJECT, "a")) == (REJECT, "a")
    assert fuse((REJECT, "g"), (REJECT, "a")) == (REJECT, "g")


def test_seed_variants_and_shortcut_controls():
    a, _ = render(77, 4, 1)
    assert np.array_equal(a, render(77, 4, 1)[0])
    assert not np.array_equal(a, render(77, 4, 0)[0])
    for defect in ("muesca", "marca"):
        b, mask = render(77, 4, 1, defect)
        assert mask.any() and b.shape == a.shape and b.dtype == a.dtype
        assert np.array_equal(b[mask == 0], a[mask == 0])
        assert np.any(b[mask > 0] != a[mask > 0])


def test_alignment_preserves_face_and_returns_map_to_camera(tmp_path):
    from inspection.vision import project

    recipe = read_recipe()
    image, _ = render(921, 21, 0, "marca")
    before = observe(image, recipe)
    moved = cv2.warpAffine(
        image, np.float32([[1, 0, 5], [0, 1, -3]]), (192, 192), borderMode=cv2.BORDER_REPLICATE
    )
    after = observe(moved, recipe)
    assert before.stop is None and after.stop is None
    np.testing.assert_allclose(np.subtract(after.offset, before.offset), (5, -3), atol=1e-5)
    np.testing.assert_allclose(after.patches[4:-4, 4:-4], before.patches[4:-4, 4:-4], atol=0.01)
    flipped = observe(cv2.flip(image, 0), recipe)
    assert not np.allclose(flipped.patches[4:-4, 4:-4], before.patches[4:-4, 4:-4])
    grid = np.zeros((24, 24), np.float32)
    grid[8, 12] = 2
    original = project(grid, before)
    projected = project(grid, after)
    y, x = np.where(original > 1)
    yy, xx = np.where(projected > 1)
    np.testing.assert_array_equal(xx, x + 5)
    np.testing.assert_array_equal(yy, y - 3)
    path = tmp_path / "mask.png"
    write_image(path, (projected > 1).astype("uint8") * 255)
    assert mask_iou(path, after, projected, 1, moved) == 1.0


def test_partitions_and_held_out_groups(tmp_path):
    rows = [Sample(tmp_path / str(i), "conforme", f"P{i // 2}", f"L{i // 4}") for i in range(24)]
    result = fitting_rows(rows, "lot")
    assert {r.split for r in result} == {"train", "cal"}
    check_splits(result, "lot")
    collision = replace(
        result[0], path=tmp_path / "other", split="train" if result[0].split == "cal" else "cal"
    )
    with pytest.raises(ValueError, match="Fuga"):
        check_splits([*result, collision])
    with pytest.raises(ValueError, match="Fuga"):
        check_splits([*result, replace(collision, piece="otra")], "lot")


def test_independent_export_balance(demo):
    model = load(demo / "model")[0]
    for split in ("test", "shift"):
        out = demo / split
        with (out / "inspections.csv").open(encoding="utf8", newline="") as stream:
            csv_rows = list(csv.DictReader(stream))
        events = read_events(out / "events.jsonl")
        html = (out / "report.html").read_text(encoding="utf8")
        raw = html.split('id="payload">', 1)[1].split("</script>", 1)[0]
        panel = json.loads(raw)
        summary = json.loads((out / "summary.json").read_text(encoding="utf8"))
        assert panel["rows"] == events and panel["summary"] == summary
        assert len({e["inspection_id"] for e in events}) == len(csv_rows) == 60
        for c, e in zip(csv_rows, events, strict=True):
            assert all(
                c[k]
                == (
                    ""
                    if v is None
                    else json.dumps(v, ensure_ascii=False)
                    if isinstance(v, (dict, bool))
                    else str(v)
                )
                for k, v in e.items()
            )
            assert e["model_id"] == model["model_id"] and e["thresholds"] == model["thresholds"]
            for key in ("original", "overlay", "heatmap"):
                if e[key]:
                    assert (out / e[key]).is_file()
        for method in ("classic", "anomaly", "final"):
            counts = Counter((r["label"], r[method]) for r in csv_rows)
            stats = summary["methods"][method]
            assert all(
                n == counts[label, state]
                for label, states in stats["matrix"].items()
                for state, n in states.items()
            )
            for key, label, state in [
                ("escape", "defectuosa", ACCEPT),
                ("false_reject", "conforme", REJECT),
            ]:
                assert stats[key]["n"] == counts[label, state]
                assert stats[key]["d"] == sum(r["label"] == label for r in csv_rows)
            for key, states in [
                ("coverage", {ACCEPT, REJECT}),
                ("invalid", {INVALID}),
                ("review", {REVIEW}),
            ]:
                assert stats[key]["n"] == sum(r[method] in states for r in csv_rows)
                assert stats[key]["d"] == len(csv_rows)
        assert summary["localization"]["masks_supplied"] == 28
        assert any(r["final"] == ACCEPT and r["label"] == "conforme" for r in events)
        assert any(r["final"] == REJECT and r["defect"] == "muesca" for r in events)


def test_no_auto_and_no_denominator():
    report = balance([{"label": "conforme", "final": REVIEW, "final_reason": "limite"}], "final")
    assert report["coverage"] == {"n": 0, "d": 1, "rate": 0}
    assert report["escape"] == {"n": 0, "d": 0, "rate": None}


def test_seed_reproduces_frozen_model_in_new_process(demo, tmp_path):
    output = tmp_path / "repeat"
    cli("train", "--manifest", demo / "dataset/manifest.csv", "--out", output)
    assert load(output)[0]["model_id"] == load(demo / "model")[0]["model_id"]


def test_own_photos_cli(tmp_path):
    good, incoming = tmp_path / "conformes", tmp_path / "sin-etiquetas"
    good.mkdir()
    incoming.mkdir()
    for i in range(16):
        write_image(good / f"x-{i * 19}.png", render(33, i, 0)[0])
    path = incoming / "foto arbitraria.png"
    write_image(path, render(33, 508, 1)[0])
    shutil.copyfile(path, incoming / "supuesto_defecto.png")
    (incoming / "danada.jpg").write_bytes(b"damaged input")
    before = {
        p: hashlib.sha256(p.read_bytes()).hexdigest() for p in [*good.iterdir(), *incoming.iterdir()]
    }
    cli("validate-data", "--good", good)
    cli("validate-data", "--good", incoming, ok=False)
    model, out = tmp_path / "frozen", tmp_path / "inspected"
    cli("train", "--good", good, "--out", model)
    cli("inspect", "--model", model, "--input", incoming, "--out", out)
    events = read_events(out / "events.jsonl")
    assert len(events) == 3 and all(not r["label"] for r in events)
    assert events[0]["final"] == INVALID and events[0]["final_reason"] == "archivo_ilegible"
    assert events[1]["final"] == events[2]["final"]
    assert events[1]["anomaly_score"] == events[2]["anomaly_score"]
    cli("inspect", "--model", model, "--input", incoming, "--out", incoming, ok=False)
    cli("inspect", "--model", model, "--input", incoming, "--out", incoming / "sub", ok=False)
    cli("inspect", "--model", model, "--input", incoming, "--out", out, ok=False)
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() == value for p, value in before.items())
    labelled = tmp_path / "lote.csv"
    write_manifest(
        labelled, [Sample(path, "conforme", "P1", "L1", "S1", captured_at="2026-01-15T08:10:00-03:00")]
    )
    cli("evaluate", "--model", model, "--manifest", labelled, "--out", tmp_path / "eval")
    event = read_events(tmp_path / "eval" / "events.jsonl")[0]
    assert event["capture_clock"] == "manifest" and event["process_clock"] == "sistema_UTC"
    assert event["captured_at"] != event["processed_at"] and event["piece"] == "P1"
    example = Path(__file__).resolve().parents[1] / "examples" / "count_events.py"
    consumer = subprocess.check_output([sys.executable, str(example), str(out / "events.jsonl")])
    assert sum(json.loads(consumer)["por_lote"]["(sin lote)"].values()) == 3


def test_frozen_model_and_content_leakage(demo, tmp_path):
    m = load(demo / "model")[0]
    rows = manifest(demo / "dataset" / "manifest.csv")
    train_row = next(r for r in rows if r.split == "train")
    other = tmp_path / "renamed.png"
    shutil.copyfile(train_row.path, other)
    with pytest.raises(ValueError, match="Fuga"):
        independent([Sample(other, "conforme")], m)
    with pytest.raises(ValueError, match="piece"):
        independent([replace(rows[-1], piece=train_row.piece)], m)
    target = tmp_path / "alterado"
    shutil.copytree(demo / "model", target)
    m["thresholds"]["anomaly"][0] += 0.1
    (target / "model.json").write_text(json.dumps(m), encoding="utf8")
    with pytest.raises(ValueError, match="alterado"):
        load(target)


def test_mvtec_fixture_keeps_official_test(tmp_path):
    root = tmp_path / "metal_nut"
    for d in ("train/good", "test/good", "test/scratch", "ground_truth/scratch"):
        (root / d).mkdir(parents=True)
    for i in range(12):
        write_image(root / "train/good" / f"{i:03}.png", 255 - render(17, i, 0)[0])
    write_image(root / "test/good/000.png", 255 - render(17, 44, 0)[0])
    image, mask = render(17, 45, 0, "marca")
    write_image(root / "test/scratch/000.png", 255 - image)
    write_image(root / "ground_truth/scratch/000_mask.png", mask)
    imp = tmp_path / "import"
    cli("import-mvtec", "--root", root, "--out", imp)
    mf = imp / "manifest.csv"
    cli("validate-data", "--manifest", mf)
    rows = manifest(mf)
    assert all(r.path.is_relative_to(root / "train") == (r.split in {"train", "cal"}) for r in rows)
    cli("train", "--manifest", mf, "--recipe", imp / "recipe.json", "--out", tmp_path / "model")
    cli("evaluate", "--manifest", mf, "--model", tmp_path / "model", "--out", tmp_path / "result")
    summary = json.loads((tmp_path / "result/summary.json").read_text(encoding="utf8"))
    assert summary["count"] == 2 and summary["localization"]["masks_supplied"] == 1
