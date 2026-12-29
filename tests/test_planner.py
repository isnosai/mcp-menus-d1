import time

import pytest

from menus_d1.catalog import Catalogo, formatear_cop
from menus_d1.planner import Planeador, cargar_recetas, coincide, como_texto, normalizar_comidas, normalizar_electrodomesticos

CAT = Catalogo.cargar()
PL = Planeador(CAT)


def _ingredientes(menu):
    return {f["ingrediente"] for f in menu["lista_de_compras"]}


# --- datos -----------------------------------------------------------------

def test_recetas_usan_productos_del_catalogo():
    for r in cargar_recetas():
        for ing in r.ingredientes:
            for pid in ing["opciones"]:
                assert pid in CAT.productos, (r.id, ing["ingrediente"], pid)
            assert len({CAT.productos[p].unidad for p in ing["opciones"]}) == 1, (r.id, ing["ingrediente"])
        assert r.variantes and all(v["pasos"] for v in r.variantes)


def test_grupos_de_opciones_iguales_o_disjuntos():
    """Dos ingredientes que comparten un producto deben tener exactamente las mismas opciones,
    para que la lista de compras no dependa del orden de las recetas."""
    grupos = {tuple(sorted(i["opciones"])) for r in cargar_recetas() for i in r.ingredientes}
    for a in grupos:
        for b in grupos:
            assert a == b or not set(a) & set(b), (a, b)


def test_ids_unicos():
    ids = [r.id for r in cargar_recetas()]
    assert len(ids) == len(set(ids))


# --- vocabulario -------------------------------------------------------------

def test_alias_de_electrodomesticos():
    ok, malos = normalizar_electrodomesticos(["Air Fryer", "olla arrocera", "Instant Pot", "tostadora mágica"])
    assert ok == {"freidora_de_aire", "olla_arrocera", "olla_a_presion"}
    assert malos == ["tostadora mágica"]


def test_comidas_sin_duplicados_y_en_ingles():
    assert normalizar_comidas(["cena", "Cena ", "dinner", "breakfast"]) == (["desayuno", "cena"], [])
    assert normalizar_comidas(["merienda"])[1] == ["merienda"]


def test_coincidencia_por_palabras():
    assert coincide("pollo", "pollo (muslos)")
    assert coincide("fríjoles", "fríjol")
    assert not coincide("sal", "salchicha")
    assert not coincide("sal", "salsa de tomate")
    assert not coincide("a", "arroz")


def test_formato_cop():
    assert formatear_cop(150000) == "$150.000"
    assert formatear_cop(999.6) == "$1.000"


# --- planeador ---------------------------------------------------------------

def test_menu_respeta_presupuesto_y_electrodomesticos():
    r = PL.armar_menu(dias=7, personas=2, presupuesto_cop=180000, electrodomesticos=["estufa", "freidora de aire"])
    res = r["resumen"]
    assert res["alcanza"] is True and res["total_cop"] <= 180000
    assert sum(f["subtotal_cop"] for f in r["lista_de_compras"]) == res["total_cop"]
    for receta in r["recetas"].values():
        assert set(receta["con"]) <= {"estufa", "freidora_de_aire"}
    assert len(r["menu"]) == 7 and all(len(d["comidas"]) == 2 for d in r["menu"])


def test_total_incluye_basicos_salvo_que_los_tenga():
    con = PL.armar_menu(dias=5, personas=2, electrodomesticos=["estufa"])
    assert con["resumen"]["basicos_de_despensa_cop"] > 0
    sin = PL.armar_menu(dias=5, personas=2, electrodomesticos=["estufa"], tengo_en_casa=["sal", "aceite", "ajo"])
    assert sin["resumen"]["basicos_de_despensa_cop"] == 0
    assert sin["resumen"]["total_cop"] < con["resumen"]["total_cop"]


def test_tengo_sal_no_quita_salchicha_ni_salsa():
    r = PL.armar_menu(dias=7, personas=2, electrodomesticos=["estufa"], tengo_en_casa=["sal"])
    excluidos = [a for a in r["avisos"] if a.startswith("No incluí")]
    assert excluidos and "salchicha" not in excluidos[0] and "salsa" not in excluidos[0]


def test_evitar_basico_no_borra_todo():
    r = PL.armar_menu(dias=3, personas=2, electrodomesticos=["estufa"], evitar=["sal"])
    assert r["menu"]


def test_mas_presupuesto_da_mas_variedad():
    pobre = PL.armar_menu(dias=7, personas=2, presupuesto_cop=160000, electrodomesticos=["estufa"])
    rico = PL.armar_menu(dias=7, personas=2, presupuesto_cop=250000, electrodomesticos=["estufa"])
    assert rico["resumen"]["platos_distintos"] >= pobre["resumen"]["platos_distintos"]
    assert pobre["resumen"]["total_cop"] <= 160000


