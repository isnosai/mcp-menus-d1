import json
import runpy
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_el_ejemplo_de_la_portada_esta_al_dia():
    guardado = json.loads((RAIZ / "demo/ejemplo.json").read_text("utf-8"))
    actual = runpy.run_path(str(RAIZ / "scripts/ejemplo_web.py"))["generar"]()
    assert guardado == actual, "Corre: python scripts/ejemplo_web.py"


def test_el_ejemplo_trae_las_recetas_completas():
    ejemplos = json.loads((RAIZ / "demo/ejemplo.json").read_text("utf-8"))
    assert {t: m["resumen"]["tienda"] for t, m in ejemplos.items()} == {"d1": "D1", "ara": "Ara"}
    for menu in ejemplos.values():
        assert menu["resumen"]["alcanza"]
        for dia in menu["menu"]:
            for c in dia["comidas"]:
                assert menu["recetas"][c["receta_id"]]["pasos"]


def test_filtros_de_la_pagina_excluyen_lo_que_prometen():
    """Los términos de NO_COMEMOS en demo/index.html deben sacar de verdad esos ingredientes."""
    from menus_d1.catalog import Catalogo
    from menus_d1.planner import Planeador

    pl = Planeador(Catalogo.cargar())
    grupos = {
        "pescado": ["atún", "tilapia"],
        "camarones": ["camarón"],
        "pollo": ["pollo"],
        "res": ["carne molida"],
        "huevo": ["huevo"],
        "granos": ["fríjol", "lenteja", "garbanzo", "arveja"],
    }
    html = (RAIZ / "demo/index.html").read_text("utf-8")
    for clave, terminos in grupos.items():
        assert f'["{clave}", ' in html and json.dumps(terminos, ensure_ascii=False, separators=(", ", ": ")) in html
        menu = pl.armar_menu(dias=7, evitar=terminos, electrodomesticos=["estufa"])
        for f in menu["lista_de_compras"]:
            assert not any(t in f["ingrediente"] for t in terminos), (clave, f["ingrediente"])
