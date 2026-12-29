# 🍽️ Menús D1 y Ara

**¿Qué cocino esta semana con la plata que tengo?**

Pensar todos los días qué hacer de comer cansa, y mercar sin un plan sale caro. Dinos dónde mercas, cuánto tienes y cuántos son en casa: te decimos qué cocinar cada día, qué comprar en D1 o Ara y cuánto te cuesta.

*Tell Claude your budget and what's in your kitchen. It plans the week's meals with products from D1 or Ara (Colombian discount grocers), a shopping list in real package sizes, and the cost per plate. English below.*

![Demo](demo/demo.gif)

> ⚠️ Proyecto abierto y **no oficial**, sin relación con D1 S.A.S. ni con Ara (Jerónimo Martins Colombia S.A.S.). Los nombres y logos de D1 y Ara son de sus dueños; se usan solo para identificar de dónde salen los productos y precios, y la licencia MIT de este proyecto no los cubre. Los precios de D1 son una muestra leída de páginas públicas de d1.com.co; los de Ara salen de sus folletos públicos y **la mayoría son aproximados**. Todos llevan fecha y pueden estar desactualizados. No se vende ni se cobra. No es asesoría nutricional: revisa alergias e intolerancias.

### 👉 [Arma tu menú en menus.isnosai.com](https://menus.isnosai.com)

Gratis, sin registrarte y sin instalar nada. Para la mayoría de personas, con eso basta.

