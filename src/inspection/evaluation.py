"""Balance por captura. Se conserva todo disparo, incluso sin decisión automática."""

from collections import Counter

import numpy as np

from .vision import ACCEPT, INVALID, REJECT, REVIEW, STATES

METHODS = {"classic": "Clásico", "anomaly": "Anomalías", "final": "Combinado"}


def ratio(n, d):
    return {"n": n, "d": d, "rate": n / d if d else None}


def balance(rows, method):
    matrix = {}
    reasons = {REVIEW: Counter(), INVALID: Counter()}
    counts = Counter()
    for row in rows:
        label = row["label"] or "sin_etiqueta"
        state = row[method]
        matrix.setdefault(label, dict.fromkeys(STATES, 0))[state] += 1
        counts[state] += 1
        if state in reasons:
            reasons[state][row[method + "_reason"]] += 1
    bad, good = matrix.get("defectuosa", {}), matrix.get("conforme", {})
    return {
        "matrix": matrix,
        "escape": ratio(bad.get(ACCEPT, 0), sum(bad.values())),
        "false_reject": ratio(good.get(REJECT, 0), sum(good.values())),
        "coverage": ratio(counts[ACCEPT] + counts[REJECT], len(rows)),
        "review": ratio(counts[REVIEW], len(rows)),
        "invalid": ratio(counts[INVALID], len(rows)),
        "reasons": reasons,
    }


def summarize(rows, context):
    times = {}
    for stage in ("decode", "observe", "decide", "total"):
        values = [r["ms"][stage] for r in rows]
        times[stage] = {
            "median_ms": float(np.median(values)),
            "p95_ms": float(np.percentile(values, 95)),
        }
    groups = {}
    for key in ("split", "defect", "condition"):
        groups[key] = {
            value: {m: balance([r for r in rows if r[key] == value], m) for m in METHODS}
            for value in sorted({r[key] for r in rows if r[key]})
        }
    ious = [r["mask_iou"] for r in rows if r["mask_iou"] is not None]
    return {
        "context": context,
        "count": len(rows),
        "methods": {m: balance(rows, m) for m in METHODS},
        "by": groups,
        "latency": times,
        "localization": {
            "masks_supplied": sum(r["mask_supplied"] for r in rows),
            "scored": len(ious),
            "mean_iou": float(np.mean(ious)) if ious else None,
        },
    }
