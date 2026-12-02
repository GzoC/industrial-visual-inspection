"""Adquisición y procedencia. La inferencia sólo recibe los píxeles."""

import csv
import hashlib
import os
import random
import struct
from collections import Counter
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
LABELS = {"conforme", "defectuosa", "sin_pieza"}
SPLITS = {"train", "cal", "test", "shift"}


@dataclass(frozen=True)
class Sample:
    path: Path
    label: str = ""
    piece: str = ""
    lot: str = ""
    session: str = ""
    mask: Path | None = None
    split: str = ""
    condition: str = ""
    defect: str = ""
    captured_at: str = ""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pixel_hash(image):
    """El decodificador de inferencia entrega BGR uint8; orden de filas C."""
    if image is None:
        return ""
    h = hashlib.sha256(b"ivi:bgr8:v1" + struct.pack(">II", *image.shape[:2]))
    h.update(np.ascontiguousarray(image).data)
    return h.hexdigest()


def annotation(path, shape, where):
    try:
        mask = decode(path.read_bytes(), cv2.IMREAD_UNCHANGED)
    except OSError as exc:
        raise ValueError(f"{where}: máscara {path}: {exc}") from exc
    if mask is None:
        raise ValueError(f"{where}: máscara ilegible: {path}")
    if mask.ndim != 2 or mask.dtype not in (np.uint8, np.uint16):
        raise ValueError(
            f"{where}: formato de máscara incompatible en {path} "
            f"(forma {mask.shape}, tipo {mask.dtype}). Se requiere un canal uint8 o uint16"
        )
    if mask.shape != shape:
        raise ValueError(
            f"{where}: dimensiones incorrectas de máscara {path}: {mask.shape}, foto {shape}"
        )
    return mask > 0


def study_inventory(rows, group="", *, require_readable=False, check_masks=False):
    """Comprueba el estudio entero antes de elegir una partición."""
    check_splits(rows, group)
    seen_bytes, seen_pixels, inventory = {}, {}, {}
    for line, row in enumerate(rows, 2):
        where = f"fila {line} ({row.split or 'sin bloque'}, {row.path})"
        try:
            raw = row.path.read_bytes()
        except OSError as exc:
            if require_readable:
                raise ValueError(f"{where}: {exc}") from exc
            raw = None
        image = decode(raw)
        if image is None and require_readable:
            raise ValueError(f"{where}: archivo ilegible")
        if row.mask and check_masks:
            annotation(row.mask, image.shape[:2] if image is not None else None, where)
        file_id = digest(raw) if raw is not None else ""
        pixels = pixel_hash(image)
        for fingerprint, seen, kind in (
            (file_id, seen_bytes, "archivo"),
            (pixels, seen_pixels, "píxeles"),
        ):
            if fingerprint:
                if fingerprint in seen:
                    raise ValueError(f"Fuga o duplicado de {kind}: {seen[fingerprint]} y {where}")
                seen[fingerprint] = where
        inventory[row.path] = (file_id, pixels)
    return inventory


def write_image(path, image):
    success, encoded = cv2.imencode(path.suffix, image)
    if not success:
        raise OSError(f"No se pudo codificar {path}")
    with path.open("xb") as stream:
        stream.write(encoded.tobytes())


def decode(data, flag=cv2.IMREAD_COLOR):
    if not data:
        return None
    try:
        return cv2.imdecode(np.frombuffer(data, np.uint8), flag)
    except cv2.error:
        return None


def folder(path, label=""):
    result = [
        Sample(p.resolve(), label)
        for p in sorted(path.iterdir())
        if p.is_file() and p.suffix.lower() in EXTENSIONS
    ]
    if not result:
        raise ValueError(f"Carpeta sin fotografías compatibles: {path}")
    return result


def manifest_records(stream, path, required):
    reader = csv.reader(stream, strict=True)
    try:
        header = [name.strip() for name in next(reader, [])]
        if not header or "" in header:
            raise ValueError(f"{path}: cabecera vacía o columna sin nombre")
        duplicates = [name for name, count in Counter(header).items() if count > 1]
        if duplicates:
            raise ValueError(f"{path}: cabecera con columnas duplicadas: {', '.join(duplicates)}")
        missing = required.difference(header)
        if missing:
            raise ValueError(f"{path}: faltan columnas en la cabecera: {', '.join(sorted(missing))}")
        for cells in reader:
            if len(cells) != len(header):
                raise ValueError(
                    f"{path}: fila {reader.line_num}: se esperaban {len(header)} celdas "
                    f"y se encontraron {len(cells)}"
                )
            yield reader.line_num, dict(zip(header, cells, strict=True))
    except csv.Error as exc:
        raise ValueError(f"{path}: CSV inválido en fila {reader.line_num}: {exc}") from exc


