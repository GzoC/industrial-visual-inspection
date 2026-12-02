import csv
import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from test_station import cli, read_events

from inspection.data import Sample, decode, manifest, write_image, write_manifest
from inspection.model import load
from inspection.run import run_batch
from inspection.vision import read_recipe


@pytest.mark.parametrize("block", ["test", "shift"])
def test_entire_study_checked_before_selection(demo, tmp_path, block):
    rows = manifest(demo / "dataset/manifest.csv")
    row = next(r for r in rows if r.split == "test" and r.defect)
    target = tmp_path / "inputs" / "otra.png"
    target.parent.mkdir()
    shutil.copyfile(row.path, target)
    mf = tmp_path / "estudio.csv"
    write_manifest(mf, [*rows, replace(row, path=target, piece="otra", split=block)])
    for command in [
        ["validate-data"],
        ["train", "--out", tmp_path / "fit"],
        *[
            ["evaluate", "--split", s, "--out", tmp_path / s, "--model", demo / "model"]
            for s in ("test", "shift")
        ],
    ]:
        assert "duplicado de archivo" in cli(*command, "--manifest", mf, ok=False).stderr
    assert not (tmp_path / "test").exists()


def test_recoded_pixels_and_legacy(demo, tmp_path):
    row = next(r for r in manifest(demo / "dataset/manifest.csv") if r.split == "train")
    bmp = tmp_path / "inputs" / "otra.bmp"
    bmp.parent.mkdir()
    write_image(bmp, decode(row.path.read_bytes()))
    mf = tmp_path / "rec.csv"
    write_manifest(mf, [Sample(bmp, "conforme")])
    assert (
        "Fuga"
        in cli(
            "evaluate", "--manifest", mf, "--model", demo / "model", "--out", tmp_path / "out", ok=False
        ).stderr
    )
    from inspection.model import model_id

    meta, arrays = load(demo / "model")
    meta.pop("model_id")
    meta["format"] = 1
    for record in meta["fit"]:
        record.pop("pixel_sha256")
    meta["model_id"] = model_id(meta, arrays)
    old = tmp_path / "old"
    old.mkdir()
    (old / "model.json").write_text(json.dumps(meta), encoding="utf8")
    shutil.copyfile(demo / "model/weights.npz", old / "weights.npz")
    cli("inspect", "--model", old, "--input", bmp.parent, "--out", tmp_path / "operativa")
    assert (
        "vuelva a entrenar"
        in cli("evaluate", "--manifest", mf, "--model", old, "--out", tmp_path / "out", ok=False).stderr
    )


@pytest.mark.parametrize(
    "key,value",
    [
        ("reject_margin", float("inf")),
        ("geometry_scale_floor", [1]),
        ("min_mean", 245),
        ("geometry_quantiles", [0.9, 0.5]),
        ("max_objects", True),
        ("max_offset_px", -1),
        ("absence_area_fraction", 0),
        ("max_clipped", 1.1),
        ("min_focus", -1),
        ("patch_px", 8.0),
    ],
)
def test_recipe_cli_before_publication(demo, tmp_path, key, value):
    f = tmp_path / "recipe.json"
    f.write_text(json.dumps(read_recipe() | {key: value}).replace("Infinity", "1e309"))
    target = tmp_path / "model"
    error = cli(
        "train", "--manifest", demo / "dataset/manifest.csv", "--recipe", f, "--out", target, ok=False
    )
    assert key in error.stderr and not target.exists()


@pytest.mark.parametrize("invalid", ["missing", "damaged", "size"])
def test_annotation_retry(demo, tmp_path, invalid):
    good = [r for r in manifest(demo / "dataset/manifest.csv") if r.split == "test" and r.mask][:2]
    mask = tmp_path / "input" / "annotation.png"
    mask.parent.mkdir()
    if invalid == "damaged":
        mask.write_bytes(b"broken")
    elif invalid == "size":
        write_image(mask, np.zeros((8, 8), np.uint8))
    mf = tmp_path / "data.csv"
    write_manifest(mf, [good[0], replace(good[1], mask=mask)])
    dest = tmp_path / "report"
    args = ["evaluate", "--model", demo / "model", "--manifest", mf, "--out", dest]
    err = cli(*args, ok=False).stderr
    assert "fila 3" in err and "annotation.png" in err and not dest.exists()
    shutil.copyfile(good[1].mask, mask)
    cli(*args)
    before = (dest / "events.jsonl").read_bytes()
    cli(*args, ok=False)
    assert (dest / "events.jsonl").read_bytes() == before


