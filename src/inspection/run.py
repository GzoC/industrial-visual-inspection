"""Filas de trazabilidad y evidencia asociada a cada disparo."""

import csv
import os
import platform
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .contract import dumps
from .data import decode, digest, pixel_hash, write_image
from .publication import publish
from .evaluation import summarize
from .vision import decision, fuse, observe, project, scores


def now():
    return datetime.now(timezone.utc).isoformat()


def mask_iou(path, obs, field, cutoff, image):
    mask = decode(path.read_bytes(), cv2.IMREAD_GRAYSCALE)
    if mask is None or image is None or mask.shape != image.shape[:2]:
        raise ValueError(f"Máscara ilegible o de tamaño incorrecto: {path}")
    if field is None:
        return None
    # Evalúa en todo el campo de la máscara original; fuera de la ROI la predicción vale cero.
    x, y, side = obs.measures["crop_xy_side"]
    pred = np.zeros_like(mask, dtype=bool)
    pred[y : y + side, x : x + side] = (
        cv2.resize(field, (side, side), interpolation=cv2.INTER_NEAREST) >= cutoff
    )
    truth = mask > 0
    union = np.count_nonzero(truth | pred)
    return np.count_nonzero(truth & pred) / union if union else None


def capture(sample, model, out, index, source, inventory=None):
    meta, arrays = model
    r, limits = meta["recipe"], meta["thresholds"]
    stamp, tick = now(), time.perf_counter()
    try:
        raw = sample.path.read_bytes()
    except OSError:
        raw = None
    image = decode(raw)
    file_id = digest(raw) if raw is not None else ""
    if inventory is not None and file_id != inventory[sample.path][0]:
        raise ValueError(f"Archivo cambiado durante la evaluación: {sample.path}")
    decoded = time.perf_counter()
    obs = observe(image, r)
    measured = time.perf_counter()
    g = a = field = None
    if obs.stop:
        classic = anomaly = final = obs.stop
    else:
        g, feature, a, grid = scores(obs, arrays)
        classic = decision(g, limits["geometry"], feature)
        anomaly = decision(a, limits["anomaly"], "anomalia_visible")
        final = fuse(classic, anomaly)
        field = project(grid, obs)
    decided = time.perf_counter()

    def save(key, pixels):
        if pixels is None:
            return ""
        name = f"evidence/{index:05d}-{key}.jpg"
        write_image(out / name, pixels)
        return name

    heat = None
    if field is not None:
        intensity = np.uint8(255 * np.clip(field / limits["anomaly"][1], 0, 1))
        color = cv2.applyColorMap(intensity, cv2.COLORMAP_INFERNO)
        heat = cv2.addWeighted(obs.frame, 0.42, color, 0.58, 0)
    preview = image
    if image is not None and max(image.shape[:2]) > 960:
        k = 960 / max(image.shape[:2])
        preview = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    iou = (
        mask_iou(sample.mask, obs, field, limits["anomaly"][1], image)
        if sample.mask and image is not None
        else None
    )
    return {
        "schema": 1,
        "inspection_id": str(uuid.uuid4()),
        "capture": sample.path.name,
        "sha256": file_id,
        "pixel_sha256": pixel_hash(image),
        "piece": sample.piece,
        "lot": sample.lot,
        "session": sample.session,
        "source": source,
        "captured_at": sample.captured_at,
        "capture_clock": "manifest" if sample.captured_at else "desconocido",
        "processed_at": stamp,
        "process_clock": "sistema_UTC",
        "recipe": r["id"],
        "recipe_version": r["version"],
        "model_id": meta["model_id"],
        "split": sample.split,
        "label": sample.label,
        "condition": sample.condition,
        "defect": sample.defect,
        "classic": classic[0],
        "classic_reason": classic[1],
        "anomaly": anomaly[0],
        "anomaly_reason": anomaly[1],
        "final": final[0],
        "final_reason": final[1],
        "geometry_score": g,
        "anomaly_score": a,
        "measures": obs.measures,
        "thresholds": limits,
        "capture_limits": {
            key: r[key]
            for key in (
                "resolution",
                "min_mean",
                "max_mean",
                "max_clipped",
                "min_focus",
                "polarity",
                "foreground_delta",
                "absence_area_fraction",
                "max_objects",
                "max_offset_px",
            )
        },
        "original": save("original", preview),
        "overlay": save("geometry", obs.overlay),
        "heatmap": save("anomaly", heat),
        "mask_supplied": sample.mask is not None,
        "mask_iou": iou,
        "ms": {
            k: round(1000 * t, 4)
            for k, t in {
                "decode": decoded - tick,
                "observe": measured - decoded,
                "decide": decided - measured,
                "total": decided - tick,
            }.items()
        },
    }


def export(rows, out, summary):
    with (out / "inspections.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: dumps(v, ensure_ascii=False) if isinstance(v, (dict, bool)) else v
                    for k, v in row.items()
                }
            )
    with (out / "events.jsonl").open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(dumps(row, ensure_ascii=False) + "\n")
    (out / "summary.json").write_text(dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    payload = dumps({"rows": rows, "summary": summary}, ensure_ascii=False).replace("<", "\\u003c")
    (out / "report.html").write_text(template.replace("__PAYLOAD__", payload), encoding="utf-8")


def run_batch(samples, model, out, source, protected=(), inventory=None):
    if not samples:
        raise ValueError("Lote vacío")
    sources = [p for s in samples for p in (s.path, s.mask) if p]
    with publish(out, sources, {p.parent for p in sources} | set(protected)) as out:
        (out / "evidence").mkdir()
        rows = [capture(sample, model, out, i, source, inventory) for i, sample in enumerate(samples)]
        meta = model[0]
        context = {
            "source": source,
            "hardware": platform.processor() or platform.machine(),
            "machine": platform.machine(),
            "os": platform.platform(),
            "cpu_logical": os.cpu_count(),
            "opencv": cv2.__version__,
            "opencv_threads": cv2.getNumThreads(),
            "recipe": meta["recipe"],
            "model_id": meta["model_id"],
            "thresholds": meta["thresholds"],
            "fit": meta["fit"],
            "group_by": meta["group_by"],
            "seed": meta["seed"],
        }
        summary = summarize(rows, context)
        export(rows, out, summary)
    return summary