**¿Usas Claude en tu computador?** También puedes conectarle Menús D1 y Ara y pedirle el menú conversando ([mira un ejemplo](docs/conversacion-ejemplo.md)). Esa conexión se llama *MCP*: es la forma de darle a un asistente como Claude una herramienta nueva, en este caso la de planear tu mercado. Abajo está [cómo instalarlo](#instalación).

---

## Español

### Qué hace

```
Tú:     Somos 2, tenemos $120.000 para 5 días, estufa y freidora de aire.
        Ya tenemos sal, aceite y ajo.
Claude: Te alcanza: la compra en D1 sale en $109.630 y cada plato
        sale a unos $2.800 en lo que se usa.
        Día 1: salchipapa casera · tortilla de papa con arroz
        Día 2: pasta con atún · sudado de pollo
        ...
        ⏰ El día 3 en la noche remoja los fríjoles y los garbanzos.
        🛒 1 × Papa Capira 2500 g, 2 × Arroz Diana 500 g, ...
```

- **Presupuesto real:** suma paquetes enteros, como en la caja. Si compras 2,5 kg de papa el lunes, la tortilla del miércoles casi no cuesta papa: el planeador elige cada plato por lo que agrega a la compra.
- **Electrodomésticos:** cada receta tiene versiones para estufa, horno, freidora de aire, olla arrocera, olla a presión, microondas, licuadora o sanduchera. Si solo tienes microondas, solo salen recetas de microondas.
- **Variedad según la plata:** con más presupuesto el menú varía más; con menos, repite los platos más baratos y te dice cuánto falta si no alcanza.
- **Cocina colombiana:** 38 recetas caseras, todas con un tip de cocina y 23 con su salsa (muslos en BBQ de panela y café, patacón con pollo en hogao, arepa-burger, arroz atollado, fríjoles con maduro…), fruta diaria y limonada de panela si hay licuadora.
- **Detalles de casa:** recordatorio para remojar los granos, una sola olla cuando un plato se repite seguido, lo que sobra de cada paquete y un texto listo para pegar en WhatsApp.

### Herramientas

| Herramienta | Para qué |
|---|---|
| `armar_menu` | Menú de 1 a 14 días por presupuesto (COP), personas, electrodomésticos, comidas, dieta, lo que no quieren y lo que ya tienen. `formato="whatsapp"` devuelve texto para compartir. |
| `ver_receta` | Ingredientes, pasos, salsa y tip de una receta, adaptados a tus electrodomésticos. |
| `calcular_lista_de_compras` | Lista y total para recetas escogidas a mano. |
| `buscar_productos` / `ver_producto` | Productos de D1 con precio, fecha y página. |
| `listar_recetas` | El recetario y con qué se puede hacer cada plato. |

También trae el prompt `planear_semana` (aparece como comando en Claude Desktop) y los recursos `menus-d1://recetas` y `menus-d1://catalogo`.

Todas aceptan `tienda="d1"` (por defecto) o `tienda="ara"`.

### Precios de Ara

Ara no publica precios de todo su surtido. El catálogo (`src/menus_d1/data/catalogo_ara.json`) tiene 42 productos:

- **14 con precio leído** en los folletos de aratiendas.com de junio y octubre de 2026 (pueden ser de promoción).
- **4 de un folleto de febrero de 2026**, marcados como aproximados por viejos.
- **24 estimados** con el precio por unidad de un producto equivalente de D1, sobre todo fruver. También van marcados.

Lo aproximado se muestra con ≈ y trae `aproximado: true`. Por eso estos datos **no sirven para decir cuál tienda es más barata**.

### Instalación

Necesitas Python 3.10 o más reciente. Con [uv](https://docs.astral.sh/uv/) no hay que instalar nada más.

**Claude Desktop:** abre *Configuración → Desarrollador → Editar configuración* y agrega:

```json
{
  "mcpServers": {
    "menus-d1": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/isnosai/mcp-menus-d1", "isnos-mcp-menus-d1"]
    }
  }
}
```

Si Claude Desktop no lo arranca (pasa en macOS cuando no encuentra `uvx`), cambia `"uvx"` por la ruta completa que te da `which uvx`, por ejemplo `/Users/tu-usuario/.local/bin/uvx`.

Reinicia Claude Desktop y pregunta: *"Arma el menú de la semana para 2 con $120.000, tengo estufa y freidora de aire"*.

**Claude Code:**

```bash
claude mcp add menus-d1 -- uvx --from git+https://github.com/isnosai/mcp-menus-d1 isnos-mcp-menus-d1
```

**Cursor, VS Code u otros clientes MCP:** usa el mismo comando `uvx` con los mismos argumentos en la configuración de servidores MCP del cliente.

**Sin uv:**

```bash
git clone https://github.com/isnosai/mcp-menus-d1 && cd mcp-menus-d1
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
isnos-mcp-menus-d1   # servidor MCP por stdio
```

**Probarlo en la terminal, sin cliente MCP:**

```bash
uvx --from git+https://github.com/isnosai/mcp-menus-d1 menus-d1-demo \
  --presupuesto 120000 --dias 5 --personas 2 --con estufa "freidora de aire" --tengo sal aceite ajo
```

### Precios en vivo (opcional)

Por defecto el servidor no se conecta a internet: usa la muestra incluida, con la fecha de cada precio. Con `MENUS_D1_EN_VIVO=1` en el entorno aparece la herramienta `actualizar_precios`, que vuelve a leer hasta 5 páginas de producto de d1.com.co por llamada. Lo hace con cuidado: respeta robots.txt, espera 3 segundos entre páginas, guarda en caché 24 horas, no envía datos personales, descarta precios que cambian más del triple y se detiene al primer error en lugar de insistir.

Los términos de uso de la plataforma de D1 dicen que su uso autorizado es hacer pedidos. Por eso este proyecto no comercializa sus precios, lee solo páginas públicas de producto y deja la lectura en vivo apagada. Si D1 pide que no se usen, se quitan.

### Cómo funciona por dentro

1. **Catálogo** (`src/menus_d1/data/catalogo_d1.json`): 49 productos de D1 con presentación, precio, fecha y página. El de Ara (`catalogo_ara.json`) agrega `equivalencias`: qué producto de Ara cubre cada ingrediente del recetario.
2. **Recetario** (`src/menus_d1/data/recetas.json`): ingredientes por persona, cada uno ligado a productos de D1, y variantes por electrodoméstico.
3. **Planeador** (`src/menus_d1/planner.py`):
   - Para cada comida prueba cada receta posible y calcula cuánto sube la compra en paquetes enteros (costo marginal). Lo que ya está en la canasta sale gratis.
   - Suma una penalización por repetir platos, la barre de cero a alta y se queda con el plan más variado que cabe en el presupuesto.
   - Ningún plato sale más de dos o tres veces por semana, salvo que el presupuesto no alcance de otro modo, y entonces lo avisa.
   - Al final reordena los días para separar las repeticiones; eso no cambia el costo.
4. **Dos cifras de costo:** `total_cop` es lo que pagas en caja. `por_plato_cop` prorratea cada paquete por lo que se usa (sin contar la fruta ni la limonada), porque el aceite de 3 litros no se acaba en una semana.

### Contribuir

Se buscan recetas (sobre todo de otras regiones), productos de D1 con precio y fecha, y versiones para otras cadenas. Corre las pruebas con `pip install -e . pytest && pytest`. Si cambias precios, recetas o el planeador, actualiza el ejemplo de la página con `python scripts/ejemplo_web.py`. Cada ingrediente debe apuntar a productos que existan en el catálogo; las pruebas lo verifican. Probado con el SDK oficial de MCP para Python 1.30 y 2.3 (ver `.github/workflows/tests.yml`).

---

## English

**Menús D1** is an open-source [Model Context Protocol](https://modelcontextprotocol.io) server that plans home meals for Colombian households. Give it a budget in Colombian pesos, the number of people and the appliances in the kitchen (stove, oven, air fryer, rice cooker, pressure cooker, microwave, blender, sandwich maker), and it returns:

- a day-by-day menu of Colombian home cooking (38 recipes, each with appliance-specific steps and a cooking tip, 23 with a homemade sauce),
- a shopping list in real D1 package sizes, with the register total and what's left over,
- the cost per plate, soaking reminders, and a WhatsApp-ready text.

The planner picks each meal by its **marginal cost on a basket bought in whole packages**, so ingredients already bought are free for later meals. It sweeps a variety penalty and keeps the most varied plan that fits the budget.

**Install in Claude Desktop** with the JSON config above (`uvx --from git+https://github.com/isnosai/mcp-menus-d1 isnos-mcp-menus-d1`). Python 3.10+. Tested with the official MCP Python SDK 1.30 and 2.3.

**Stores:** every tool takes `tienda="d1"` (default) or `"ara"`. Of the 42 Ara products, 14 prices were read from June and October 2026 flyers; the other 28 are approximate (an old flyer, or estimated from the D1 equivalent) and flagged `aproximado: true`, so do not use them to compare stores.

**D1 data:** a dated sample of 49 products read from public d1.com.co product pages. Prices change by store and week. The optional live refresh (`MENUS_D1_EN_VIVO=1`) reads at most 5 product pages per call, honours robots.txt, waits 3 s between requests, caches for 24 h and stops on the first error.

**Disclaimer:** unofficial and non-commercial, not affiliated with D1 S.A.S. or Ara (Jerónimo Martins Colombia S.A.S.); their names and logos belong to their owners, are used only to identify each store, and are not covered by this project's MIT license. Not nutrition advice. D1's platform terms say its authorized use is placing orders, so this project does not sell its prices, reads only public product pages, and keeps live reading off by default.

Built by [Isnos AI](https://isnosai.com) · MIT License