def test_write_failure_rolls_back(demo, tmp_path, monkeypatch):
    sample = next(r for r in manifest(demo / "dataset/manifest.csv") if r.split == "test")

    def fail(*args):
        raise OSError("disco")

    with monkeypatch.context() as patch:
        patch.setattr("inspection.run.export", fail)
        with pytest.raises(OSError, match="disco"):
            run_batch([sample], load(demo / "model"), tmp_path / "run", "prueba")
    assert list(tmp_path.iterdir()) == []
    run_batch([sample], load(demo / "model"), tmp_path / "run", "prueba")


def test_production_manifest_trace(demo, tmp_path):
    incoming = tmp_path / "camera"
    incoming.mkdir()
    sample = next(r for r in manifest(demo / "dataset/manifest.csv") if r.split == "test")
    shutil.copyfile(sample.path, incoming / "x2.png")
    (incoming / "x7.jpg").write_bytes(b"corrupt")
    mf = tmp_path / "produccion.csv"
    mf.write_text(
        "path,piece,lot,session,captured_at\n"
        "camera/x2.png,P01,L1,A,2026-04-01T12:00:00-03:00\n"
        "camera/x2.png,P02,L2,B,2026-04-01T16:00:00+00:00\n"
        "camera/x7.jpg,P03,L2,B,2026-04-01T16:00:01+00:00\n",
        encoding="utf8",
    )
    out = tmp_path / "op"
    cli("inspect", "--input", incoming, "--model", demo / "model", "--out", tmp_path / "folder")
    cli("inspect", "--manifest", mf, "--model", demo / "model", "--out", out)
    cli("evaluate", "--manifest", mf, "--model", demo / "model", "--out", tmp_path / "eval", ok=False)
    events = read_events(out / "events.jsonl")
    html = (out / "report.html").read_text(encoding="utf8")
    assert json.loads(html.split('id="payload">')[1].split("</script>")[0])["rows"] == events
    with (out / "inspections.csv").open(encoding="utf8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    with mf.open(encoding="utf8") as fh:
        for reference, c, e in zip(csv.DictReader(fh), rows, events, strict=True):
            for key in ("piece", "lot", "session", "captured_at"):
                assert reference[key] == c[key] == e[key]
    op = read_events(tmp_path / "folder/events.jsonl")[0]
    for key in ("geometry_score", "anomaly_score", "final", "pixel_sha256"):
        assert events[0][key] == events[1][key] == op[key]
    assert (
        events[0]["inspection_id"] != events[1]["inspection_id"]
        and events[2]["final"] == "CAPTURA_INVALIDA"
    )
    result = subprocess.check_output(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[1] / "examples/count_events.py"),
            str(out / "events.jsonl"),
        ]
    )
    totals = json.loads(result)["por_lote"]
    assert (
        sum(totals["L1"].values()) == 1
        and sum(totals["L2"].values()) == 2
        and totals["L2"]["CAPTURA_INVALIDA"] == 1
    )


@pytest.mark.parametrize("defect", ["marca", "muesca"])
def test_damage_in_piece_coordinates(defect):
    import cv2
    from inspection.synthetic import render

    for identity in range(8):
        pose = (0, 0, 0)
        im, mask = render(812, identity, 0, defect, pose=pose)
        other, same = render(812, identity, 1, defect, pose=pose)
        assert np.array_equal(mask, same) and not np.array_equal(im, other)
        moved, projected = render(812, identity, 1, defect, pose=(3, -2, 3))
        good, _ = render(812, identity, 1, pose=(3, -2, 3))
        aff = cv2.getRotationMatrix2D((96, 96), 3, 1)
        aff[:, 2] += [3, -2]
        expected = cv2.warpAffine(mask, aff, (192, 192), flags=cv2.INTER_NEAREST)
        assert np.array_equal(expected, projected)
        assert np.array_equal(moved[projected == 0], good[projected == 0])
        assert np.any(moved[projected > 0] != good[projected > 0])
