"""Lectura en vivo, opcional y cuidadosa, de precios en d1.com.co.

Apagada por defecto. Se activa con la variable de entorno MENUS_D1_EN_VIVO=1.

Reglas que sigue:
- Solo abre páginas de producto (/p) que ya están en el catálogo local.
- Respeta robots.txt; si no lo puede leer o no lo permite, no lee nada.
- Una solicitud cada 3 segundos como mínimo y 5 por llamada como máximo.
- Guarda cada precio en caché 24 horas en ~/.cache/isnos-mcp-menus-d1/.
- Se identifica con un User-Agent genérico, sin datos personales.
- Si el sitio responde con un error o un bloqueo, se detiene y no lo intenta rodear.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

USER_AGENT = "isnos-mcp-menus-d1/0.1 (+proyecto abierto no comercial; menus por presupuesto)"
INTERVALO_S = 3.0
MAX_POR_LLAMADA = 5
TTL_SIN_PRECIO_S = 6 * 3600
MAX_BYTES = 2_000_000
TTL_S = 24 * 3600
BASE = "https://www.d1.com.co"

_META_PRECIO = re.compile(
    r"""<meta[^>]+property=["']product:price:amount["'][^>]+content=["']([\d.,]+)["']""", re.I
)
_META_PRECIO_INV = re.compile(
    r"""<meta[^>]+content=["']([\d.,]+)["'][^>]+property=["']product:price:amount["']""", re.I
)
_META_DISPONIBLE = re.compile(r"""property=["']product:availability["'][^>]+content=["']([a-z_ ]+)["']""", re.I)


def activado() -> bool:
    return os.environ.get("MENUS_D1_EN_VIVO", "").strip().lower() in {"1", "true", "si", "sí", "yes"}


def directorio_cache() -> Path:
    base = os.environ.get("MENUS_D1_CACHE") or os.path.join(Path.home(), ".cache", "isnos-mcp-menus-d1")
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


def leer_cache() -> dict[str, dict]:
    archivo = directorio_cache() / "precios.json"
    if not archivo.exists():
        return {}
    try:
        return json.loads(archivo.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _guardar_cache(datos: dict[str, dict]) -> None:
    (directorio_cache() / "precios.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), "utf-8")


def extraer_precio(html: str) -> tuple[int | None, str | None]:
    """Lee el precio de las metaetiquetas Open Graph de producto que publica la página."""
    m = _META_PRECIO.search(html) or _META_PRECIO_INV.search(html)
    precio = None
    if m:
        crudo = m.group(1)
        # "7490", "7490.00" o "7.490": quedarnos con pesos enteros.
        if re.fullmatch(r"\d+([.,]\d{1,2})?", crudo):
            precio = int(round(float(crudo.replace(",", "."))))
        else:
            precio = int(re.sub(r"[.,]", "", crudo))
    d = _META_DISPONIBLE.search(html)
    return precio, (d.group(1).lower() if d else None)


class LectorD1:
    def __init__(self, abrir=None, dormir=time.sleep, reloj=time.monotonic):
        self._abrir = abrir or self._abrir_http
        self._dormir = dormir
        self._reloj = reloj
        self._ultima = 0.0
        self._robots: urllib.robotparser.RobotFileParser | None = None

    @staticmethod
    def _abrir_http(url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "es-CO"})
        with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310 (solo https://www.d1.com.co)
            if not r.geturl().startswith(BASE + "/"):
                raise URLError("redirigió fuera de www.d1.com.co")
            return r.read(MAX_BYTES).decode("utf-8", "replace")

    def _esperar_turno(self) -> None:
        espera = INTERVALO_S - (self._reloj() - self._ultima)
        if espera > 0:
            self._dormir(espera)
        self._ultima = self._reloj()

    def _permitido(self, url: str) -> bool:
        if self._robots is None:
            rp = urllib.robotparser.RobotFileParser()
            self._esperar_turno()
            try:
                rp.parse(self._abrir(BASE + "/robots.txt").splitlines())
            except Exception:  # noqa: BLE001 - sin robots.txt legible no leemos nada
                return False
            self._robots = rp
        return self._robots.can_fetch(USER_AGENT, url)

    def actualizar(self, productos: list, limite: int = MAX_POR_LLAMADA) -> dict:
        cache = leer_cache()
        ahora = time.time()
        leidos, omitidos, errores = [], [], []
        def vencido(pid: str) -> bool:
            e = cache.get(pid, {})
            ttl = TTL_S if e.get("precio_cop") else TTL_SIN_PRECIO_S
            return ahora - e.get("ts", 0) > ttl

        pendientes = [p for p in productos if vencido(p.id)]
        for p in productos:
            if p not in pendientes:
                omitidos.append({"id": p.id, "motivo": "en caché (menos de 24 h)"})
        for p in pendientes[: max(0, min(limite, MAX_POR_LLAMADA))]:
            if not p.url.startswith(BASE + "/") or not p.url.endswith("/p"):
                omitidos.append({"id": p.id, "motivo": "no es una página de producto de D1"})
                continue
            if not self._permitido(p.url):
                errores.append({"id": p.id, "motivo": "robots.txt no lo permite o no se pudo leer; me detengo"})
                break
            self._esperar_turno()
            try:
                precio, disponible = extraer_precio(self._abrir(p.url))
            except HTTPError as e:
                errores.append({"id": p.id, "motivo": f"D1 respondió {e.code}; me detengo sin reintentar"})
                break
            except (URLError, TimeoutError, OSError) as e:
                errores.append({"id": p.id, "motivo": f"sin conexión ({e.__class__.__name__}); me detengo"})
                break
            if precio is None or (disponible and "out" in disponible):
                cache[p.id] = {"precio_cop": None, "disponible": disponible, "ts": ahora}
                omitidos.append({"id": p.id, "motivo": "agotado" if precio else "la página no trae precio"})
                continue
            if not (p.precio_cop / 3 <= precio <= p.precio_cop * 3):
                omitidos.append({"id": p.id, "motivo": f"precio leído ({precio}) muy distinto al anterior ({p.precio_cop}); no lo uso"})
                continue
            cache[p.id] = {
                "precio_cop": precio,
                "disponible": disponible,
                "fecha": datetime.now(timezone.utc).date().isoformat(),
                "ts": ahora,
            }
            leidos.append({"id": p.id, "nombre": p.nombre, "precio_cop": precio, "antes_cop": p.precio_cop})
        for p in pendientes[max(0, min(limite, MAX_POR_LLAMADA)):]:
            omitidos.append({"id": p.id, "motivo": "límite de lecturas por llamada"})
        _guardar_cache(cache)
        return {"leidos": leidos, "omitidos": omitidos, "errores": errores, "cache": cache}


_LECTOR: LectorD1 | None = None


def lector() -> LectorD1:
    """Un solo lector por proceso, para que el ritmo y robots.txt se mantengan entre llamadas."""
    global _LECTOR
    if _LECTOR is None:
        _LECTOR = LectorD1()
    return _LECTOR
