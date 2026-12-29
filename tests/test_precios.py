"""La base de precios: el historial es válido y los catálogos salen de él."""

import importlib.util
import json
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("precios", RAIZ / "scripts" / "precios.py")
precios = importlib.util.module_from_spec(spec)
spec.loader.exec_module(precios)

D1 = {"x": {"id": "x", "cantidad": 500}, "y": {"id": "y", "cantidad": 1000}}


def visto(fecha, producto, precio, tipo="regular"):
    return {"fecha": fecha, "tienda": "", "producto": producto, "precio_cop": precio, "tipo": tipo, "fuente": "folleto", "ref": ""}


def prod(pid, ref="x", cantidad="500"):
    return {"id": pid, "nombre": pid, "categoria": "despensa", "cantidad": cantidad, "unidad": "g", "ingrediente": pid, "referencia_d1": ref}


def test_historial_valido():
    d1 = {p["id"] for p in json.loads((precios.DATOS / "catalogo_d1.json").read_text("utf-8"))["productos"]}
    ara = {p["id"]: p for p in precios.leer_csv(precios.PRODUCTOS_ARA)}
    assert all(p["referencia_d1"] in d1 for p in ara.values())
    for f in precios.leer_historial():
        date.fromisoformat(f["fecha"])
        assert f["producto"] in (d1 if f["tienda"] == "d1" else ara), f
        assert f["precio_cop"] > 0 and f["tipo"] in precios.TIPOS and f["fuente"] in precios.FUENTES, f


def test_los_catalogos_publicados_salen_del_historial():
    publicado = json.loads((precios.DATOS / "catalogo_ara.json").read_text("utf-8"))
    d1, ara = precios.catalogos(publicado["calculado_el"])
    assert ara == publicado
    assert d1 == json.loads((precios.DATOS / "catalogo_d1.json").read_text("utf-8"))


def test_un_precio_visto_le_gana_al_calculo_y_la_promo_no_cuenta():
    b = precios.Base([visto("2026-12-01", "x", 1000), visto("2026-12-01", "a", 1300), visto("2026-12-05", "a", 700, "promo")], [prod("a")], D1, "2026-12-28")
    p = b.precio_ara(prod("a"))
    assert (p["precio_cop"], p["fuente_precio"], p["aproximado"]) == (1300, "folleto", False)


def test_un_precio_viejo_se_mueve_con_d1():
    h = [visto("2026-01-10", "x", 1000), visto("2026-12-20", "x", 1100), visto("2026-01-15", "a", 2000)]
    p = precios.Base(h, [prod("a")], D1, "2026-12-28").precio_ara(prod("a"))
    assert (p["precio_cop"], p["fuente_precio"], p["aproximado"]) == (2200, "ajustado", True)


def test_el_indice_tiene_tope_y_sin_d1_usa_la_inflacion():
    h = [visto("2026-01-10", "x", 1000), visto("2026-12-20", "x", 3000), visto("2026-12-20", "y", 1000)]
    b = precios.Base(h, [], D1, "2026-12-28")
    assert b.indice("x", "2026-01-15") == 1.25
    assert 1.06 < b.indice("y", "2026-01-01") < 1.07


def test_lo_que_nunca_se_vio_sale_de_d1_por_tamano():
    p = precios.Base([visto("2026-12-20", "x", 1000)], [], D1, "2026-12-28").precio_ara(prod("a", cantidad="1000"))
    assert (p["precio_cop"], p["fuente_precio"], p["margen"]) == (2000, "estimado", 0.25)


def test_agregar_lectura_de_d1_descarta_errores(tmp_path, monkeypatch, capsys):
    pid = next(iter(precios.cargar("2026-12-28")[0].d1))
    antes = precios.cargar("2026-12-28")[0].ultimo(pid)["precio_cop"]
    copia = tmp_path / "h.csv"
    copia.write_text(precios.HISTORIAL.read_text("utf-8"), "utf-8")
    monkeypatch.setattr(precios, "HISTORIAL", copia)
    n = len(precios.leer_historial())
    lectura = tmp_path / "l.json"
    lectura.write_text(json.dumps({pid: antes * 10, "no-existe": 5}), "utf-8")
    precios.main(["agregar-d1", str(lectura)])
    assert len(precios.leer_historial()) == n and "error de lectura" in capsys.readouterr().out
    lectura.write_text(json.dumps({pid: round(antes * 1.5)}), "utf-8")
    precios.main(["agregar-d1", str(lectura)])
    assert len(precios.leer_historial()) == n + 1 and "revisar" in capsys.readouterr().out
