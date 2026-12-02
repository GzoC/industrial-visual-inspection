"""Validación de la receta y del artefacto numérico congelado."""

import json
import math
import re
import sys
from difflib import get_close_matches

import numpy as np

FEATURES = ["area_px2", "hole_ratio", "solidity"]
RECIPE_KEYS = {
    "id",
    "version",
    "setup",
    "resolution",
    "patch_px",
    "max_objects",
    "polarity",
    "roi",
    "min_mean",
    "max_mean",
    "max_clipped",
    "min_focus",
    "absence_area_fraction",
    "max_offset_px",
    "foreground_delta",
    "reject_margin",
    "geometry_scale_floor",
    "geometry_quantiles",
    "anomaly_quantiles",
    "surface_kernel_px",
}


def load_json(path):
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"clave JSON duplicada: {key}")
            obj[key] = value
        return obj

    with path.open(encoding="utf-8-sig") as stream:
        try:
            return json.load(stream, object_pairs_hook=unique_keys)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc


def dumps(value, **options):
    return json.dumps(value, allow_nan=False, **options)


def number(key, value):
    if type(value) not in (int, float) or not -sys.float_info.max <= value <= sys.float_info.max:
        raise ValueError(f"{key}: se requiere un número finito")
    return value


def vector(key, value, size):
    if not isinstance(value, list) or len(value) != size:
        raise ValueError(f"{key}: se requieren {size} valores")
    return [number(key, x) for x in value]


def validate_recipe(r):
    if not isinstance(r, dict):
        raise ValueError("recipe: se requiere un objeto")
    for key in r:
        if key not in RECIPE_KEYS:
            closest = get_close_matches(key, sorted(RECIPE_KEYS), n=1)
            hint = f". ¿Quiso escribir {closest[0]}?" if closest else ""
            raise ValueError(f"Parámetro de receta desconocido: {key}{hint}")
    if "setup" in r and not isinstance(r["setup"], dict):
        raise ValueError("setup: se requiere un objeto de metadatos descriptivos")
    for key in ["id", "version"]:
        if not isinstance(r.get(key), str) or not r[key].strip():
            raise ValueError(f"{key}: texto vacío o inválido")
    for key in ["resolution", "patch_px", "max_objects"]:
        if type(r.get(key)) is not int:
            raise ValueError(f"{key}: entero obligatorio")
    n, p = r["resolution"], r["patch_px"]
    if not 32 <= n <= 1024:
        raise ValueError("resolution: fuera de [32,1024]")
    if not 2 <= p <= n // 4 or n % p:
        raise ValueError("patch_px: debe dividir la resolución y dejar al menos cuatro parches")
    if r["max_objects"] != 1:
        raise ValueError("max_objects: la estación inspecciona una pieza por captura")
    if r.get("polarity") not in ("bright", "dark"):
        raise ValueError("polarity: requiere bright o dark")
    x0, y0, x1, y1 = vector("roi", r.get("roi"), 4)
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("roi: límites normalizados invertidos o fuera de rango")
    for key in [
        "min_mean",
        "max_mean",
        "max_clipped",
        "min_focus",
        "absence_area_fraction",
        "max_offset_px",
        "foreground_delta",
        "reject_margin",
    ]:
        number(key, r.get(key))
    if not 0 <= r["min_mean"] < r["max_mean"] <= 255:
        raise ValueError("min_mean/max_mean: se requiere 0 <= mínimo < máximo <= 255")
    for key, valid in {
        "max_clipped": 0 < r["max_clipped"] <= 1,
        "min_focus": 0 <= r["min_focus"] <= 1020**2,
        "absence_area_fraction": 0 < r["absence_area_fraction"] < 1,
        "max_offset_px": 0 <= r["max_offset_px"] <= n / math.sqrt(2),
        "foreground_delta": 0 < r["foreground_delta"] < 255,
        "reject_margin": r["reject_margin"] > 1,
    }.items():
        if not valid:
            raise ValueError(f"{key}: fuera de dominio")
    if min(vector("geometry_scale_floor", r.get("geometry_scale_floor"), len(FEATURES))) <= 0:
        raise ValueError("geometry_scale_floor: cada escala debe ser positiva")
    for key in ["geometry_quantiles", "anomaly_quantiles"]:
        lo, hi = vector(key, r.get(key), 2)
        if not 0 < lo < hi <= 1:
            raise ValueError(f"{key}: cuantiles fuera de orden o dominio")
    if "surface_kernel_px" in r:
        kernel = r["surface_kernel_px"]
        if type(kernel) is not int or not 3 <= kernel <= n // 4 or kernel % 2 != 1:
            raise ValueError("surface_kernel_px: diámetro impar entre 3 y resolution/4")
    dumps(r)


def validate_model(meta, arrays):
    if not isinstance(meta, dict) or not isinstance(meta.get("thresholds"), dict):
        raise ValueError("model/thresholds: se requiere un objeto")
    validate_recipe(meta["recipe"])
    r = meta["recipe"]
    k = r["resolution"] // r["patch_px"]
    for key, shape in {
        "geom_center": (3,),
        "geom_scale": (3,),
        "local_center": (k, k, 5),
        "local_scale": (k, k, 5),
        "support": (k, k),
    }.items():
        a = arrays.get(key)
        if not isinstance(a, np.ndarray) or a.shape != shape:
            raise ValueError(f"{key}: forma esperada {shape}")
        if key == "support":
            if a.dtype != bool or not a.any():
                raise ValueError("support: se requiere máscara booleana no vacía")
        elif (
            a.dtype.kind not in "if"
            or not np.isfinite(a).all()
            or (key.endswith("scale") and np.any(a <= 0))
        ):
            raise ValueError(f"{key}: valores o escalas incompatibles")
    if "surface_kernel_px" in r:
        gain = arrays.get("surface_gain")
        if (
            gain is None
            or gain.shape != ()
            or gain.dtype.kind != "f"
            or not np.isfinite(gain)
            or gain <= 0
        ):
            raise ValueError("surface_gain: se requiere una ganancia escalar positiva finita")
    elif "surface_gain" in arrays:
        raise ValueError("surface_gain: método no declarado en receta")
    for key in ["geometry", "anomaly"]:
        lo, hi = vector("thresholds." + key, meta["thresholds"][key], 2)
        if not 0 < lo < hi:
            raise ValueError(f"thresholds.{key}: límites incompatibles")
    if meta["format"] not in (1, 2) or type(meta["format"]) is not int:
        raise ValueError("format: versión incompatible")
    if (
        meta["group_by"] not in ("", "lot", "session")
        or not isinstance(meta["fit"], list)
        or not meta["fit"]
    ):
        raise ValueError("fit/group_by: procedencia inválida")
    for row in meta["fit"]:
        if not isinstance(row, dict) or row.get("split") not in ("train", "cal"):
            raise ValueError("fit: registro de ajuste inválido")
        for key in ["sha256", "pixel_sha256"] if meta["format"] == 2 else ["sha256"]:
            if not isinstance(row.get(key), str) or not re.fullmatch("[0-9a-f]{64}", row[key]):
                raise ValueError(f"fit.{key}: huella inválida")
