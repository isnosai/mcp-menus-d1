"""Servidor MCP: menús por presupuesto y electrodomésticos con productos de D1 o Ara (Colombia).

Proyecto abierto y no comercial de Isnos AI. No está afiliado a D1 S.A.S. ni a Jerónimo Martins Colombia (Ara).
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

try:  # SDK oficial de MCP 2.x
    from mcp.server.mcpserver import MCPServer as _Servidor
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Servidor
    from mcp.server.fastmcp.exceptions import ToolError

from . import __version__, d1_live
from .catalog import Catalogo
from .planner import DIETAS, ELECTRODOMESTICOS, Planeador, como_texto, normalizar_dietas, normalizar_electrodomesticos

INSTRUCCIONES = """\
Arma menús para hogares en Colombia con productos y precios de D1 o Ara (pesos colombianos, COP),
según presupuesto, número de personas y los electrodomésticos que hay en casa.

Antes de llamar a armar_menu, si no lo sabes, pregunta en una sola pregunta: días, personas,
presupuesto, electrodomésticos y si ya tienen sal, aceite y ajo (van en tengo_en_casa).
Si no dicen electrodomésticos, armar_menu supone solo estufa; dilo.

- armar_menu devuelve menú por día, lista de compras en paquetes reales y el total.
  Muestra el total, si alcanza, el costo por plato, y lo que sobra. Respeta los avisos.
- Para los pasos de una receta usa ver_receta con el receta_id y los mismos electrodomésticos.
- Si la persona cambia algo (ya tiene arroz, no le gusta el atún), vuelve a llamar a armar_menu
  con tengo_en_casa o evitar en vez de editar el menú a mano.
- formato="whatsapp" devuelve un texto listo para pegar en un chat.
- tienda="d1" (por defecto) o "ara", según dónde mercan. Muchos precios de Ara son aproximados
  (aproximado=true): da el rango total_minimo_cop a total_maximo_cop, avisa si alcanza_seguro es false, y no afirmes que una tienda es más barata que la otra.
