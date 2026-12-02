"""Banco óptico simulado. La identidad y la partición preceden a las vistas."""

import hashlib
from pathlib import Path

import cv2
import numpy as np

from .data import Sample, write_image, write_manifest

N = 192


GENERATOR_VERSION = "2.0"


def render(seed, identity, view, defect="", condition="nominal", shift=False, *, pose=None):
    physical = np.random.default_rng([seed, identity])
    radius, hole = physical.uniform(52, 55), physical.uniform(18, 20)
    albedo, phase = physical.uniform(142, 177), physical.uniform(-np.pi, np.pi)
    y, x = np.indices((N, N))
    center = np.array([N // 2, N // 2])
    theta = np.arange(6) * np.pi / 3
    vertices = np.rint(center + radius * np.column_stack((np.cos(theta), np.sin(theta)))).astype(
        "int32"
    )
    shape = np.zeros((N, N), np.uint8)
    cv2.fillPoly(shape, [vertices], 255)
    cv2.circle(shape, center, round(hole), 0, -1)
    mark = np.zeros_like(shape)
    contrast = physical.uniform(18, 86)
    if defect == "muesca":
        cv2.circle(mark, vertices[physical.integers(6)], int(physical.integers(9, 17)), 255, -1)
    elif defect == "marca":
        azimuth, direction = physical.uniform(-np.pi, np.pi, 2)
        midpoint = center + physical.uniform(29, 39) * np.array([np.cos(azimuth), np.sin(azimuth)])
        half = physical.uniform(3, 11) * np.array([np.cos(direction), np.sin(direction)])
        cv2.line(
            mark,
            np.rint(midpoint - half).astype(int),
            np.rint(midpoint + half).astype(int),
            255,
            int(physical.integers(1, 6)),
        )
    mark = cv2.bitwise_and(mark, shape)
    rng = np.random.default_rng([seed, identity, view, 7919])
    dx, dy = rng.integers(-3, 4, 2)
    angle = rng.uniform(-4, 4)
    if pose is not None:
        dx, dy, angle = pose
    if condition == "desplazada":
        dx += 30
    transform = cv2.getRotationMatrix2D((N / 2, N / 2), angle, 1)
    transform[:, 2] += [dx, dy]
    outer = cv2.warpAffine(shape, transform, (N, N), flags=cv2.INTER_NEAREST)
    mask = cv2.warpAffine(mark, transform, (N, N), flags=cv2.INTER_NEAREST)
    # Textura del soporte y testigo de enfoque presentes en todas las clases.
    background = rng.uniform(40, 53) + 3 * np.sin(x / 18) + rng.normal(0, 2, (N, N))
    background[8:17, 8:32] += ((x[8:17, 8:32] // 2) % 2) * 25
    lighting = (x - center[0]) * (0.58 if shift else 0.15)
    metal = albedo + lighting + 7 * np.sin((x + 0.3 * y) / 11 + phase)
    metal += rng.normal(0, 2.2, (N, N))
    rim = cv2.morphologyEx(outer, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    metal[rim > 0] += 24
    if defect == "muesca":
        outer[mask > 0] = 0
    elif defect == "marca":
        metal[mask > 0] -= contrast
    if condition == "vacia":
        outer[:] = 0
    gray = np.where(outer > 0, metal, background)
    if shift:
        gray = gray * 0.84 + 8 * np.sin(y / 35)
    image = np.clip(np.stack([gray - 2, gray, gray + 3], axis=-1), 0, 255).astype("uint8")
    if condition == "desenfoque":
        image = cv2.GaussianBlur(image, (21, 21), 5)
    if condition == "sobreexpuesta":
        image = np.clip(image.astype("int16") + 210, 0, 255).astype("uint8")
    return image, mask


def generate(out: Path, seed):
    (out / "images").mkdir(parents=True)
    (out / "masks").mkdir()
    rows = []
    identity = 0
    nominal = [("", "nominal")] * 12 + [("muesca", "nominal")] * 7 + [("marca", "nominal")] * 7
    incidents = [("", c) for c in ("vacia", "desenfoque", "sobreexpuesta", "desplazada")]
    for split, plan in [
        ("train", [("", "nominal")] * 32),
        ("cal", [("", "nominal")] * 18),
        ("test", nominal + incidents),
        ("shift", nominal + incidents),
    ]:
        for defect, condition in plan:
            identity += 1
            for view in range(2):
                key = hashlib.sha256(f"{seed}/{identity}/{view}".encode()).hexdigest()[:16]
                path = out / "images" / f"{key}.png"
                image, mask = render(seed, identity, view, defect, condition, split == "shift")
                write_image(path, image)
                mask_path = None
                if defect:
                    mask_path = out / "masks" / path.name
                    write_image(mask_path, mask)
                label = (
                    "sin_pieza" if condition == "vacia" else ("defectuosa" if defect else "conforme")
                )
                condition_name = ("luz_oblicua_" if split == "shift" else "") + condition
                rows.append(
                    Sample(
                        path.resolve(),
                        label,
                        f"G2-{seed}-S{identity:04}",
                        f"sint-{split}",
                        split,
                        mask_path,
                        split,
                        condition_name,
                        defect,
                    )
                )
    write_manifest(out / "manifest.csv", rows)
    return rows
