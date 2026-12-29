"""Catálogo de productos por tienda (muestra local + precios cacheados opcionales de D1)."""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any


TIENDAS = {
    "d1": {"nombre": "D1", "archivo": "catalogo_d1.json", "sitio": "d1.com.co"},
    "ara": {"nombre": "Ara", "archivo": "catalogo_ara.json", "sitio": "aratiendas.com"},
}


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para buscar sin importar cómo se escriba."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


@dataclass
class Producto:
    id: str
    nombre: str
    categoria: str
    cantidad: float
    unidad: str  # "g", "ml" o "und"
    precio_cop: int
    url: str
    fecha_precio: str
    fuente_precio: str = "muestra"  # "muestra", "folleto", "en_vivo"...
    aproximado: bool = False  # el precio es una estimación, no una lectura de la tienda
    margen: float = 0.0  # cuánto puede fallar el precio: 0.2 es 20% por encima o por debajo

    @property
    def precio_por_unidad(self) -> float:
        return self.precio_cop / self.cantidad

    def como_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "nombre": self.nombre,
            "categoria": self.categoria,
            "presentacion": f"{_fmt_num(self.cantidad)} {self.unidad}",
            "precio_cop": self.precio_cop,
            "precio_texto": formatear_cop(self.precio_cop),
            "fecha_precio": self.fecha_precio,
            "fuente_precio": self.fuente_precio,
            "aproximado": self.aproximado,
            "margen": self.margen,
            "url": self.url,
        }


def _fmt_num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def formatear_cop(valor: float) -> str:
    """12345.6 -> '$12.346' (formato colombiano)."""
    return "$" + f"{round(valor):,}".replace(",", ".")


@dataclass
class Catalogo:
    productos: dict[str, Producto]
    aviso: str = ""
    sobrescritos: set[str] = field(default_factory=set)
    tienda: str = "d1"
    # Ingrediente del recetario -> productos de esta tienda. Vacío: las recetas ya apuntan a sus productos (D1).
    equivalencias: dict[str, list[str]] = field(default_factory=dict)

    @property
    def nombre_tienda(self) -> str:
        return TIENDAS[self.tienda]["nombre"]

    @property
    def sitio(self) -> str:
        return TIENDAS[self.tienda]["sitio"]

    @classmethod
    def cargar(cls, ruta: Path | None = None, cache_precios: dict[str, dict] | None = None, tienda: str = "d1") -> "Catalogo":
        if tienda not in TIENDAS:
            raise ValueError(f"No conozco la tienda '{tienda}'. Tiendas: " + ", ".join(TIENDAS) + ".")
        if ruta is None:
            texto = resources.files("menus_d1.data").joinpath(TIENDAS[tienda]["archivo"]).read_text("utf-8")
        else:
            texto = Path(ruta).read_text("utf-8")
        datos = json.loads(texto)
        productos = {p["id"]: Producto(**p) for p in datos["productos"]}
        cat = cls(productos=productos, aviso=datos.get("_aviso", ""), tienda=tienda, equivalencias=datos.get("equivalencias", {}))
        if cache_precios:
            cat.aplicar_precios(cache_precios)
        return cat

    def aplicar_precios(self, precios: dict[str, dict]) -> None:
        """Sobrescribe precios con lecturas en vivo cacheadas: {id: {precio_cop, fecha}}."""
        for pid, info in precios.items():
            p = self.productos.get(pid)
            if p and info.get("precio_cop") and "out" not in str(info.get("disponible") or ""):
                p.precio_cop = int(info["precio_cop"])
                p.fecha_precio = info.get("fecha", p.fecha_precio)
                p.fuente_precio = "en_vivo"
                self.sobrescritos.add(pid)

    def obtener(self, pid: str) -> Producto | None:
        return self.productos.get(str(pid).strip())

    def buscar(self, consulta: str, categoria: str | None = None, limite: int = 10) -> list[Producto]:
        palabras = [w for w in normalizar(consulta).split() if w]
        resultados: list[tuple[int, float, Producto]] = []
        for p in self.productos.values():
            if categoria and normalizar(categoria) not in normalizar(p.categoria):
                continue
            nombre = normalizar(p.nombre)
            aciertos = sum(1 for w in palabras if w in nombre or w.rstrip("s") in nombre)
            if palabras and aciertos == 0:
                continue
            resultados.append((-aciertos, p.precio_por_unidad, p))
        resultados.sort(key=lambda t: (t[0], t[1]))
        return [p for _, _, p in resultados[: max(1, limite)]]

    def categorias(self) -> list[str]:
        return sorted({p.categoria for p in self.productos.values()})

    def fecha_mas_antigua(self, ids: list[str] | None = None) -> str:
        fechas = [self.productos[i].fecha_precio for i in (ids or self.productos) if i in self.productos]
        return min(fechas) if fechas else ""
