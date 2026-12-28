from menus_d1 import d1_live
from menus_d1.catalog import Catalogo

HTML = '<html><head><meta property="product:price:amount" content="7490"><meta property="product:availability" content="instock"></head></html>'
ROBOTS = "User-agent: *\nDisallow: /checkout\nDisallow: /*?map=\n"


def test_extraer_precio():
    assert d1_live.extraer_precio(HTML) == (7490, "instock")
    assert d1_live.extraer_precio('<meta content="7.490" property="product:price:amount">')[0] == 7490
    assert d1_live.extraer_precio('<meta property="product:price:amount" content="7490.00">')[0] == 7490
    assert d1_live.extraer_precio("<html></html>") == (None, None)


def test_lector_respeta_ritmo_y_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("MENUS_D1_CACHE", str(tmp_path))
    pedidas, esperas = [], []
    reloj = [0.0]

    def abrir(url):
        pedidas.append(url)
        return ROBOTS if url.endswith("robots.txt") else HTML

    def dormir(s):
        esperas.append(s)
        reloj[0] += s

    cat = Catalogo.cargar()
    prods = list(cat.productos.values())[:3]
    res = d1_live.LectorD1(abrir=abrir, dormir=dormir, reloj=lambda: reloj[0]).actualizar(prods)
    assert len(res["leidos"]) == 3
    assert pedidas[0].endswith("/robots.txt") and all(u.endswith("/p") for u in pedidas[1:])
    assert all(e >= 0 for e in esperas) and len(esperas) >= 3
    # Segunda llamada: todo en caché, no pide nada.
    pedidas.clear()
    res2 = d1_live.LectorD1(abrir=abrir, dormir=dormir, reloj=lambda: reloj[0]).actualizar(prods)
    assert pedidas == [] and not res2["leidos"]


def test_lector_se_detiene_si_robots_lo_prohibe(tmp_path, monkeypatch):
    monkeypatch.setenv("MENUS_D1_CACHE", str(tmp_path))

    def abrir(url):
        return "User-agent: *\nDisallow: /\n" if url.endswith("robots.txt") else HTML

    cat = Catalogo.cargar()
    res = d1_live.LectorD1(abrir=abrir, dormir=lambda s: None).actualizar(list(cat.productos.values())[:2])
    assert not res["leidos"] and res["errores"]
