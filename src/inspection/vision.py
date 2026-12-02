"""Preprocesamiento fijo en píxeles, metrología y descriptores locales en CPU."""

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .contract import FEATURES, validate_recipe

ACCEPT, REJECT, REVIEW, INVALID = "ACEPTADA", "RECHAZADA", "REVISAR", "CAPTURA_INVALIDA"
STATES = [ACCEPT, REJECT, REVIEW, INVALID]


def read_recipe(path=None):
    recipe = json.loads((path or Path(__file__).with_name("nut.json")).read_text(encoding="utf-8"))
    validate_recipe(recipe)
    return recipe


@dataclass
class Observation:
    frame: np.ndarray | None
    overlay: np.ndarray | None
    measures: dict
    stop: tuple | None = None
    patches: np.ndarray | None = None
    offset: tuple = (0, 0)
    surface: np.ndarray | None = None


def describe(frame, patch, offset):
    size = frame.shape[0]
    transform = np.float32([[1, 0, -offset[0]], [0, 1, -offset[1]]])
    aligned = cv2.warpAffine(frame, transform, (size, size), borderMode=cv2.BORDER_REPLICATE)
    lab = cv2.cvtColor(aligned, cv2.COLOR_BGR2LAB).astype(np.float32)
    light = lab[:, :, 0]
    # Sobel tiene valores enteros aquí. La raíz en doble precisión evita variaciones
    # del último bit observadas con la magnitud SIMD de OpenCV entre procesos.
    dx = cv2.Sobel(light, cv2.CV_64F, 1, 0)
    dy = cv2.Sobel(light, cv2.CV_64F, 0, 1)
    grad = np.sqrt(dx * dx + dy * dy)
    count = size // patch
    blocks = lab.reshape(count, patch, count, patch, 3)
    gradient = grad.reshape(count, patch, count, patch)
    return np.dstack((blocks.mean((1, 3)), blocks[:, :, :, :, 0].std((1, 3)), gradient.mean((1, 3))))


