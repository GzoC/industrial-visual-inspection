"""Ejemplo de lectura de eventos locales para un histórico de calidad."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("events", type=Path)
    args = parser.parse_args()
    totals, pending = defaultdict(Counter), []
    seen = set()
    with args.events.open(encoding="utf-8") as stream:
        for line in stream:
            event = json.loads(line)
            key = event["inspection_id"]
            if key in seen:
                continue
            seen.add(key)
            lot = event["lot"] or "(sin lote)"
            totals[lot][event["final"]] += 1
            if event["final"] in ("REVISAR", "CAPTURA_INVALIDA"):
                pending.append(
                    {
                        "lot": lot,
                        "piece": event["piece"],
                        "capture": event["capture"],
                        "id": key,
                        "action": "revisar" if event["final"] == "REVISAR" else "repetir",
                        "reason": event["final_reason"],
                    }
                )
    print(
        json.dumps(
            {"por_lote": totals, "pendientes": pending}, ensure_ascii=False, indent=2, allow_nan=False
        )
    )


if __name__ == "__main__":
    main()
