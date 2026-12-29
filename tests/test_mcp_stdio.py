"""Prueba de punta a punta: arranca el servidor por stdio y lo usa como lo haría Claude Desktop."""

import json
import os
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SRC = str(Path(__file__).resolve().parents[1] / "src")


def _attr(obj, camel, snake):
    """El SDK 1.x usa camelCase y el 2.x snake_case en los modelos."""
    return getattr(obj, camel, None) if hasattr(obj, camel) else getattr(obj, snake, None)


def _datos(res):
    sc = _attr(res, "structuredContent", "structured_content")
    if sc:
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(res.content[0].text)


async def _sesion():
    params = StdioServerParameters(command=sys.executable, args=["-m", "menus_d1"], env={**os.environ, "PYTHONPATH": SRC})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            herramientas = {t.name: t for t in (await s.list_tools()).tools}
            assert {"buscar_productos", "ver_producto", "listar_recetas", "ver_receta", "armar_menu", "calcular_lista_de_compras"} <= set(herramientas)
            assert "actualizar_precios" not in herramientas  # apagado por defecto
            assert _attr(herramientas["armar_menu"].annotations, "readOnlyHint", "read_only_hint") is True

            assert _attr(herramientas["armar_menu"], "outputSchema", "output_schema")
            busc = _datos(await s.call_tool("buscar_productos", {"consulta": "arroz"}))
            assert "Arroz" in busc["resultados"][0]["nombre"]

            menu = _datos(await s.call_tool("armar_menu", {
                "presupuesto_cop": 150000, "dias": 5, "personas": 3,
                "electrodomesticos": ["estufa", "olla arrocera", "air fryer"], "tengo_en_casa": ["sal", "aceite"],
            }))
            assert menu["resumen"]["dias"] == 5 and menu["lista_de_compras"]

            rid = menu["menu"][0]["comidas"][0]["receta_id"]
            receta = _datos(await s.call_tool("ver_receta", {"receta_id": rid, "electrodomesticos": ["estufa", "olla arrocera", "air fryer"], "personas": 3}))
            assert receta["pasos"]

            wa = _datos(await s.call_tool("armar_menu", {"presupuesto_cop": 100000, "dias": 3, "formato": "whatsapp"}))
            assert "☐" in wa["texto"]

            lista = _datos(await s.call_tool("calcular_lista_de_compras", {"recetas": [{"receta_id": "lentejas-arroz", "veces": 2}]}))
            assert lista["total_cop"] > 0

            ara = _datos(await s.call_tool("armar_menu", {"dias": 3, "tienda": "ara"}))
            assert ara["resumen"]["tienda"] == "Ara"

            malo = await s.call_tool("ver_producto", {"producto_id": "000"})
            assert _attr(malo, "isError", "is_error")

            prompts = (await s.list_prompts()).prompts
            assert any(p.name == "planear_semana" for p in prompts)
            recursos = {str(x.uri) for x in (await s.list_resources()).resources}
            assert "menus-d1://recetas" in recursos
            return menu


def test_servidor_por_stdio():
    menu = anyio.run(_sesion)
    assert menu["resumen"]["total_cop"] <= 150000
