# Se ejecuta dentro de Pyodide (navegador). Carga el planeador real del paquete menus_d1.
import json
from menus_d1.catalog import Catalogo
from menus_d1.planner import Planeador, como_texto

_PL = Planeador(Catalogo.cargar())


def armar(params_json: str) -> str:
    p = json.loads(params_json)
    try:
        menu = _PL.armar_menu(**p)
    except ValueError as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)
    menu["texto"] = como_texto(menu)
    return json.dumps(menu, ensure_ascii=False)


def receta(rid: str, aparatos_json: str, personas: int) -> str:
    try:
        return json.dumps(_PL.receta(rid, json.loads(aparatos_json), int(personas)), ensure_ascii=False)
    except ValueError as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)
