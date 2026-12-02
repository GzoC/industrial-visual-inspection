import csv
import json
import sys
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest
from test_station import cli, read_events

from inspection import cli as station
from inspection.data import annotation, decode, manifest, write_image, write_manifest

SURFACE_RECIPE = Path(__file__).resolve().parents[1] / "experiments/nut-surface.json"


@pytest.fixture(scope="module")
def candidate(tmp_path_factory):
    out = tmp_path_factory.mktemp("g2") / "demo"
    cli("demo", "--recipe", SURFACE_RECIPE, "--seed", 73129, "--out", out)
    return out


def test_cli_localization_preserves_mask_depth(candidate, tmp_path):
    rows = manifest(candidate / "dataset/manifest.csv")
    sample = next(r for r in rows if r.path.name == "fa6f70fca3560283.png")
    reference = decode(sample.mask.read_bytes(), cv2.IMREAD_UNCHANGED) > 0
    assert np.count_nonzero(reference) == 116
    inputs = tmp_path / "annotations"
    inputs.mkdir()
    measured = []
    for name, dtype, positive in [("u8", np.uint8, 1), ("u8max", np.uint8, 255), ("u16", np.uint16, 1)]:
        mask = inputs / f"{name}.png"
        write_image(mask, reference.astype(dtype) * positive)
        np.testing.assert_array_equal(annotation(mask, reference.shape, "test"), reference)
        mf = inputs / f"{name}.csv"
        write_manifest(mf, [replace(sample, mask=mask)])
        cli("validate-data", "--manifest", mf)
        out = tmp_path / name
        cli("evaluate", "--model", candidate / "model", "--manifest", mf, "--out", out)
        measured.append(read_events(out / "events.jsonl")[0]["mask_iou"])
    assert measured[0] == pytest.approx(96 / 116)
    assert measured[0] == measured[1] == measured[2]


def test_incompatible_annotation_is_diagnosed(candidate, tmp_path):
    sample = next(r for r in manifest(candidate / "dataset/manifest.csv") if r.mask)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    mask = inputs / "color.png"
    write_image(mask, decode(sample.mask.read_bytes()))
    mf = inputs / "annotated.csv"
    write_manifest(mf, [replace(sample, mask=mask)])
    out = tmp_path / "eval"
    for command in (["validate-data"], ["evaluate", "--model", candidate / "model", "--out", out]):
        error = cli(*command, "--manifest", mf, ok=False).stderr
        assert "fila 2" in error and str(mask.name) in error and "incompatible" in error
        assert not out.exists()


def test_contradictory_labels_cannot_change_escape_denominator(candidate, tmp_path):
    rows = manifest(candidate / "dataset/manifest.csv")
    escaped = next(
        e
        for e in read_events(candidate / "test/events.jsonl")
        if e["label"] == "defectuosa" and e["final"] == "ACEPTADA"
    )
    sample = next(r for r in rows if r.path.name == escaped["capture"])
    mf = tmp_path / "calidad.csv"
    out = tmp_path / "out"
    args = ["evaluate", "--model", candidate / "model", "--manifest", mf, "--out", out]
    with mf.open("w", newline="", encoding="utf-8-sig") as fh:
        csv.writer(fh).writerows([["path", "label", "label"], [sample.path, "defectuosa", "conforme"]])
    for command in (
        ["validate-data", "--manifest", mf],
        ["train", "--manifest", mf, "--out", out],
        args,
    ):
        error = cli(*command, ok=False).stderr
        assert mf.name in error and "cabecera" in error and "duplicad" in error and "label" in error
        assert not out.exists()

    with mf.open("w", newline="", encoding="utf-8-sig") as fh:
        csv.writer(fh).writerows([["path", "label", "lot"], [sample.path, "defectuosa", ""]])
    cli(*args)
    summary = json.loads((out / "summary.json").read_text(encoding="utf8"))
    assert summary["methods"]["final"]["escape"] == {"n": 1, "d": 1, "rate": 1.0}
    assert read_events(out / "events.jsonl")[0]["lot"] == ""


