"""Comandos públicos de la estación."""

import argparse
import json
import sys
from pathlib import Path

import cv2

from .data import check_splits, decode, digest, folder, manifest, mvtec, new_output, write_manifest
from .model import independent, load, train
from .run import run_batch
from .synthetic import generate
from .vision import read_recipe


def parser():
    p = argparse.ArgumentParser(prog="ivi", description="Estación local de inspección visual")
    commands = p.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Generar y evaluar la demo sintética")
    demo.add_argument("--out", type=Path, default=Path("runs/demo"))
    demo.add_argument("--seed", type=int, default=1729)

    for name in ["validate-data", "train"]:
        sub = commands.add_parser(name)
        src = sub.add_mutually_exclusive_group(required=True)
        src.add_argument("--good", type=Path, help="Carpeta plana de capturas conformes")
        src.add_argument("--manifest", type=Path, help="Manifiesto CSV con etiquetas")
        sub.add_argument("--group-by", choices=["session", "lot"], default="")
        if name == "train":
            sub.add_argument("--recipe", type=Path)
            sub.add_argument("--out", type=Path, required=True)
            sub.add_argument("--seed", type=int, default=1729)
    for name in ["inspect", "evaluate"]:
        sub = commands.add_parser(name)
        sub.add_argument("--model", type=Path, required=True)
        sub.add_argument("--out", type=Path, required=True)
        if name == "inspect":
            sub.add_argument("--input", type=Path, required=True)
        else:
            sub.add_argument("--manifest", type=Path, required=True)
            sub.add_argument("--split", choices=["test", "shift"], default="test")
    imp = commands.add_parser("import-mvtec")
    imp.add_argument("--root", type=Path, required=True, help="Carpeta oficial metal_nut")
    imp.add_argument("--out", type=Path, required=True)
    return p


def validate(rows, group):
    check_splits(rows, group)
    seen, problems = {}, []
    for r in rows:
        try:
            raw = r.path.read_bytes()
            image = decode(raw)
            if image is None:
                raise ValueError("archivo ilegible")
            if r.mask:
                mask = decode(r.mask.read_bytes(), cv2.IMREAD_GRAYSCALE)
                if mask is None or mask.shape != image.shape[:2]:
                    raise ValueError("máscara ilegible o tamaño incorrecto")
            if seen.setdefault(digest(raw), r.split) != r.split:
                raise ValueError("contenido idéntico en dos particiones")
        except (OSError, ValueError) as exc:
            problems.append(f"{r.path.name}: {exc}")
    if problems:
        raise ValueError("\n".join(problems))
    print(f"{len(rows)} capturas verificadas")


def evaluate(rows, model, out, split, source, model_dir):
    check_splits(rows, model[0]["group_by"])
    selected = [r for r in rows if r.split == split] if any(r.split for r in rows) else rows
    independent(selected, model[0])
    return run_batch(selected, model, out, source, [model_dir])


def execute(args):
    cv2.setNumThreads(1)
    if args.command == "demo":
        out = new_output(args.out)
        rows = generate(out / "dataset", args.seed)
        validate(rows, "")
        train(rows, read_recipe(), out / "model", seed=args.seed)
        model = load(out / "model")
        for split in ["test", "shift"]:
            evaluate(rows, model, out / split, split, "Demo sintética · " + split, out / "model")
            print(out / split / "report.html")
        return
    if args.command == "import-mvtec":
        rows = mvtec(args.root)
        out = new_output(args.out, [r.path for r in rows], [args.root])
        write_manifest(out / "manifest.csv", rows)
        recipe = read_recipe()
        recipe.update(id="mvtec-metal-nut", polarity="dark")
        recipe["setup"] = {
            "view": "metal_nut, cenital",
            "alignment": "solo traslacion",
            "status": "receta inicial, verificar con train/good",
        }
        (out / "recipe.json").write_text(json.dumps(recipe, indent=2), encoding="utf-8")
        print(out / "manifest.csv")
        return
    if args.command in {"validate-data", "train"}:
        rows = folder(args.good, "conforme") if args.good else manifest(args.manifest)
        if args.command == "validate-data":
            validate(rows, args.group_by)
        else:
            meta = train(rows, read_recipe(args.recipe), args.out, args.group_by, args.seed)
            print("Modelo congelado", meta["model_id"], args.out.resolve())
        return
    model = load(args.model)
    if args.command == "inspect":
        run_batch(folder(args.input), model, args.out, "Carpeta sin etiquetas", [args.model])
    else:
        evaluate(
            manifest(args.manifest), model, args.out, args.split, "Manifiesto etiquetado", args.model
        )
    print(args.out.resolve() / "report.html")


def main():
    args = parser().parse_args()
    try:
        execute(args)
    except (OSError, ValueError, KeyError, cv2.error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
