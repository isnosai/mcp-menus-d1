"""Base de precios: guarda lo que se vio y calcula con eso los catálogos de D1 y Ara.

datos/historial_precios.csv es la fuente de verdad: una línea por precio visto, nunca se borra.
Los catálogos de src/menus_d1/data se generan; no se editan a mano.

  python scripts/precios.py agregar-d1 precios.json      # salida de scripts/leer_d1.js
  python scripts/precios.py agregar ara ara-papa-2500 9900 --fuente tirilla --tipo regular --ref "Cali"
  python scripts/precios.py construir                    # rehace los catálogos
  python scripts/precios.py medir                        # qué tanto falla el cálculo de Ara

Precio de un producto de Ara, en este orden:
1. visto: precio de Ara de los últimos 180 días que no sea promoción. Va tal cual.
2. ajustado: precio de Ara más viejo, movido con lo que cambió el producto parecido de D1 desde
   entonces. Si no hay precio de D1 de esa época, con la inflación anual del DANE.
3. estimado: nunca se ha visto en Ara. Precio por unidad del parecido de D1 por la relación típica Ara/D1.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
HISTORIAL = RAIZ / "datos" / "historial_precios.csv"
PRODUCTOS_ARA = RAIZ / "datos" / "productos_ara.csv"
DATOS = RAIZ / "src" / "menus_d1" / "data"
CAMPOS = ["fecha", "tienda", "producto", "precio_cop", "tipo", "fuente", "ref"]
TIPOS = ("regular", "promo", "sin_dato")
FUENTES = ("pagina", "folleto", "tirilla", "estante")

DIAS_VISTO = 180
DIAS_CERCA = 30  # qué tan cerca debe estar un precio de D1 para servir de punto de partida
TOPE_AJUSTE = 0.25  # más movimiento que esto pide mirar el producto, no multiplicarlo
SALTO = 0.25
MARGEN_AJUSTADO = 0.10
# Variación anual del IPC a noviembre de 2026.
# https://www.dane.gov.co/files/operaciones/IPC/nov2026/bol-IPC-nov2026.pdf
IPC_ANUAL = 0.0662


def hoy_colombia() -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=5)).date().isoformat()


def dias(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def leer_csv(ruta: Path) -> list[dict]:
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def leer_historial() -> list[dict]:
    filas = leer_csv(HISTORIAL)
    for f in filas:
        f["precio_cop"] = int(f["precio_cop"])
    return filas


def agregar(filas: list[dict]) -> None:
    with open(HISTORIAL, "a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, CAMPOS, lineterminator="\n").writerows(filas)


class Base:
    def __init__(self, historial: list[dict], productos_ara: list[dict], d1: dict[str, dict], fecha: str):
        self.fecha, self.ara, self.d1 = fecha, productos_ara, d1
        self.vistos: dict[str, list[dict]] = {}
        for f in historial:  # el orden del archivo desempata dos precios del mismo día
            if f["tipo"] != "promo" and f["fecha"] <= fecha:
                self.vistos.setdefault(f["producto"], []).append(f)
        for v in self.vistos.values():
            v.sort(key=lambda f: f["fecha"])
        pares = self.pares()
        self.factor = min(1.25, max(0.8, statistics.median(pares.values()))) if pares else 1.0
        errores = [abs(self.factor / r - 1) for r in pares.values()]
        self.margen_estimado = max(0.1, math.ceil(statistics.mean(errores) * 20) / 20) if errores else 0.25

    def ultimo(self, pid: str) -> dict | None:
        return (self.vistos.get(pid) or [None])[-1]

    def unidad_d1(self, pid: str) -> float:
        return self.ultimo(pid)["precio_cop"] / self.d1[pid]["cantidad"]

    def indice(self, ref: str, desde: str) -> float:
        """Cuánto se ha movido el producto de D1 desde esa fecha; sin dato de la época, la inflación."""
        cerca = [f for f in self.vistos.get(ref, []) if abs(dias(f["fecha"], desde)) <= DIAS_CERCA]
        if cerca:
            base = min(cerca, key=lambda f: abs(dias(f["fecha"], desde)))
            x = self.ultimo(ref)["precio_cop"] / base["precio_cop"]
        else:
            x = (1 + IPC_ANUAL) ** (max(0, dias(desde, self.fecha)) / 365)
        return min(1 + TOPE_AJUSTE, max(1 - TOPE_AJUSTE, x))

    def ajustado(self, p: dict) -> float:
        v = self.ultimo(p["id"])
        return v["precio_cop"] * self.indice(p["referencia_d1"], v["fecha"])

    def pares(self) -> dict[str, float]:
        """Relación Ara/D1 por unidad, a precios de hoy, en lo que sí se ha visto en Ara."""
        return {p["id"]: self.ajustado(p) / float(p["cantidad"]) / self.unidad_d1(p["referencia_d1"])
                for p in self.ara if self.ultimo(p["id"])}

    def precio_ara(self, p: dict) -> dict:
        v = self.ultimo(p["id"])
        if v and dias(v["fecha"], self.fecha) <= DIAS_VISTO:
            precio, fuente, margen, url, fecha = v["precio_cop"], v["fuente"], 0.0, v["ref"], v["fecha"]
        elif v:
            precio, fuente, margen, url, fecha = redondear(self.ajustado(p)), "ajustado", MARGEN_AJUSTADO, v["ref"], v["fecha"]
        else:
            ref = p["referencia_d1"]
            precio = redondear(self.unidad_d1(ref) * float(p["cantidad"]) * self.factor)
            fuente, margen, url, fecha = "estimado", self.margen_estimado, "", self.ultimo(ref)["fecha"]
        return {"id": p["id"], "nombre": p["nombre"], "categoria": p["categoria"], "cantidad": num(p["cantidad"]), "unidad": p["unidad"],
                "precio_cop": precio, "url": url if url.startswith("https://") else "", "fecha_precio": fecha,
                "fuente_precio": fuente, "aproximado": margen > 0, "margen": margen}


def num(x: str) -> float | int:
    f = float(x)
    return int(f) if f.is_integer() else f


def redondear(x: float) -> int:
    return int(math.ceil(x / 50 - 1e-9) * 50)


def cargar(fecha: str) -> tuple[Base, dict]:
    cat = json.loads((DATOS / "catalogo_d1.json").read_text("utf-8"))
    return Base(leer_historial(), leer_csv(PRODUCTOS_ARA), {p["id"]: p for p in cat["productos"]}, fecha), cat


def catalogos(fecha: str) -> tuple[dict, dict]:
    base, d1 = cargar(fecha)
    for p in d1["productos"]:
        v = base.ultimo(p["id"])
        p["precio_cop"], p["fecha_precio"] = v["precio_cop"], v["fecha"]
    equivalencias: dict[str, list[str]] = {}
    for p in base.ara:
        equivalencias.setdefault(p["ingrediente"], []).append(p["id"])
    ara = {
        "_aviso": "Generado por scripts/precios.py. 'folleto', 'tirilla' y 'estante' son precios vistos en Ara; 'ajustado' es un precio viejo de Ara "
                  "actualizado con un índice; 'estimado' sale de un producto parecido de D1. Proyecto no oficial, sin relación con Ara ni con Jerónimo Martins Colombia S.A.S.",
        "fuente": "https://aratiendas.com/", "moneda": "COP", "calculado_el": fecha,
        "equivalencias": equivalencias, "productos": [base.precio_ara(p) for p in base.ara],
    }
    return d1, ara


def escribir(nombre: str, datos: dict) -> None:
    (DATOS / nombre).write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", "utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fecha", default=hoy_colombia(), help="AAAA-MM-DD; hoy en Colombia si no se pone")
    sub = ap.add_subparsers(dest="orden", required=True)
    a = sub.add_parser("agregar-d1")
    a.add_argument("archivo", type=Path)
    a = sub.add_parser("agregar")
    a.add_argument("tienda", choices=["d1", "ara"])
    a.add_argument("producto")
    a.add_argument("precio", type=int)
    a.add_argument("--fuente", choices=FUENTES, required=True)
    a.add_argument("--tipo", choices=TIPOS, default="regular")
    a.add_argument("--ref", default="")
    sub.add_parser("construir")
    sub.add_parser("medir")
    args = ap.parse_args(argv)
    date.fromisoformat(args.fecha)
    base, d1 = cargar(args.fecha)

    if args.orden == "agregar-d1":
        nuevos, raros = [], []
        for pid, precio in json.loads(args.archivo.read_text("utf-8")).items():
            antes = base.ultimo(pid)
            if pid not in base.d1 or not antes:
                continue
            cambio = precio / antes["precio_cop"] - 1
            linea = f"- {base.d1[pid]['nombre']}: {antes['precio_cop']} → {precio} ({cambio:+.0%})"
            if not 1 / 3 <= precio / antes["precio_cop"] <= 3:
                raros.append(linea + " **no se guardó: parece un error de lectura**")
                continue
            if cambio:
                raros.append(linea + (" **revisar: saltó más de 25%**" if abs(cambio) > SALTO else ""))
            nuevos.append(dict(zip(CAMPOS, [args.fecha, "d1", pid, precio, "regular", "pagina", base.d1[pid]["url"]])))
        agregar(nuevos)
        print(f"{len(nuevos)} de {len(base.d1)} precios de D1 leídos el {args.fecha}.\n\n" + ("\n".join(raros) or "Ninguno cambió."))
    elif args.orden == "agregar":
        conocidos = base.d1 if args.tienda == "d1" else {p["id"] for p in base.ara}
        if args.producto not in conocidos or args.precio <= 0:
            print("Producto desconocido o precio inválido.", file=sys.stderr)
            return 2
        agregar([dict(zip(CAMPOS, [args.fecha, args.tienda, args.producto, args.precio, args.tipo, args.fuente, args.ref]))])
    elif args.orden == "construir":
        d1, ara = catalogos(args.fecha)
        escribir("catalogo_d1.json", d1)
        escribir("catalogo_ara.json", ara)
        cuenta = statistics.multimode(p["fuente_precio"] for p in ara["productos"])
        aprox = sum(p["aproximado"] for p in ara["productos"])
        print(f"Ara: {len(ara['productos']) - aprox} precios vistos y {aprox} aproximados (lo más común: {', '.join(cuenta)}).")
    else:
        pares = base.pares()
        for pid, r in sorted(pares.items(), key=lambda t: t[1]):
            print(f"{pid:22} Ara/D1 {r:5.2f}   el cálculo se equivocaría {base.factor / r - 1:+.0%}")
        print(f"\n{len(pares)} productos comparables. Relación típica {base.factor:.2f}; margen de los estimados ±{base.margen_estimado:.0%}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
