# Conversación de ejemplo

Así se ve el MCP dentro de Claude. Las respuestas de Claude son un ejemplo de redacción; **las cifras, los platos y la lista salen de llamar de verdad a las herramientas** con los parámetros que se muestran (catálogo de muestra con precios de nov. y dic. de 2026).

---

**Tú:** Somos dos en la casa, tenemos $120.000 para almuerzo y comida de lunes a viernes. Tenemos estufa y freidora de aire, y ya hay sal, aceite y ajo.

> 🔧 `armar_menu(presupuesto_cop=120000, dias=5, personas=2, electrodomesticos=["estufa", "freidora de aire"], tengo_en_casa=["sal", "aceite", "ajo"])`

**Claude:** Les alcanza. La compra en D1 sale en **$109.630** y les sobran $10.370. Cada plato sale a unos **$2.800** en lo que de verdad se usa; el resto de los paquetes queda en la alacena.

| Día | Almuerzo | Cena |
|---|---|---|
| Lunes | Salchipapa casera | Tortilla de papa con arroz y ensalada |
| Martes | Pasta con atún en salsa de tomate | Sudado de pollo con papa y arroz |
| Miércoles | Lentejas guisadas con arroz | Sopa de verduras con pan y arepa |
| Jueves | Fríjoles con arroz y plátano maduro | Garbanzos guisados con arroz |
| Viernes | Arroz con huevo frito y tajadas | Arroz con atún y verduras |

⏰ El miércoles en la noche remojen los fríjoles y los garbanzos.

🛒 21 productos, entre ellos 1 papa capira de 2,5 kg, 2 arroces Diana de 500 g, 2 atunes en agua, 1 bandeja de muslos de pollo y 10 bananos para la fruta del día. ¿Se la paso lista para WhatsApp?

---

**Tú:** A mi pareja no le gusta el atún.

> 🔧 `armar_menu(..., evitar=["atún"])`

**Claude:** Listo, sin atún. Ahora la compra sale en **$107.340** y les sobran $12.660:

| Día | Almuerzo | Cena |
|---|---|---|
| Lunes | Tortilla de papa con arroz y ensalada | Sopa de verduras con pan y arepa |
| Martes | Sudado de pollo con papa y arroz | Salchipapa casera |
| Miércoles | Milanesa de pollo con puré y ensalada | Muslos de pollo con papas doradas |
| Jueves | Garbanzos guisados con arroz | Lentejas guisadas con arroz |
| Viernes | Arroz con huevo frito y tajadas | Fríjoles con arroz y plátano maduro |

⏰ El miércoles en la noche remojen los garbanzos, y el jueves los fríjoles.

---

**Tú:** ¿Cómo hago el sudado?

> 🔧 `ver_receta(receta_id="sudado-pollo", electrodomesticos=["estufa", "freidora de aire"], personas=2)`

**Claude:** Sudado de pollo para 2, en la estufa, unos 50 minutos.

- 360 g de muslos de pollo, 300 g de papa, 140 g de arroz, 60 g de zanahoria, 80 g de cebolla, 100 g de tomate, ajo, aceite, sal y cilantro.

1. Haz un sofrito de tomate, cebolla y ajo en una olla.
2. Agrega el pollo, la papa en trozos, la zanahoria, sal y un vaso de agua. Tapa a fuego bajo 35 minutos.
3. Cocina el arroz aparte y termina con cilantro.

Si algún día tienen olla a presión, se puede hacer en 35 minutos.

---

*Los precios son una muestra de d1.com.co con fecha y pueden haber cambiado. Proyecto no oficial, sin relación con D1.*