def test_presupuesto_imposible_avisa_sin_sugerir_comprar_aparatos():
    r = PL.armar_menu(dias=7, personas=4, presupuesto_cop=20000, electrodomesticos=["estufa"])
    assert r["resumen"]["alcanza"] is False
    aviso = next(a for a in r["avisos"] if "no alcanza" in a)
    assert "electrodom" not in aviso


def test_vegetariano_no_trae_carne():
    r = PL.armar_menu(dias=5, personas=2, dieta=["vegetariano"], electrodomesticos=["estufa", "horno"])
    carnes = ("pollo", "atún", "tilapia", "salchicha", "carne", "milanesa")
    assert not any(c in i.lower() for i in _ingredientes(r) for c in carnes)


def test_vegetariano_sin_lacteos_tiene_desayuno():
    r = PL.armar_menu(dias=3, personas=1, comidas=["desayuno"], dieta=["vegetariano", "sin_lacteos"], electrodomesticos=["estufa"])
    assert r["menu"]


def test_prefiere_el_aparato_elegido():
    r = PL.armar_menu(dias=7, personas=2, presupuesto_cop=300000, electrodomesticos=["estufa", "olla arrocera"])
    if "arroz-con-pollo" in r["recetas"]:
        assert "olla_arrocera" in r["recetas"]["arroz-con-pollo"]["con"]
    assert PL.receta("arroz-con-pollo", ["estufa", "olla arrocera"], 2)["con"] == ["estufa", "olla_arrocera"]


def test_solo_sanduchera_da_desayuno():
    r = PL.armar_menu(dias=2, personas=2, comidas=["desayuno"], electrodomesticos=["sanduchera"])
    assert r["menu"]


def test_solo_microondas_funciona():
    r = PL.armar_menu(dias=7, personas=1, electrodomesticos=["microondas"])
    assert all(rec["con"] == ["microondas"] for rec in r["recetas"].values())


def test_no_repite_plato_el_mismo_dia():
    r = PL.armar_menu(dias=7, personas=2, presupuesto_cop=180000, electrodomesticos=["estufa"])
    for d in r["menu"]:
        ids = [c["receta_id"] for c in d["comidas"]]
        assert len(ids) == len(set(ids)), d


def test_recordatorio_de_remojo():
    r = PL.armar_menu(dias=7, personas=2, presupuesto_cop=250000, electrodomesticos=["estufa", "olla a presión"])
    usa_granos = any(c["receta_id"] in ("frijoles-arroz-platano", "garbanzos-guisados") for d in r["menu"] for c in d["comidas"])
    if usa_granos:
        assert any("Remoja" in a for d in r["menu"] for a in d.get("antes", []))


def test_fruta_y_limonada():
    r = PL.armar_menu(dias=3, personas=2, electrodomesticos=["estufa", "licuadora"], comidas=["almuerzo"])
    assert "fruta (banano)" in _ingredientes(r) and "limón" in _ingredientes(r)
    sin = PL.armar_menu(dias=3, personas=2, electrodomesticos=["estufa"], comidas=["almuerzo"], incluir_fruta=False)
    assert "fruta (banano)" not in _ingredientes(sin)


def test_avisa_cuando_ajusta_limites():
    r = PL.armar_menu(dias=0, personas=0)
    assert any("Ajusté" in a for a in r["avisos"])


def test_sin_recetas_lanza_error():
    with pytest.raises(ValueError):
        PL.armar_menu(dias=2, comidas=["almuerzo", "cena"], dieta=["vegetariano"], evitar=["arroz", "papa", "huevo", "pasta", "spaghetti"], electrodomesticos=["microondas"])


def test_rendimiento_caso_grande():
    t = time.time()
    PL.armar_menu(dias=14, personas=12, comidas=["desayuno", "almuerzo", "cena"], electrodomesticos=list("x") + ["estufa", "horno", "freidora de aire"])
    assert time.time() - t < 10


def test_lista_de_compras_manual_y_limites():
    r = PL.lista_para([{"receta_id": "lentejas-arroz", "veces": 2}, {"receta_id": "no-existe"}], personas=3)
    assert r["total_cop"] > 0 and r["recetas_no_encontradas"] == ["no-existe"]
    t = time.time()
    PL.lista_para([{"receta_id": "arroz-atun", "veces": 10000}], personas=12)
    assert time.time() - t < 2
    with pytest.raises(ValueError):
        PL.lista_para([{"receta_id": "nada"}], personas=2)


def test_texto_para_whatsapp():
    texto = como_texto(PL.armar_menu(dias=3, personas=2, presupuesto_cop=100000, electrodomesticos=["estufa"]))
    assert "☐" in texto and "Día 1" in texto and "no oficial de D1" in texto


def test_tengo_pollo_no_llena_el_menu_de_pollo_ni_quita_milanesa():
    con = PL.armar_menu(dias=7, personas=2, presupuesto_cop=250000, electrodomesticos=["estufa", "freidora de aire"])
    sin = PL.armar_menu(dias=7, personas=2, presupuesto_cop=250000, electrodomesticos=["estufa", "freidora de aire"], tengo_en_casa=["pollo"])
    platos = lambda m: [c["receta_id"] for d in m["menu"] for c in d["comidas"]]
    assert platos(con) == platos(sin)
    assert "pollo" not in _ingredientes(sin)
    if "milanesa-pure" in platos(sin):
        assert "milanesa de pollo" in _ingredientes(sin)


