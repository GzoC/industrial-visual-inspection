"""Comandos públicos de la estación."""

import argparse
import sys
from pathlib import Path

import cv2

from .contract import dumps
from .data import study_inventory, folder, manifest, mvtec, new_output, write_manifest
from .model import independent, load, train
from .publication import publish
from .run import run_batch
from .synthetic import GENERATOR_VERSION, generate
from .vision import read_recipe


def parser():
    p = argparse.ArgumentParser(prog="ivi", description="Estación local de inspección visual")
    commands = p.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Generar y evaluar la demo sintética")
    demo.add_argument("--out", type=Path, default=Path("runs/demo"))
    demo.add_argument("--recipe", type=Path)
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
            inputs = sub.add_mutually_exclusive_group(required=True)
            inputs.add_argument("--input", type=Path)
            inputs.add_argument("--manifest", type=Path)
        else:
            sub.add_argument("--manifest", type=Path, required=True)
            sub.add_argument("--split", choices=["test", "shift"], default="test")
    imp = commands.add_parser("import-mvtec")
    imp.add_argument("--root", type=Path, required=True, help="Carpeta oficial metal_nut")
    imp.add_argument("--out", type=Path, required=True)
    return p


def validate(rows, group):
    study_inventory(rows, group, require_readable=True, check_masks=True)
    print(f"{len(rows)} capturas verificadas")


def evaluate(rows, model, out, split, source, model_dir):
    inventory = study_inventory(rows, model[0]["group_by"], check_masks=True)
    independent([r for r in rows if r.split not in {"train", "cal"}], model[0], inventory)
    selected = [r for r in rows if r.split == split] if any(r.split for r in rows) else rows
    return run_batch(selected, model, out, source, [model_dir], inventory=inventory)


def execute(args):
    cv2.setNumThreads(1)
    if args.command == "demo":
        recipe = read_recipe(args.recipe)
        if args.seed < 0:
            raise ValueError("seed: se requiere un entero no negativo")
        splits = ("test", "shift")
        with publish(args.out) as out:
            rows = generate(out / "dataset", args.seed)
            validate(rows, "")
            train(rows, recipe, out / "model", seed=args.seed)
            model = load(out / "model")
            for split in splits:
                evaluate(
                    rows,
                    model,
                    out / split,
                    split,
                    f"Demo sintética G{GENERATOR_VERSION} · {split}",
                    out / "model",
                )
        for split in splits:
            print(args.out.resolve() / split / "report.html")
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
        (out / "recipe.json").write_text(dumps(recipe, indent=2), encoding="utf-8")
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
        rows = manifest(args.manifest, operational=True) if args.manifest else folder(args.input)
        source = "Manifiesto de producción" if args.manifest else "Carpeta sin etiquetas"
        run_batch(rows, model, args.out, source, [args.model])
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
