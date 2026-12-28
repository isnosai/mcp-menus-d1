"""Genera demo/demo.gif: una terminal que corre menus-d1-demo con la salida real del planeador.

Uso: PYTHONPATH=src python scripts/make_gif.py
"""

import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
COMANDO = ["--presupuesto", "120000", "--dias", "5", "--personas", "2", "--con", "estufa", "freidora de aire", "--tengo", "sal", "aceite", "ajo"]
VISIBLE = '$ menus-d1-demo --presupuesto 120000 --dias 5 --personas 2 \\\n    --con estufa "freidora de aire" --tengo sal aceite ajo'

ANCHO, FILAS, TAM = 1100, 30, 15
FUENTE = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", TAM)
NEGRITA = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", TAM)
ALTO_LINEA = TAM + 6
MARGEN, BARRA = 18, 34
ALTO = BARRA + MARGEN * 2 + ALTO_LINEA * FILAS
FONDO, TEXTO, VERDE, AMARILLO, GRIS, CIAN = (24, 26, 33), (230, 232, 236), (124, 214, 120), (240, 200, 90), (140, 146, 160), (110, 200, 230)

REEMPLAZOS = {"🍽️ ": "", "🛒 ": "", "⏰": "»", "✅": "✓ alcanza", "⚠️": "!", "ℹ️ ": "· "}


def limpiar(t: str) -> str:
    for a, b in REEMPLAZOS.items():
        t = t.replace(a, b)
    return t


def color(linea: str):
    if linea.startswith("$") or linea.startswith("    --"):
        return VERDE, NEGRITA
    if linea.startswith("Menú") or linea.startswith("Lista de compras"):
        return CIAN, NEGRITA
    if linea.startswith("Compra") or linea.startswith("Lo que se come") or linea.startswith("Presupuesto"):
        return AMARILLO, NEGRITA
    if linea.strip().startswith("»") or linea.startswith("—") or linea.startswith("·") or linea.startswith("Precios"):
        return GRIS, FUENTE
    return TEXTO, FUENTE


def cuadro(lineas: list[str], cursor: bool = False) -> Image.Image:
    img = Image.new("RGB", (ANCHO, ALTO), FONDO)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, ANCHO, BARRA], fill=(44, 47, 56))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([14 + i * 22, 11, 26 + i * 22, 23], fill=c)
    d.text((ANCHO // 2 - 120, 9), "menus-d1 · Isnos AI", font=FUENTE, fill=GRIS)
    vista = lineas[-FILAS:]
    for i, l in enumerate(vista):
        col, f = color(l)
        d.text((MARGEN, BARRA + MARGEN + i * ALTO_LINEA), l, font=f, fill=col)
    if cursor:
        y = BARRA + MARGEN + (len(vista) - 1) * ALTO_LINEA
        x = MARGEN + int(d.textlength(vista[-1], font=NEGRITA))
        d.rectangle([x + 2, y, x + 10, y + TAM + 2], fill=TEXTO)
    return img


def main() -> None:
    salida = subprocess.run(
        [sys.executable, "-m", "menus_d1.cli", *COMANDO], capture_output=True, text=True, check=True,
        env={"PYTHONPATH": str(RAIZ / "src")},
    ).stdout
    salida_l = [limpiar(l) for l in salida.splitlines() if not l.startswith("ℹ️")]
    cuadros, duraciones = [], []
    escrito = ""
    for ch in VISIBLE:
        escrito += ch
        cuadros.append(cuadro(escrito.split("\n"), cursor=True))
        duraciones.append(35)
    cuadros.append(cuadro(escrito.split("\n")))
    duraciones.append(600)
    pantalla = escrito.split("\n") + [""]
    for l in salida_l:
        pantalla.append(l)
        cuadros.append(cuadro(pantalla))
        duraciones.append(260 if l.startswith("Día") else 120)
    duraciones[-1] = 1500
    # Cuadro final: comando, resumen y menú, para que el GIF termine en lo importante.
    corte = next(i for i, l in enumerate(salida_l) if l.startswith("Lista de compras"))
    n_items = sum(1 for l in salida_l if l.startswith("☐"))
    final = escrito.split("\n") + [""] + salida_l[:corte] + [f"Lista de compras: {n_items} productos en paquetes reales de D1, por sección."]
    cuadros.append(cuadro(final))
    duraciones.append(6000)
    destino = RAIZ / "demo" / "demo.gif"
    cuadros[0].save(destino, save_all=True, append_images=cuadros[1:], duration=duraciones, loop=0, optimize=True)
    print(destino, len(cuadros), "cuadros", destino.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