def manifest(path, *, operational=False):
    required = {"path"} if operational else {"path", "label"}
    result = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for line, row in manifest_records(stream, path, required):
            values = {field.name: row.get(field.name, "").strip() for field in fields(Sample)}
            if operational:
                for field in ("label", "mask", "split", "defect", "condition"):
                    values[field] = ""
            if not values["path"] or (not operational and values["label"] not in LABELS):
                raise ValueError(f"{path}: ruta o etiqueta inválida en fila {line}")
            if values["split"] and values["split"] not in SPLITS:
                raise ValueError(f"{path}: partición inválida en fila {line}")
            if values["captured_at"] and datetime.fromisoformat(values["captured_at"]).tzinfo is None:
                raise ValueError(f"captured_at requiere zona horaria en fila {line}")
            values["path"] = (path.parent / values["path"]).resolve()
            values["mask"] = (path.parent / values["mask"]).resolve() if values["mask"] else None
            result.append(Sample(**values))
    if not result:
        raise ValueError(f"{path}: manifiesto vacío")
    return result


def write_manifest(path, rows):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[f.name for f in fields(Sample)])
        writer.writeheader()
        for row in rows:
            values = asdict(row)
            for key in ("path", "mask"):
                if values[key]:
                    try:
                        values[key] = Path(os.path.relpath(values[key], path.parent)).as_posix()
                    except ValueError:  # Distintos volúmenes en Windows.
                        values[key] = str(values[key])
            writer.writerow(values)


def check_splits(rows, group_by=""):
    """Verifica piezas y, opcionalmente, lotes/sesiones además de las rutas."""
    if any(r.split for r in rows) and any(not r.split for r in rows):
        raise ValueError("Faltan particiones en el manifiesto")
    seen_paths = set()
    groups = {}
    for row in rows:
        if row.path in seen_paths:
            raise ValueError(f"Ruta repetida: {row.path.name}")
        seen_paths.add(row.path)
        for key in filter(None, ("piece", group_by)):
            value = getattr(row, key)
            if key == group_by and not value:
                raise ValueError(f"Falta {key} para reservar grupos")
            if value and row.split:
                if groups.setdefault((key, value), row.split) != row.split:
                    raise ValueError(f"Fuga entre particiones: {key}={value}")


def fitting_rows(rows, group_by="", seed=1729):
    check_splits(rows, group_by)
    if any(r.split for r in rows):
        selected = [r for r in rows if r.split in {"train", "cal"}]
    else:
        # Componentes conexas: dos vistas pueden unir lotes o sesiones.
        parent = list(range(len(rows)))

        def root(i):
            while i != parent[i]:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        first = {}
        for i, row in enumerate(rows):
            for field in filter(None, ("piece", group_by)):
                value = getattr(row, field)
                if value:
                    parent[root(i)] = root(first.setdefault((field, value), i))
        groups = sorted({root(i) for i in range(len(rows))})
        if len(groups) < 2:
            raise ValueError("Se requieren grupos independientes para entrenar y calibrar")
        random.Random(seed).shuffle(groups)
        cal = set(groups[: max(1, round(len(groups) * 0.25))])
        selected = [replace(r, split="cal" if root(i) in cal else "train") for i, r in enumerate(rows)]
    if any(r.label != "conforme" for r in selected):
        raise ValueError("Entrenamiento y calibración requieren únicamente piezas conformes")
    if any(sum(r.split == split for r in selected) < 2 for split in ("train", "cal")):
        raise ValueError("Se requieren al menos dos capturas en train y dos en cal")
    return selected


def output_path(path, sources=(), input_dirs=()):
    if path.is_symlink():
        raise FileExistsError(f"El destino ya existe: {path}")
    path = path.resolve()
    if any(path.is_relative_to(d.resolve()) for d in input_dirs):
        raise ValueError("La salida debe estar fuera de las carpetas de entrada")
    if any(path == p.resolve() or p.resolve().is_relative_to(path) for p in sources if p):
        raise ValueError("La salida contiene originales")
    return path


def new_output(path, sources=(), input_dirs=()):
    path = output_path(path, sources, input_dirs)
    path.mkdir(parents=True, exist_ok=False)
    return path


def mvtec(root):
    train = fitting_rows(folder(root / "train" / "good", "conforme"))
    rows = list(train)
    for category in sorted((root / "test").iterdir()):
        if not category.is_dir():
            continue
        good = category.name == "good"
        for row in folder(category, "conforme" if good else "defectuosa"):
            mask = (
                None if good else root / "ground_truth" / category.name / (row.path.stem + "_mask.png")
            )
            if mask and not mask.is_file():
                raise ValueError(f"Falta máscara oficial: {mask}")
            rows.append(replace(row, split="test", defect="" if good else category.name, mask=mask))
    if len(rows) == len(train):
        raise ValueError("Test oficial vacío")
    return rows
