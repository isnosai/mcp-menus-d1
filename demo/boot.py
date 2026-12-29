# Se ejecuta dentro de Pyodide (navegador). Carga el planeador real del paquete menus_d1.
# También lo usa scripts/ejemplo_web.py para generar el menú de ejemplo de la portada.
import json
from functools import lru_cache

from menus_d1.catalog import Catalogo
from menus_d1.planner import Planeador, como_texto

@lru_cache
def _planeador(tienda: str) -> Planeador:
    return Planeador(Catalogo.cargar(tienda=tienda))


def armar(params_json: str) -> str:
    p = json.loads(params_json)
    try:
        pl = _planeador(p.pop("tienda", "d1"))
        menu = pl.armar_menu(**p)
    except ValueError as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)
    menu["texto"] = como_texto(menu)
    # Recetas completas: así se abren al instante y también desde el menú guardado, sin el motor.
    r = menu["resumen"]
    menu["recetas"] = {rid: pl.receta(rid, r["electrodomesticos"], r["personas"]) for rid in menu["recetas"]}
    return json.dumps(menu, ensure_ascii=False)
