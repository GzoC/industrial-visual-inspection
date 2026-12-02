"""Diagnóstico sintético de desarrollo. No lee el ensayo de publicación."""

import argparse
from pathlib import Path

import cv2
import numpy as np

from inspection.contract import dumps
from inspection.data import new_output
from inspection.model import load, train
from inspection.synthetic import generate, render
from inspection.vision import observe, project, read_recipe, scores

DEV_SEED = 41017


def main(out):
    out = new_output(out)
    rows = generate(out / "data", DEV_SEED)
    result = {}
    for patch in (8, 4):
        recipe = read_recipe()
        recipe["patch_px"] = patch
        dest = out / f"p{patch}"
        train(rows, recipe, dest)
        meta, arrays = load(dest)
        cases = []
        for identity in range(1, 111):
            samples = [r for r in rows if r.piece.endswith(f"-S{identity:04}") and r.defect == "marca"]
            for view, row in enumerate(samples):
                shifted = row.split == "shift"
                marked, mask = render(DEV_SEED, identity, view, "marca", shift=shifted)
                clean, _ = render(DEV_SEED, identity, view, shift=shifted)
                obs = observe(marked, recipe)
                geom, feature, score, grid = scores(obs, arrays)
                heat = project(grid, obs)
                inside = mask > 0
                support = project(arrays["support"].astype("uint8"), obs) > 0
                # Traslación y rejilla exactamente iguales en el par contrafactual.
                from inspection.vision import describe

                clean_patches = describe(clean, patch, obs.offset)
                light_loss = clean_patches[:, :, 0] - obs.patches[:, :, 0]
                diff = cv2.cvtColor(clean, cv2.COLOR_BGR2GRAY).astype(float) - cv2.cvtColor(
                    marked, cv2.COLOR_BGR2GRAY
                )
                cases.append(
                    dict(
                        file=row.path.name,
                        split=row.split,
                        area_px=int(inside.sum()),
                        support_fraction=float(support[inside].mean()),
                        gray_loss=float(diff[inside].mean()),
                        patch_L_loss=float(light_loss.max()),
                        peak_on_mask=bool(np.any((heat == heat.max()) & inside)),
                        defect_peak=float(heat[inside].max()),
                        image_peak=score,
                        geometry_score=geom,
                    )
                )
        result[str(patch)] = {"limits": meta["thresholds"], "cases": cases}
    empty = []
    for shifted in (False, True):
        image, _ = render(DEV_SEED, 1001, 0, condition="vacia", shift=shifted)
        for blurred in (False, True):
            frame = cv2.GaussianBlur(image, (21, 21), 5) if blurred else image
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            focus = float(cv2.Laplacian(gray, cv2.CV_32F).var())
            witness = float(gray[8:17, 8:32].std())
            empty.append(dict(shift=shifted, blur=blurred, focus=focus, witness_std=witness))
    result["focus"] = empty
    (out / "diagnosis.json").write_text(dumps(result, indent=2), encoding="utf8")
    for p in ("8", "4"):
        cs = result[p]["cases"]
        print(
            p,
            len(cs),
            sum(c["peak_on_mask"] for c in cs),
            np.mean([c["support_fraction"] for c in cs]),
            np.median([c["gray_loss"] for c in cs]),
            np.median([c["patch_L_loss"] for c in cs]),
            cs[0],
        )
    print(empty)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    main(parser.parse_args().out)