@pytest.mark.parametrize(
    ("header", "cells", "location", "reason"),
    [
        ("path,lot,lot", "x.png,L1,L2", "cabecera", "duplicad"),
        ("path,   ,piece", "x.png,,P1", "cabecera", "sin nombre"),
        ("path,lot", "x.png", "fila 2", "se encontraron 1"),
        ("path,lot", "x.png,L1,L2", "fila 2", "se encontraron 3"),
    ],
)
def test_production_requires_rectangular_csv(demo, tmp_path, header, cells, location, reason):
    mf = tmp_path / "produccion.csv"
    mf.write_text(f"{header}\n{cells}\n", encoding="utf-8-sig")
    out = tmp_path / "batch"
    error = cli("inspect", "--manifest", mf, "--model", demo / "model", "--out", out, ok=False).stderr
    assert all(text in error for text in [mf.name, location, reason])
    assert not out.exists()


def test_recipe_capabilities_and_invalid_keys(demo, candidate, tmp_path):
    with np.load(demo / "model/weights.npz") as weights:
        assert "surface_gain" not in weights
    with np.load(candidate / "model/weights.npz") as weights:
        assert weights["surface_gain"] > 0
    recipe = SURFACE_RECIPE.read_text(encoding="utf8")
    f = tmp_path / "custom.json"
    dest = tmp_path / "model"
    args = ["train", "--manifest", demo / "dataset/manifest.csv", "--recipe", f, "--out", dest]
    f.write_text(recipe.replace('"surface_kernel_px"', '"surface_kernel_pxx"'), encoding="utf8")
    error = cli(*args, ok=False).stderr
    assert "surface_kernel_pxx" in error and "surface_kernel_px?" in error and not dest.exists()
    f.write_text('{"patch_px": 4,' + recipe.lstrip()[1:], encoding="utf8")
    error = cli(*args, ok=False).stderr
    assert f.name in error and "duplicada: patch_px" in error and not dest.exists()
    custom = json.loads(recipe)
    custom.update(version="taller-7", setup={"puesto": "prensa 2"})
    f.write_text(json.dumps(custom), encoding="utf8")
    cli(*args)
    with np.load(dest / "weights.npz") as weights:
        assert "surface_gain" in weights


def test_demo_atomic_retry_and_paths(tmp_path, monkeypatch, capsys):
    root = tmp_path / "resultados"
    recipe = tmp_path / "recipe.json"
    recipe.write_text("{", encoding="utf8")
    dest = root / "ensayo"
    monkeypatch.setattr(sys, "argv", ["ivi", "demo", "--recipe", str(recipe), "--out", str(dest)])
    original_evaluate = station.evaluate

    # Ningún PNG se genera si ya se puede rechazar la receta.
    with monkeypatch.context() as patch:
        patch.setattr(station, "generate", lambda *_: pytest.fail("Se generó antes de validar"))
        assert station.main() == 2
    assert recipe.name in capsys.readouterr().err and not dest.exists()
    recipe.write_bytes(SURFACE_RECIPE.read_bytes())

    def fail_second_block(rows, model, out, split, source, model_dir):
        if split == "shift":
            assert (model_dir / "weights.npz").is_file()
            assert (out.parent / "test/report.html").is_file() and not dest.exists()
            raise OSError("fallo simulado en shift")
        return original_evaluate(rows, model, out, split, source, model_dir)

    with monkeypatch.context() as patch:
        patch.setattr(station, "evaluate", fail_second_block)
        assert station.main() == 2
    assert "fallo simulado" in capsys.readouterr().err
    assert list(root.iterdir()) == []
    assert station.main() == 0
    printed = capsys.readouterr().out.splitlines()[-2:]
    assert [Path(p) for p in printed] == [dest / s / "report.html" for s in ("test", "shift")]
    mf = dest / "dataset/manifest.csv"
    with mf.open(newline="", encoding="utf8") as fh:
        assert all(
            not Path(r[key]).is_absolute()
            for r in csv.DictReader(fh)
            for key in ("path", "mask")
            if r[key]
        )
    cli("validate-data", "--manifest", mf)
    for name in printed:
        report = Path(name)
        payload = json.loads(
            report.read_text(encoding="utf8").split('id="payload">')[1].split("</script>")[0]
        )
        for row in payload["rows"]:
            for key in ("original", "overlay", "heatmap"):
                if row[key]:
                    assert not Path(row[key]).is_absolute() and (report.parent / row[key]).is_file()
    before = {p.relative_to(dest): p.read_bytes() for p in dest.rglob("*") if p.is_file()}
    assert station.main() == 2
    assert {p.relative_to(dest): p.read_bytes() for p in dest.rglob("*") if p.is_file()} == before
