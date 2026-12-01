"""Entrenamiento conforme y calibración disjunta, con huella del modelo congelado."""

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from .data import decode, digest, fitting_rows, new_output
from .vision import geometry, observe, scores

FORMAT = 1


def model_id(meta, arrays):
    h = hashlib.sha256(json.dumps(meta, ensure_ascii=True, sort_keys=True).encode())
    for key in sorted(arrays):
        a = arrays[key]
        h.update(f"{key}/{a.dtype}/{a.shape}".encode())
        h.update(a.tobytes())
    return h.hexdigest()


def train(rows, recipe, out, group_by="", seed=1729):
    rows = fitting_rows(rows, group_by, seed)
    seen = {}
    records, observations = [], {"train": [], "cal": []}
    for row in rows:
        raw = row.path.read_bytes()
        sha = digest(raw)
        if seen.setdefault(sha, row.split) != row.split:
            raise ValueError("Fuga de contenido idéntico entre train y cal")
        obs = observe(decode(raw), recipe)
        if obs.stop:
            raise ValueError(f"Conforme no utilizable {row.path.name}: {obs.stop[1]}")
        observations[row.split].append(obs)
        records.append(
            {
                "file": row.path.name,
                "sha256": sha,
                "split": row.split,
                "piece": row.piece,
                "lot": row.lot,
                "session": row.session,
            }
        )
    g = np.stack([geometry(o) for o in observations["train"]])
    local = np.stack([o.patches for o in observations["train"]])
    center = np.median(g, axis=0)
    local_center = np.median(local, axis=0)
    light = local_center[:, :, 0]
    border = np.median(np.r_[light[0], light[-1], light[:, 0], light[:, -1]])
    foreground = (np.abs(light - border) > recipe["foreground_delta"] * 0.5).astype("uint8")
    support = cv2.dilate(foreground, np.ones((3, 3), np.uint8)).astype(bool)
    if not np.any(support):
        raise ValueError("Sin soporte espacial en entrenamiento")
    arrays = {
        "geom_center": center,
        "geom_scale": np.maximum(
            1.4826 * np.median(np.abs(g - center), axis=0), recipe["geometry_scale_floor"]
        ),
        "local_center": local_center,
        "local_scale": np.maximum(
            1.4826 * np.median(np.abs(local - local_center), axis=0), np.float32([4, 2, 2, 3, 7])
        ),
        "support": support,
    }
    cal = [scores(obs, arrays) for obs in observations["cal"]]
    thresholds = {}
    for key, idx in (("geometry", 0), ("anomaly", 2)):
        lo, hi = np.quantile([row[idx] for row in cal], recipe[key + "_quantiles"])
        thresholds[key] = [max(0.01, float(lo)), max(0.02, float(hi)) * recipe["reject_margin"]]
    meta = {
        "format": FORMAT,
        "recipe": recipe,
        "thresholds": thresholds,
        "fit": records,
        "group_by": group_by,
        "seed": seed,
    }
    meta["model_id"] = model_id(meta, arrays)
    out = new_output(out, (r.path for r in rows), {r.path.parent for r in rows})
    np.savez_compressed(out / "weights.npz", **arrays)
    (out / "model.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def load(path: Path):
    meta = json.loads((path / "model.json").read_text(encoding="utf-8"))
    with np.load(path / "weights.npz", allow_pickle=False) as weights:
        arrays = dict(weights)
    key = meta.pop("model_id")
    if meta["format"] != FORMAT or model_id(meta, arrays) != key:
        raise ValueError("Modelo alterado o versión incompatible")
    meta["model_id"] = key
    return meta, arrays


def independent(rows, meta):
    fit = meta["fit"]
    used = {r["sha256"] for r in fit}
    for field in filter(None, ("piece", meta["group_by"])):
        known = {r[field] for r in fit if r[field]}
        if any(getattr(r, field) in known for r in rows):
            raise ValueError(f"Fuga respecto del modelo congelado: {field}")
        if field == meta["group_by"] and any(not getattr(r, field) for r in rows):
            raise ValueError(f"Falta el grupo reservado {field} en evaluación")
    for row in rows:
        if row.path.is_file() and digest(row.path.read_bytes()) in used:
            raise ValueError("Fuga: la captura evaluada coincide con entrenamiento/calibración")
