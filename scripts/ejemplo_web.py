"""Genera demo/ejemplo.json: el menú de ejemplo de cada tienda que la página muestra mientras la persona arma el suyo.

Sale del planeador real. Vuelve a correrlo cuando cambien los precios, las recetas o el planeador:
    python scripts/ejemplo_web.py
"""

import json
import runpy
import sys
from pathlib import Path

DEMO = Path(__file__).resolve().parent.parent / "demo"
sys.path.insert(0, str(DEMO.parent / "src"))

PARAMS = {
    "presupuesto_cop": 150000,
    "dias": 7,
    "personas": 2,
    "electrodomesticos": ["estufa"],
    "comidas": ["almuerzo", "cena"],
    "tengo_en_casa": ["sal", "aceite"],
}


def generar() -> dict:
    armar = runpy.run_path(str(DEMO / "boot.py"))["armar"]
    return {t: json.loads(armar(json.dumps({**PARAMS, "tienda": t}))) for t in ("d1", "ara")}


if __name__ == "__main__":
    (DEMO / "ejemplo.json").write_text(json.dumps(generar(), ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