def test_tengo_queso_cubre_queso_campesino():
    r = PL.armar_menu(dias=3, personas=2, comidas=["desayuno"], electrodomesticos=["estufa"], tengo_en_casa=["queso"])
    assert "queso campesino" not in _ingredientes(r)


def test_sin_plata_devuelve_el_mas_barato():
    r = PL.armar_menu(dias=7, personas=3, presupuesto_cop=150000, comidas=["desayuno", "almuerzo", "cena"], electrodomesticos=["estufa", "olla arrocera"])
    assert r["resumen"]["alcanza"] is False
    aviso = next(a for a in r["avisos"] if "no alcanza" in a)
    assert str(r["resumen"]["total_cop"])[:3] in aviso.replace(".", "") or "más barato" in aviso


def test_granos_en_remojo_no_van_el_dia_1():
    for presupuesto, comidas in [(150000, ["almuerzo", "cena"]), (260000, ["desayuno", "almuerzo", "cena"])]:
        r = PL.armar_menu(dias=7, personas=3, presupuesto_cop=presupuesto, comidas=comidas, electrodomesticos=["estufa", "olla arrocera"])
        dia1 = [c["receta_id"] for c in r["menu"][0]["comidas"]]
        assert not set(dia1) & {"frijoles-arroz-platano", "garbanzos-guisados"}, dia1


def test_por_plato_no_incluye_fruta():
    con = PL.armar_menu(dias=5, personas=2, electrodomesticos=["estufa"])
    sin = PL.armar_menu(dias=5, personas=2, electrodomesticos=["estufa"], incluir_fruta=False)
    assert abs(con["resumen"]["por_plato_cop"] - sin["resumen"]["por_plato_cop"]) < 600


def test_recetas_traen_tip_y_salsa_completa():
    recetas = cargar_recetas()
    assert all(r.tip for r in recetas)
    assert all(r.salsa["nombre"] and r.salsa["pasos"] for r in recetas if r.salsa)
    r = PL.receta("muslos-bbq-panela-cafe", ["estufa"], 2)
    assert "BBQ" in r["salsa"]["nombre"] and r["tip"]


def test_menu_incluye_platos_con_salsa_si_hay_presupuesto():
    m = PL.armar_menu(dias=7, personas=2, presupuesto_cop=180000, electrodomesticos=["estufa"])
    assert m["resumen"]["alcanza"]
    assert sum("salsa" in c for d in m["menu"] for c in d["comidas"]) >= 5


# --- Ara -----------------------------------------------------------------------

ARA = Catalogo.cargar(tienda="ara")
PL_ARA = Planeador(ARA)


def test_ara_cubre_el_recetario_con_las_mismas_unidades():
    assert {r.id for r in PL_ARA.recetas} == {r.id for r in PL.recetas}
    for r in cargar_recetas():
        for ing in r.ingredientes:
            ids = ARA.equivalencias[ing["ingrediente"]]
            assert {ARA.productos[i].unidad for i in ids} == {CAT.productos[ing["opciones"][0]].unidad}, ing["ingrediente"]
    assert ARA.equivalencias["fruta (banano)"]
    grupos = [set(g) for g in ARA.equivalencias.values()]
    assert sum(map(len, grupos)) == len(set().union(*grupos)) == len(ARA.productos)


def test_ara_marca_los_precios_que_no_vio_hace_poco():
    for p in ARA.productos.values():
        assert p.aproximado == (p.fuente_precio in {"ajustado", "estimado"}) == (p.margen > 0), p.id
    assert not any(p.aproximado or p.margen for p in CAT.productos.values())


def test_menu_de_ara_usa_solo_productos_de_ara_y_avisa():
    m = PL_ARA.armar_menu(dias=7, personas=2, presupuesto_cop=180000, electrodomesticos=["estufa", "licuadora"])
    compra = [c for f in m["lista_de_compras"] for c in f["compra"]]
    assert compra and all(c["id"].startswith("ara-") for c in compra)
    assert m["resumen"]["tienda"] == "Ara" and m["resumen"]["alcanza"]
    assert m["resumen"]["productos_con_precio_aproximado"] == sum(c["aproximado"] for c in compra) > 0
    r = m["resumen"]
    assert r["total_minimo_cop"] < r["total_cop"] < r["total_maximo_cop"]
    assert r["alcanza_seguro"] == (r["total_maximo_cop"] <= 180000)
    texto = como_texto(m)
    assert "Lleva entre" in texto
    assert "Compra en Ara: ≈" in texto and "no oficial de Ara" in texto and "D1" not in texto
    assert not any("D1" in a for a in m["avisos"])


def test_tienda_desconocida():
    with pytest.raises(ValueError):
        Catalogo.cargar(tienda="otra")
