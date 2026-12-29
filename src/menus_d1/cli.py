"""Prueba rápida en la terminal, sin cliente MCP: imprime el menú listo para WhatsApp."""

from __future__ import annotations

import argparse
import json
import sys

from .catalog import TIENDAS, Catalogo
from .planner import Planeador, como_texto


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="menus-d1-demo", description="Arma un menú con productos de D1 o Ara (proyecto no oficial).")
    p.add_argument("--tienda", choices=list(TIENDAS), default="d1")
    p.add_argument("--presupuesto", type=int, help="Presupuesto total en COP, p. ej. 150000")
    p.add_argument("--dias", type=int, default=7)
    p.add_argument("--personas", type=int, default=2)
    p.add_argument("--con", nargs="*", default=["estufa"], metavar="APARATO", help="Electrodomésticos: estufa, horno, 'freidora de aire'...")
    p.add_argument("--comidas", nargs="*", default=["almuerzo", "cena"])
    p.add_argument("--dieta", nargs="*", default=[])
    p.add_argument("--evitar", nargs="*", default=[])
    p.add_argument("--tengo", nargs="*", default=[], help="Lo que ya tienes en casa: sal aceite ...")
    p.add_argument("--sin-fruta", action="store_true")
    p.add_argument("--json", action="store_true", help="Salida completa en JSON")
    a = p.parse_args(argv)
    try:
        menu = Planeador(Catalogo.cargar(tienda=a.tienda)).armar_menu(
            dias=a.dias, personas=a.personas, presupuesto_cop=a.presupuesto, electrodomesticos=a.con,
            comidas=a.comidas, dieta=a.dieta, evitar=a.evitar, tengo_en_casa=a.tengo, incluir_fruta=not a.sin_fruta,
        )
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(menu, ensure_ascii=False, indent=1) if a.json else como_texto(menu))
    if not a.json:
        for aviso in menu["avisos"][:-2]:
            print("ℹ️ " + aviso)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
