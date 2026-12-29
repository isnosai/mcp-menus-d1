# Se ejecuta dentro de Pyodide (navegador). Carga el planeador real del paquete menus_d1.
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
        menu = _planeador(p.pop("tienda", "d1")).armar_menu(**p)
    except ValueError as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)
    menu["texto"] = como_texto(menu)
    return json.dumps(menu, ensure_ascii=False)


def receta(rid: str, aparatos_json: str, personas: int, tienda: str = "d1") -> str:
    try:
        return json.dumps(_planeador(tienda).receta(rid, json.loads(aparatos_json), int(personas)), ensure_ascii=False)
    except ValueError as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)