Aclara siempre que los precios tienen fecha y que el proyecto no es oficial de D1 ni de Ara.
"""

servidor = _Servidor("menus-d1", instructions=INSTRUCCIONES)

SOLO_LECTURA = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

Comida = Literal["desayuno", "almuerzo", "cena"]
Dieta = Literal["vegetariano", "pescetariano", "sin_cerdo", "sin_lacteos"]
Tienda = Literal["d1", "ara"]
TIENDA_DESC = "Dónde se hace la compra: 'd1' o 'ara'."
Categoria = Literal[
    "frutas-y-verduras", "pollo-carne-y-pescado", "carnes-frias", "lacteos-y-huevos", "congelados", "panaderia", "despensa"
]
APARATOS_DESC = "Electrodomésticos de la casa. Claves: " + ", ".join(ELECTRODOMESTICOS) + " (acepta sinónimos como 'air fryer' o 'arrocera')."

_estado: dict[Any, Any] = {"ultimos_ids": []}


def _catalogo(tienda: str = "d1") -> Catalogo:
    if ("cat", tienda) not in _estado:
        cache = d1_live.leer_cache() if tienda == "d1" and d1_live.activado() else {}
        cat = Catalogo.cargar(cache_precios=cache, tienda=tienda)
        _estado["plan", tienda] = Planeador(cat)
        _estado["cat", tienda] = cat
    return _estado["cat", tienda]


def _planeador(tienda: str = "d1") -> Planeador:
    _catalogo(tienda)
    return _estado["plan", tienda]


def _recordar_ids(resultado: dict) -> None:
    _estado["ultimos_ids"] = [c["id"] for f in resultado.get("lista_de_compras", []) for c in f["compra"]]


@servidor.tool(title="Buscar productos", annotations=SOLO_LECTURA)
def buscar_productos(
    consulta: Annotated[str, Field(description="Qué buscar, p. ej. 'arroz', 'pollo', 'huevo'. Vacío lista todo.")] = "",
    categoria: Annotated[Categoria | None, Field(description="Filtra por categoría.")] = None,
    limite: Annotated[int, Field(ge=1, le=50, description="Máximo de resultados.")] = 10,
    tienda: Annotated[Tienda, Field(description=TIENDA_DESC)] = "d1",
) -> dict[str, Any]:
    """Busca productos de D1 o Ara en el catálogo local, del más barato por gramo o unidad al más caro."""
    res = _catalogo(tienda).buscar(consulta, categoria, limite)
    return {"resultados": [p.como_dict() for p in res]}


@servidor.tool(title="Ver un producto", annotations=SOLO_LECTURA)
def ver_producto(
    producto_id: Annotated[str, Field(description="ID del producto, p. ej. '12000291' en D1.")],
    tienda: Annotated[Tienda, Field(description=TIENDA_DESC)] = "d1",
) -> dict[str, Any]:
    """Detalle y precio de un producto, con la fecha del precio y su página."""
    p = _catalogo(tienda).obtener(producto_id)
    if not p:
        raise ToolError(f"No encontré el producto {producto_id}. Usa buscar_productos para ver los IDs.")
    d = p.como_dict()
    d["precio_por_unidad"] = f"{p.precio_por_unidad:.1f} COP por {p.unidad}"
    return d


@servidor.tool(title="Listar recetas", annotations=SOLO_LECTURA)
def listar_recetas(
    electrodomesticos: Annotated[list[str] | None, Field(description=APARATOS_DESC + " Vacío muestra todas.")] = None,
    comida: Annotated[Comida | None, Field(description="Filtra por comida.")] = None,
    dieta: Annotated[list[Dieta] | None, Field(description="Restricciones que deben cumplir.")] = None,
    tienda: Annotated[Tienda, Field(description=TIENDA_DESC)] = "d1",
) -> dict[str, Any]:
    """Lista las recetas del recetario colombiano y con qué electrodomésticos se puede hacer cada una."""
    pl = _planeador(tienda)
    aparatos, desconocidos = normalizar_electrodomesticos(electrodomesticos or [])
    dietas, _ = normalizar_dietas(dieta or [])
    salida = []
    for r in pl.recetas:
        if (comida and comida not in r.comidas) or not r.cumple(dietas):
            continue
        v = r.variante_para(aparatos) if aparatos else min(r.variantes, key=lambda x: x["tiempo_min"])
        if aparatos and not v:
            continue
        salida.append({"id": r.id, "nombre": r.nombre, "comidas": r.comidas, "dieta": sorted(r.dieta), "tiempo_min": v["tiempo_min"],
                       "formas": [x["electrodomesticos"] for x in r.variantes]})
    res: dict[str, Any] = {"recetas": salida}
    if desconocidos:
        res["avisos"] = ["No reconocí: " + ", ".join(desconocidos) + ". Claves válidas: " + ", ".join(ELECTRODOMESTICOS) + "."]
    return res


@servidor.tool(title="Ver una receta", annotations=SOLO_LECTURA)
def ver_receta(
    receta_id: Annotated[str, Field(description="ID de la receta, p. ej. 'lentejas-arroz' (sale en armar_menu o listar_recetas).")],
    electrodomesticos: Annotated[list[str] | None, Field(description=APARATOS_DESC)] = None,
    personas: Annotated[int, Field(ge=1, le=12, description="Para cuántas personas.")] = 2,
    tienda: Annotated[Tienda, Field(description=TIENDA_DESC)] = "d1",
) -> dict[str, Any]:
    """Ingredientes, pasos, salsa y tip de una receta, adaptados a los electrodomésticos que hay."""
    try:
        return _planeador(tienda).receta(receta_id, electrodomesticos, personas)
    except ValueError as e:
        raise ToolError(str(e)) from e


@servidor.tool(title="Armar menú con presupuesto", annotations=SOLO_LECTURA)
def armar_menu(
    presupuesto_cop: Annotated[int | None, Field(ge=0, description="Presupuesto total en pesos para todo el periodo, p. ej. 150000.")] = None,
    dias: Annotated[int, Field(ge=1, le=14, description="Días a planear.")] = 7,
    personas: Annotated[int, Field(ge=1, le=12, description="Personas que comen.")] = 2,
    electrodomesticos: Annotated[list[str] | None, Field(description=APARATOS_DESC + " Si se omite, solo estufa.")] = None,
    comidas: Annotated[list[Comida] | None, Field(description="Comidas a planear. Por defecto almuerzo y cena.")] = None,
    dieta: Annotated[list[Dieta] | None, Field(description="Restricciones.")] = None,
    evitar: Annotated[list[str] | None, Field(description="Ingredientes que no quieren comer, p. ej. ['atún', 'salchicha'].")] = None,
    tengo_en_casa: Annotated[list[str] | None, Field(description="Ingredientes que ya tienen y no hay que comprar, p. ej. ['sal', 'aceite', 'arroz'].")] = None,
    incluir_fruta: Annotated[bool, Field(description="Agregar un banano por persona al día.")] = True,
    incluir_pasos: Annotated[bool, Field(description="Incluir ingredientes y pasos de cada receta (más largo). Si no, usa ver_receta.")] = False,
    formato: Annotated[Literal["datos", "whatsapp"], Field(description="'whatsapp' agrega un texto listo para pegar en un chat.")] = "datos",
    tienda: Annotated[Tienda, Field(description=TIENDA_DESC)] = "d1",
) -> dict[str, Any]:
    """Arma un menú de varios días dentro de un presupuesto en COP, con recetas que se pueden hacer con
    los electrodomésticos de la casa. Devuelve el menú por día, la lista de compras en paquetes reales de
    la tienda con total y sobrantes, y avisos. Con más presupuesto el menú es más variado; con menos repite
    los platos más baratos. Elige cada plato por lo que cuesta sumado a lo que ya se compró."""
    try:
        res = _planeador(tienda).armar_menu(
            dias=dias, personas=personas, presupuesto_cop=presupuesto_cop, electrodomesticos=electrodomesticos,
            comidas=comidas, dieta=dieta, evitar=evitar, tengo_en_casa=tengo_en_casa,
            incluir_fruta=incluir_fruta, incluir_pasos=incluir_pasos,
        )
    except ValueError as e:
        raise ToolError(str(e)) from e
    _recordar_ids(res)
    if formato == "whatsapp":
        return {"texto": como_texto(res), "resumen": res["resumen"], "avisos": res["avisos"]}
    return res


class RecetaPedida(BaseModel):
    receta_id: str = Field(description="ID de la receta, p. ej. 'arroz-con-pollo'.")
    veces: int = Field(1, ge=1, le=21, description="Cuántas veces se va a cocinar.")


@servidor.tool(title="Calcular lista de compras", annotations=SOLO_LECTURA)
def calcular_lista_de_compras(
    recetas: Annotated[list[RecetaPedida], Field(min_length=1, max_length=42, description="Recetas escogidas a mano.")],
    personas: Annotated[int, Field(ge=1, le=12, description="Personas que comen.")] = 2,
    tengo_en_casa: Annotated[list[str] | None, Field(description="Ingredientes que ya tienen.")] = None,
    tienda: Annotated[Tienda, Field(description=TIENDA_DESC)] = "d1",
) -> dict[str, Any]:
    """Lista de compras en paquetes de la tienda y su total para unas recetas escogidas a mano."""
    try:
        res = _planeador(tienda).lista_para([r.model_dump() for r in recetas], personas, tengo_en_casa)
    except ValueError as e:
        raise ToolError(str(e)) from e
    _recordar_ids(res)
    return res


@servidor.prompt(title="Planear la semana")
def planear_semana(presupuesto: str = "150000", personas: str = "2", electrodomesticos: str = "estufa", tienda: str = "D1") -> str:
    """Pide un menú semanal con presupuesto, personas y electrodomésticos."""
    return (
        f"Arma el menú de almuerzo y cena de esta semana para {personas} personas con {presupuesto} pesos, "
        f"comprando en {tienda}. En casa tenemos: {electrodomesticos}. Muéstrame el menú por día, la lista de compras "
        "con el total y cuánto sale cada plato."
    )


@servidor.resource("menus-d1://recetas", name="recetario", mime_type="application/json")
def recurso_recetas() -> str:
    """Recetario completo con ingredientes por persona y variantes por electrodoméstico."""
    pl = _planeador()
    return json.dumps(
        [{"id": r.id, "nombre": r.nombre, "comidas": r.comidas, "dieta": sorted(r.dieta), "ingredientes": r.ingredientes, "variantes": r.variantes, "salsa": r.salsa, "tip": r.tip} for r in pl.recetas],
        ensure_ascii=False,
    )


@servidor.resource("menus-d1://catalogo", name="catalogo-d1", mime_type="application/json")
def recurso_catalogo() -> str:
    """Muestra del catálogo de D1 con precio y fecha de cada producto."""
    cat = _catalogo()
    return json.dumps({"aviso": cat.aviso, "productos": [p.como_dict() for p in cat.productos.values()]}, ensure_ascii=False)


if d1_live.activado():

    @servidor.tool(
        title="Actualizar precios desde d1.com.co",
        annotations=ToolAnnotations(readOnlyHint=False, idempotentHint=True, openWorldHint=True),
    )
    def actualizar_precios(
        producto_ids: Annotated[list[str] | None, Field(max_length=5, description="IDs a actualizar. Vacío: los de la última lista de compras, hasta 5.")] = None,
    ) -> dict[str, Any]:
        """Lee de nuevo en d1.com.co los precios de hasta 5 productos (uno cada 3 s, respeta robots.txt,
        caché de 24 h). Abre páginas públicas de D1 en internet."""
        cat = _catalogo()
        ids = (producto_ids or _estado["ultimos_ids"] or [])[: d1_live.MAX_POR_LLAMADA]
        if not ids:
            raise ToolError("No hay productos para actualizar: pasa producto_ids o arma primero un menú.")
        prods = [cat.productos[i] for i in ids if i in cat.productos]
        res = d1_live.lector().actualizar(prods)
        cache = res.pop("cache")
        cat.aplicar_precios({p.id: cache[p.id] for p in prods if p.id in cache})
        return res


def main() -> None:
    servidor.run()


if __name__ == "__main__":
    main()