def observe(image, r):
    if image is None:
        return Observation(None, None, {}, (INVALID, "archivo_ilegible"))
    h, w = image.shape[:2]
    x0, y0, x1, y1 = np.rint(np.array(r["roi"]) * [w, h, w, h]).astype(int)
    side = min(x1 - x0, y1 - y0)
    n = r["resolution"]
    if side < n:
        return Observation(None, None, {"roi_side_px": int(side)}, (INVALID, "resolucion_insuficiente"))
    x0 += (x1 - x0 - side) // 2
    y0 += (y1 - y0 - side) // 2
    frame = cv2.resize(image[y0 : y0 + side, x0 : x0 + side], (n, n), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    mean = float(gray.mean())
    clipped = float(np.mean((gray < 4) | (gray > 251)))
    focus = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    obs = Observation(
        frame,
        frame.copy(),
        {
            "mean": mean,
            "clipped": clipped,
            "focus": focus,
            "crop_xy_side": [int(x0), int(y0), int(side)],
        },
    )
    if mean < r["min_mean"] or mean > r["max_mean"] or clipped >= r["max_clipped"]:
        obs.stop = INVALID, "iluminacion"
        return obs
    if focus < r["min_focus"]:
        obs.stop = INVALID, "desenfoque_o_soporte_sin_textura"
        return obs
    bg = np.median(
        np.concatenate([gray[:4].ravel(), gray[-4:].ravel(), gray[:, :4].ravel(), gray[:, -4:].ravel()])
    )
    diff = gray.astype(float) - bg
    if r["polarity"] == "dark":
        diff = -diff
    mask = (diff > r["foreground_delta"]).astype("uint8")
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    min_area = n * n * r["absence_area_fraction"]
    outer = sorted(
        (
            i
            for i, c in enumerate(contours)
            if hierarchy[0, i, 3] == -1 and cv2.contourArea(c) >= min_area
        ),
        key=lambda i: cv2.contourArea(contours[i]),
        reverse=True,
    )
    obs.measures["objects"] = len(outer)
    if not outer:
        obs.stop = REJECT, "pieza_ausente"
        return obs
    for index in outer:
        cv2.drawContours(obs.overlay, contours, index, (35, 224, 253), 2)
    if len(outer) > r["max_objects"]:
        obs.stop = REVIEW, "multiples_objetos"
        return obs
    idx = outer[0]
    contour = contours[idx]
    hull = cv2.convexHull(contour)
    moments = cv2.moments(contour)
    cx, cy = moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]
    obs.offset = cx - n / 2, cy - n / 2
    distance = float(np.hypot(*obs.offset))
    hole = max(
        (i for i in range(len(contours)) if hierarchy[0, i, 3] == idx),
        key=lambda i: cv2.contourArea(contours[i]),
        default=None,
    )
    area = cv2.contourArea(contour)
    ratio = cv2.contourArea(contours[hole]) / area if hole is not None else 0.0
    solidity = area / cv2.contourArea(hull)
    obs.measures.update(area_px2=area, hole_ratio=ratio, solidity=solidity, offset_px=distance)
    if hole is not None:
        cv2.drawContours(obs.overlay, contours, hole, (240, 210, 50), 1)
    cv2.polylines(obs.overlay, [hull], True, (135, 86, 235), 1)
    cv2.line(obs.overlay, (n // 2, n // 2), (round(cx), round(cy)), (20, 180, 255), 2)
    cv2.drawMarker(obs.overlay, (round(cx), round(cy)), (40, 255, 140), cv2.MARKER_CROSS, 9, 1)
    for i, msg in enumerate(
        [f"A {area:.0f}  H/A {ratio:.3f}", f"S {solidity:.3f}  d {distance:.1f}px"]
    ):
        cv2.putText(
            obs.overlay,
            msg,
            (3, n - 18 + i * 13),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.37,
            (245, 255, 230),
            1,
            cv2.LINE_AA,
        )
    x, y, width, height = cv2.boundingRect(contour)
    if distance > r["max_offset_px"] or min(x, y) == 0 or max(x + width, y + height) >= n:
        obs.stop = REVIEW, "fuera_de_posicion"
        return obs
    if "surface_kernel_px" in r:
        diameter = r["surface_kernel_px"]
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (diameter, diameter))
        material = np.zeros_like(gray)
        cv2.drawContours(material, contours, idx, 255, -1)
        if hole is not None:
            cv2.drawContours(material, contours, hole, 0, -1)
        interior = cv2.erode(material, kernel) > 0
        response = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
        response[~interior] = 0
        affine = np.float32([[1, 0, -obs.offset[0]], [0, 1, -obs.offset[1]]])
        obs.surface = cv2.warpAffine(response, affine, (n, n), flags=cv2.INTER_NEAREST)
    obs.patches = describe(frame, r["patch_px"], obs.offset)
    return obs


def geometry(obs):
    return np.array([obs.measures[key] for key in FEATURES])


def scores(obs, arrays):
    z = np.abs(geometry(obs) - arrays["geom_center"]) / arrays["geom_scale"]
    deviations = (obs.patches - arrays["local_center"]) / arrays["local_scale"]
    grid = np.sqrt(np.mean(deviations**2, axis=2))
    # Máximo sobre parches de la pieza y su contorno, definido con los datos de train.
    grid = np.where(arrays["support"], grid, 0)
    if "surface_gain" in arrays:
        n = obs.frame.shape[0]
        grid = np.maximum(
            cv2.resize(grid, (n, n), interpolation=cv2.INTER_NEAREST),
            obs.surface * arrays["surface_gain"],
        )
    return float(z.max()), FEATURES[int(z.argmax())], float(grid.max()), grid


def decision(value, limits, signal):
    if value >= limits[1]:
        return REJECT, signal
    if value >= limits[0]:
        return REVIEW, signal + "_limite"
    return ACCEPT, "dentro_de_receta"


def fuse(classic, anomaly):
    for state in (REJECT, REVIEW):
        for result in (classic, anomaly):
            if result[0] == state:
                return result
    return classic


def project(grid, obs):
    n = obs.frame.shape[0]
    aligned = cv2.resize(grid, (n, n), interpolation=cv2.INTER_NEAREST)
    affine = np.float32([[1, 0, obs.offset[0]], [0, 1, obs.offset[1]]])
    return cv2.warpAffine(aligned, affine, (n, n), flags=cv2.INTER_NEAREST)
