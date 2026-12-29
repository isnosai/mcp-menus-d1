"""Planeador de menús: recetas filtradas por electrodomésticos y armadas dentro de un presupuesto.

La idea central: el costo real de una receta depende de lo que ya compraste. Si el lunes
compras una bolsa de 2,5 kg de papa, la tortilla del miércoles casi no cuesta papa. Por eso
el planeador elige cada comida por su costo marginal sobre la lista de compras (en paquetes
enteros de la tienda) y usa el presupuesto para decidir cuánta variedad cabe.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from importlib import resources
from itertools import product as cartesian
from typing import Any, Iterable

from .catalog import Catalogo, formatear_cop, normalizar

# ---------------------------------------------------------------------------
# Vocabulario

ELECTRODOMESTICOS = {
    "estufa": ["estufa", "stove", "fogon", "cocina", "hornilla", "hot plate", "parrilla electrica", "cooktop"],
    "horno": ["horno", "oven", "horno electrico", "horno a gas", "horno tostador", "toaster oven"],
    "freidora_de_aire": ["freidora de aire", "air fryer", "airfryer", "freidora"],
    "olla_arrocera": ["olla arrocera", "arrocera", "rice cooker"],
    "olla_a_presion": ["olla a presion", "olla express", "pressure cooker", "instant pot", "olla pitadora"],
    "microondas": ["microondas", "microwave", "micro"],
    "licuadora": ["licuadora", "blender"],
    "sanduchera": ["sanduchera", "sandwichera", "sandwich maker", "sanduchero", "waflera"],
}
COMIDAS = {
    "desayuno": ["desayuno", "breakfast", "desayunos"],
    "almuerzo": ["almuerzo", "lunch", "almuerzos", "comida del mediodia"],
    "cena": ["cena", "dinner", "comida", "cenas", "supper"],
}
DIETAS = {
    "vegetariano": ["vegetariano", "vegetariana", "vegetarian", "veggie", "sin carne"],
    "pescetariano": ["pescetariano", "pescetariana", "pescatarian", "pescetarian"],
    "sin_cerdo": ["sin cerdo", "no pork", "pork free"],
    "sin_lacteos": ["sin lacteos", "dairy free", "no dairy", "sin lactosa", "lactose free"],
}
SECCIONES = {
    "frutas-y-verduras": "Fruver",
    "pollo-carne-y-pescado": "Carnes y pescado",
    "carnes-frias": "Carnes frías",
    "lacteos-y-huevos": "Lácteos y huevos",
    "congelados": "Congelados",
    "panaderia": "Panadería",
    "despensa": "Despensa",
}


def _mapa(vocab: dict[str, list[str]]) -> dict[str, str]:
    m = {}
    for clave, alias in vocab.items():
        for a in alias + [clave]:
            m[normalizar(a).replace("_", " ").strip()] = clave
    return m


_ALIAS_APARATO, _ALIAS_COMIDA, _ALIAS_DIETA = _mapa(ELECTRODOMESTICOS), _mapa(COMIDAS), _mapa(DIETAS)


def _normalizar_lista(nombres: Iterable[str], mapa: dict[str, str]) -> tuple[list[str], list[str]]:
    ok, malos = [], []
    for n in nombres or []:
        clave = mapa.get(normalizar(str(n)).replace("_", " ").strip())
        if clave and clave not in ok:
            ok.append(clave)
        elif not clave and str(n).strip():
            malos.append(str(n))
    return ok, malos


def normalizar_electrodomesticos(nombres: Iterable[str]) -> tuple[set[str], list[str]]:
    ok, malos = _normalizar_lista(nombres, _ALIAS_APARATO)
    return set(ok), malos


def normalizar_dietas(nombres: Iterable[str]) -> tuple[set[str], list[str]]:
    ok, malos = _normalizar_lista(nombres, _ALIAS_DIETA)
    return set(ok), malos


def normalizar_comidas(nombres: Iterable[str]) -> tuple[list[str], list[str]]:
    ok, malos = _normalizar_lista(nombres, _ALIAS_COMIDA)
    return [c for c in COMIDAS if c in ok], malos


def _singular(w: str) -> str:
    if len(w) > 4 and w.endswith("es") and w[-3] in "lrndzj":
        return w[:-2]  # fríjoles -> fríjol, limones -> limón
    if len(w) > 3 and w.endswith("s"):
        return w[:-1]  # papas -> papa, huevos -> huevo
    return w


def _palabras(texto: str) -> list[str]:
    return [_singular(w) for w in re.findall(r"[a-z0-9ñ]+", normalizar(texto))]


def _sin_parentesis(texto: str) -> str:
    return re.sub(r"\(.*?\)", " ", texto)


def ya_lo_tiene(termino: str, ingrediente: str) -> bool:
    """'queso' cubre 'queso campesino' y 'pollo' cubre 'pollo (muslos)', pero 'pollo' no cubre
    'milanesa de pollo' ni 'sal' cubre 'salsa de tomate': el ingrediente debe empezar por el término."""
    t, i = _palabras(termino), _palabras(_sin_parentesis(ingrediente))
    return bool(t) and i[: len(t)] == t


def coincide(termino: str, ingrediente: str) -> bool:
    """'pollo' coincide con 'pollo (muslos)'; 'sal' no coincide con 'salchicha' ni 'salsa de tomate'."""
    t, i = _palabras(termino), _palabras(ingrediente)
    return bool(t) and all(w in i for w in t)


# ---------------------------------------------------------------------------
# Recetas


@dataclass
class Receta:
    id: str
    nombre: str
    comidas: list[str]
    dieta: set[str]
    ingredientes: list[dict[str, Any]]
    variantes: list[dict[str, Any]]
    remojo: str | None = None
    salsa: dict[str, Any] | None = None  # {"nombre", "pasos"}
    tip: str | None = None

    def variante_para(self, disponibles: set[str]) -> dict[str, Any] | None:
        """Entre las variantes posibles, la que más aprovecha los aparatos elegidos; luego la más rápida."""
        posibles = [v for v in self.variantes if set(v["electrodomesticos"]) <= disponibles]
        return min(posibles, key=lambda v: (-len(v["electrodomesticos"]), v["tiempo_min"])) if posibles else None

    def cumple(self, dietas: set[str]) -> bool:
        tags = set(self.dieta)
        if "vegetariano" in tags:
            tags.add("pescetariano")
        return dietas <= tags

    def ingredientes_evitados(self, evitar: list[str]) -> list[str]:
        return [i["ingrediente"] for i in self.ingredientes if not i.get("basico") and any(coincide(e, i["ingrediente"]) for e in evitar)]


def cargar_recetas() -> list[Receta]:
    texto = resources.files("menus_d1.data").joinpath("recetas.json").read_text("utf-8")
    return [
        Receta(r["id"], r["nombre"], r["comidas"], set(r["dieta"]), r["ingredientes"], r["variantes"], r.get("remojo"), r.get("salsa"), r.get("tip"))
        for r in json.loads(texto)["recetas"]
    ]


def adaptar_ingrediente(ing: dict[str, Any], cat: Catalogo) -> dict[str, Any] | None:
    """El mismo ingrediente con los productos de la tienda, o None si allí no se consigue."""
    if not cat.equivalencias:
        return ing
    opciones = cat.equivalencias.get(ing["ingrediente"])
    return {**ing, "opciones": opciones} if opciones else None


def recetas_para(cat: Catalogo, recetas: list[Receta]) -> list[Receta]:
    """Las recetas que se pueden comprar completas en la tienda del catálogo."""
    salida = []
    for r in recetas:
        ings = [adaptar_ingrediente(i, cat) for i in r.ingredientes]
        if all(ings):
            salida.append(replace(r, ingredientes=ings))
    return salida


# Extras que acompañan el menú (no son recetas para elegir).
FRUTA = {"ingrediente": "fruta (banano)", "por_persona": 1, "opciones": ["12005468"], "basico": False}
LIMONADA = [
    {"ingrediente": "limón", "por_persona": 30, "opciones": ["12005541"], "basico": False},
    {"ingrediente": "panela", "por_persona": 20, "opciones": ["12002415"], "basico": False},
]


# ---------------------------------------------------------------------------
# Lista de compras en paquetes enteros


@lru_cache(maxsize=4096)
def _cubrir_cache(necesidad: int, paquetes: tuple[tuple[str, float, int], ...]) -> tuple[int, tuple[tuple[str, int], ...]]:
    """Combinación más barata de paquetes (id, tamaño, precio) que cubre la necesidad."""
    if necesidad <= 0 or not paquetes:
        return 0, ()
    base: dict[str, int] = {}
    restante = necesidad
    rangos = [range(0, math.ceil(restante / t) + 1) for _, t, _ in paquetes]
    if math.prod(len(r) for r in rangos) > 4000:
        # Necesidades grandes: llenar con el paquete más barato por unidad y buscar solo el resto.
        pid, tam, _ = min(paquetes, key=lambda p: p[2] / p[1])
        n = max(0, math.floor(restante / tam) - 3)
        base[pid] = n
        restante -= n * tam
        rangos = [range(0, math.ceil(restante / t) + 1) for _, t, _ in paquetes]
    mejor: tuple[int, dict[str, int]] | None = None
    for combo in cartesian(*rangos):
        if sum(n * t for n, (_, t, _) in zip(combo, paquetes)) + 1e-9 < restante:
            continue
        costo = sum(n * p for n, (_, _, p) in zip(combo, paquetes))
        if mejor is None or costo < mejor[0]:
            mejor = (costo, {pid: n for n, (pid, _, _) in zip(combo, paquetes) if n})
    assert mejor is not None
    total = dict(base)
    for pid, n in mejor[1].items():
        total[pid] = total.get(pid, 0) + n
    precio = {pid: p for pid, _, p in paquetes}
    return sum(precio[k] * n for k, n in total.items()), tuple(sorted((k, n) for k, n in total.items() if n))


def _cubrir(necesidad: float, opciones: tuple[str, ...], cat: Catalogo) -> tuple[int, dict[str, int]]:
    paquetes = tuple((p.id, p.cantidad, p.precio_cop) for p in (cat.productos[o] for o in opciones if o in cat.productos))
    costo, combo = _cubrir_cache(math.ceil(necesidad - 1e-9), paquetes)
    return costo, dict(combo)


@dataclass
class Canasta:
    """Necesidades por grupo de producto (las opciones de un ingrediente) y su costo en paquetes."""

    cat: Catalogo
    excluir: list[str] = field(default_factory=list)
    necesidades: dict[tuple[str, ...], float] = field(default_factory=dict)
    nombres: dict[tuple[str, ...], str] = field(default_factory=dict)
    no_basicos: set[tuple[str, ...]] = field(default_factory=set)
    excluidos: set[str] = field(default_factory=set)

    def _excluido(self, ingrediente: str) -> bool:
        if any(ya_lo_tiene(e, ingrediente) for e in self.excluir):
            self.excluidos.add(ingrediente)
            return True
        return False

    def agregar_ingrediente(self, ing: dict[str, Any], cantidad: float) -> None:
        if self._excluido(ing["ingrediente"]):
            return
        g = tuple(sorted(ing["opciones"]))
        self.necesidades[g] = self.necesidades.get(g, 0) + cantidad
        self.nombres.setdefault(g, ing["ingrediente"])
        if not ing.get("basico"):
            self.no_basicos.add(g)

    def agregar(self, receta: Receta, personas: int, veces: int = 1) -> None:
        for ing in receta.ingredientes:
            self.agregar_ingrediente(ing, ing["por_persona"] * personas * veces)

    def copia(self) -> "Canasta":
        return Canasta(self.cat, list(self.excluir), dict(self.necesidades), dict(self.nombres), set(self.no_basicos), set(self.excluidos))

    def es_basico(self, g: tuple[str, ...]) -> bool:
        return g not in self.no_basicos

    def costo(self, solo_basicos: bool | None = None) -> int:
        return sum(
            _cubrir(n, g, self.cat)[0]
            for g, n in self.necesidades.items()
            if solo_basicos is None or self.es_basico(g) == solo_basicos
        )

    def consumido(self) -> int:
        """Lo que vale lo que de verdad se come: cada paquete prorrateado por lo que se usa."""
        total = 0.0
        for g, n in self.necesidades.items():
            costo, paquetes = _cubrir(n, g, self.cat)
            comprado = sum(self.cat.productos[pid].cantidad * k for pid, k in paquetes.items())
            if comprado:
                total += costo * min(1.0, n / comprado)
        return round(total)

    def lista(self) -> list[dict]:
        filas = []
        for g, necesidad in self.necesidades.items():
            costo, paquetes = _cubrir(necesidad, g, self.cat)
            p0 = self.cat.productos[g[0]]
            comprado = sum(self.cat.productos[pid].cantidad * n for pid, n in paquetes.items())
            filas.append({
                "ingrediente": self.nombres[g],
                "seccion": SECCIONES.get(p0.categoria, "Otros"),
                "basico_de_despensa": self.es_basico(g),
                "necesitas": _cantidad(necesidad, p0.unidad),
                "compra": [
                    {"id": pid, "producto": self.cat.productos[pid].nombre, "paquetes": n, "precio_cop": self.cat.productos[pid].precio_cop,
                     "aproximado": self.cat.productos[pid].aproximado}
                    for pid, n in sorted(paquetes.items())
                ],
                "subtotal_cop": costo,
                "sobra": _cantidad(comprado - necesidad, p0.unidad),
            })
        orden = list(SECCIONES.values())
        filas.sort(key=lambda f: (f["basico_de_despensa"], orden.index(f["seccion"]) if f["seccion"] in orden else 99, f["ingrediente"]))
        return filas


# ---------------------------------------------------------------------------
# Planeador

LAMBDAS = (0, 250, 500, 1000, 1500, 2000, 3000, 4000, 6000, 8000, 12000, 16000, 24000, 32000, 48000)
GUSTOS = (0, 4000)  # con 0 siempre queda el plan más barato entre las opciones


class Planeador:
    def __init__(self, cat: Catalogo, recetas: list[Receta] | None = None):
        self.cat = cat
        self.recetas = recetas_para(cat, recetas if recetas is not None else cargar_recetas())
        self.fruta = adaptar_ingrediente(FRUTA, cat)
        self.limonada = [i for i in (adaptar_ingrediente(x, cat) for x in LIMONADA) if i]
        self.por_id = {r.id: r for r in self.recetas}

    # -- selección ---------------------------------------------------------

    def candidatas(self, comida, aparatos, dietas, evitar):
        salida = []
        for r in self.recetas:
            if comida not in r.comidas or not r.cumple(dietas) or r.ingredientes_evitados(evitar):
                continue
            v = r.variante_para(aparatos)
            if v:
                salida.append((r, v))
        return salida

    def _canasta_base(self, dias, personas, comidas, extras, excluir) -> Canasta:
        c = Canasta(self.cat, list(excluir))
        if extras["fruta"]:
            c.agregar_ingrediente(self.fruta, self.fruta["por_persona"] * personas * dias)
        if extras["limonada"] and "almuerzo" in comidas:
            for ing in self.limonada:
                c.agregar_ingrediente(ing, ing["por_persona"] * personas * dias)
        return c

    def _greedy(self, slots, candidatas, personas, lam, base: Canasta, tope, gusto=0):
        """Cada comida por costo marginal + lam por cada vez que el plato ya salió.

        lam alto = más variedad (y más gasto); lam = 0 = lo más barato.
        gusto = cuántos pesos más se aceptan por un plato con salsa.
        """
        canasta = base.copia()
        usos: Counter = Counter()
        plan = []
        anterior = None
        for dia, comida in slots:
            ya_hoy = {r.id for d, _, r, _ in plan if d == dia}
            opciones = [(r, v) for r, v in candidatas[comida] if usos[r.id] < tope] or candidatas[comida]
            opciones = [(r, v) for r, v in opciones if r.id not in ya_hoy] or opciones
            costo_base = canasta.costo()
            mejor = None
            for r, v in opciones:
                prueba = canasta.copia()
                prueba.agregar(r, personas)
                marginal = prueba.costo() - costo_base
                penal = lam * usos[r.id] + (lam * 0.5 + 300 if r.id == anterior else 0) - (gusto if r.salsa else 0)
                clave = (marginal + penal, r.id)
                if mejor is None or clave < mejor[0]:
                    mejor = (clave, r, v)
            _, r, v = mejor
            canasta.agregar(r, personas)
            usos[r.id] += 1
            anterior = r.id
            plan.append((dia, comida, r, v))
        return plan, canasta

    def armar_menu(
        self,
        dias: int = 7,
        personas: int = 2,
        presupuesto_cop: int | None = None,
        electrodomesticos: list[str] | None = None,
        comidas: list[str] | None = None,
        dieta: list[str] | None = None,
        evitar: list[str] | None = None,
        tengo_en_casa: list[str] | None = None,
        incluir_fruta: bool = True,
        incluir_pasos: bool = False,
    ) -> dict[str, Any]:
        avisos: list[str] = []
        d0, p0 = dias, personas
        dias, personas = max(1, min(int(dias), 14)), max(1, min(int(personas), 12))
        if (d0, p0) != (dias, personas):
            avisos.append(f"Ajusté a {dias} días y {personas} personas (límites: 1 a 14 días, 1 a 12 personas).")
        aparatos, desconocidos = normalizar_electrodomesticos(electrodomesticos or ["estufa"])
        if not electrodomesticos:
            avisos.append("No me dijiste electrodomésticos, así que supuse solo estufa.")
        if desconocidos:
            avisos.append("No reconocí estos electrodomésticos y los ignoré: " + ", ".join(desconocidos) + ". Reconozco: " + ", ".join(ELECTRODOMESTICOS) + ".")
        if not aparatos:
            aparatos = {"estufa"}
            avisos.append("Como no reconocí ninguno, supuse estufa.")
        dietas, dietas_desc = normalizar_dietas(dieta or [])
        if dietas_desc:
            avisos.append("No reconocí estas dietas: " + ", ".join(dietas_desc) + ". Reconozco: " + ", ".join(DIETAS) + ".")
        comidas_ok, comidas_desc = normalizar_comidas(comidas or ["almuerzo", "cena"])
        if comidas_desc:
            avisos.append("No reconocí estas comidas: " + ", ".join(comidas_desc) + ". Uso desayuno, almuerzo y cena.")
        comidas_ok = comidas_ok or ["almuerzo", "cena"]
        evitar = [e for e in (evitar or []) if str(e).strip()]
        excluir = [e for e in (tengo_en_casa or []) if str(e).strip()]
        extras = {"fruta": incluir_fruta and self.fruta is not None, "limonada": "licuadora" in aparatos and len(self.limonada) == len(LIMONADA)}

        candidatas = {}
        for c in comidas_ok:
            lista = self.candidatas(c, aparatos, dietas, evitar)
            if lista:
                candidatas[c] = lista
            else:
                motivo = []
                if evitar:
                    motivo.append("lo que pediste evitar (" + ", ".join(evitar) + ")")
                if dietas:
                    motivo.append("la dieta " + ", ".join(sorted(dietas)))
                faltan = sorted({a for r in self.recetas if c in r.comidas for v in r.variantes for a in v["electrodomesticos"]} - aparatos)
                texto = " y ".join(motivo) if motivo else "esos electrodomésticos"
                sugerencia = f" Con {faltan[0].replace('_', ' ')} sí habría opciones." if not motivo and faltan else ""
                avisos.append(f"No encontré recetas de {c} con {texto}; quité esa comida del menú.{sugerencia}")
        if not candidatas:
            raise ValueError("No hay recetas posibles con esos electrodomésticos y restricciones. " + " ".join(avisos))

        slots = [(d, c) for d in range(1, dias + 1) for c in comidas_ok if c in candidatas]
        base = self._canasta_base(dias, personas, list(candidatas), extras, excluir)
        base_elegir = self._canasta_base(dias, personas, list(candidatas), extras, [])
        tope = max(2, math.ceil(2 * dias / 7))
        n_distintas = {c: len(l) for c, l in candidatas.items()}
        pocas = [c for c, n in n_distintas.items() if n * tope < dias]
        if pocas:
            avisos.append(
                "Con lo que tienes hay pocas recetas de " + " y ".join(pocas) + ", así que algunos platos se repiten más."
            )

        def explorar(tope_):
            # Se eligen los platos como si hubiera que comprarlo todo (lo que ya tienes no es
            # ilimitado ni gratis para siempre) y al final se descuenta lo que ya hay en casa.
            salida = []
            for lam, gusto in cartesian(LAMBDAS, GUSTOS):
                plan, _ = self._greedy(slots, candidatas, personas, lam * personas / 2, base_elegir, tope_, gusto * personas / 2)
                canasta = base.copia()
                for _, _, r, _ in plan:
                    canasta.agregar(r, personas)
                usos = Counter(r.id for _, _, r, _ in plan)
                salida.append(((plan, canasta), canasta.costo(), len(usos), max(usos.values())))
            return salida

        planes = explorar(tope)
        barato = min(planes, key=lambda t: t[1])
        piso = barato[1]
        if presupuesto_cop is None:
            caben = [p for p in planes if p[1] <= barato[1] * 1.25]
        else:
            caben = [p for p in planes if p[1] <= presupuesto_cop]
            if not caben:
                repetidos = explorar(len(slots))
                piso_plan = min(repetidos, key=lambda t: t[1])
                piso = piso_plan[1]
                caben = [p for p in repetidos if p[1] <= presupuesto_cop]
                if caben:
                    avisos.append("Para que alcanzara el presupuesto, repetí más de lo normal los platos más baratos.")
        if caben:
            # Variedad más platos con salsa; a igualdad, menos repetición y menor costo.
            elegido = max(caben, key=lambda t: (t[2] + len({r.id for _, _, r, _ in t[0][0] if r.salsa}), t[2], -t[3], -t[1]))
        else:
            # Ninguno cabe: devolver el más barato que exista, aunque repita más.
            elegido = piso_plan if piso < barato[1] else barato
            extra = (
                f" Este es el más barato que encontré, {formatear_cop(piso)}, y repite más los platos económicos."
                if piso < barato[1] else ""
            )
            ideas = ["planear menos días o comidas", "marcar en tengo_en_casa lo que ya tienes (sal, aceite, arroz...)"]
            if extras["fruta"]:
                ideas.insert(0, "quitar la fruta diaria")
            avisos.append(
                f"Con {formatear_cop(presupuesto_cop)} no alcanza: un menú con algo de variedad cuesta "
                f"{formatear_cop(barato[1])}.{extra} Para bajar el costo se puede " + ", ".join(ideas) + "."
            )
        (plan, canasta), total = elegido[0], elegido[1]
        plan = _espaciar(plan)
        if dias > 7:
            avisos.append("Para más de 7 días conviene comprar lo fresco (fruver, pollo, pescado) por semanas.")
        if canasta.excluidos:
            avisos.append("No incluí en la compra porque ya lo tienes: " + ", ".join(sorted(canasta.excluidos)) + ".")
        return self._respuesta(plan, canasta, total, dias, personas, presupuesto_cop, aparatos, list(candidatas), extras, incluir_pasos, avisos)

    # -- otras consultas ------------------------------------------------------

    def receta(self, receta_id: str, electrodomesticos: list[str] | None, personas: int) -> dict[str, Any]:
        r = self.por_id.get(str(receta_id).strip())
        if not r:
            raise ValueError(f"No existe la receta '{receta_id}'. Usa listar_recetas para ver los IDs.")
        aparatos, _ = normalizar_electrodomesticos(electrodomesticos or [])
        v = r.variante_para(aparatos) if aparatos else min(r.variantes, key=lambda x: x["tiempo_min"])
        if v is None:
            formas = " o ".join("+".join(x["electrodomesticos"]) for x in r.variantes)
            raise ValueError(f"'{r.nombre}' no se puede hacer con esos electrodomésticos. Se puede con: {formas}.")
        return {
            "id": r.id,
            "nombre": r.nombre,
            "para_personas": personas,
            "con": v["electrodomesticos"],
            "tiempo_min": v["tiempo_min"],
            "ingredientes": self._ingredientes(r, personas),
            "pasos": ([f"La noche anterior, remoja {r.remojo} en agua."] if r.remojo else []) + v["pasos"],
            "salsa": r.salsa,
            "tip": r.tip,
            "otras_formas": [x["electrodomesticos"] for x in r.variantes if x is not v],
        }

    def lista_para(self, recetas: list[dict[str, Any]], personas: int, tengo_en_casa: list[str] | None = None) -> dict[str, Any]:
        canasta = Canasta(self.cat, [e for e in (tengo_en_casa or []) if str(e).strip()])
        desconocidas = []
        for item in recetas:
            r = self.por_id.get(str(item.get("receta_id", "")).strip())
            if not r:
                desconocidas.append(str(item.get("receta_id")))
                continue
            canasta.agregar(r, personas, max(1, min(int(item.get("veces", 1)), 21)))
        if desconocidas and len(desconocidas) == len(recetas):
            raise ValueError("Ninguna de esas recetas existe: " + ", ".join(desconocidas) + ". Usa listar_recetas.")
        filas = canasta.lista()
        salida = {
            "total_cop": canasta.costo(),
            "basicos_cop": canasta.costo(solo_basicos=True),
            "lista_de_compras": filas,
            "precios_desde": self.cat.fecha_mas_antigua([c["id"] for f in filas for c in f["compra"]]),
        }
        if desconocidas:
            salida["recetas_no_encontradas"] = desconocidas
        return salida

    # -- salida -------------------------------------------------------------

    def _ingredientes(self, r: Receta, personas: int) -> list[str]:
        return [
            f"{_cantidad(i['por_persona'] * personas, self.cat.productos[i['opciones'][0]].unidad)} de {i['ingrediente']}"
            for i in r.ingredientes
        ]

    def _respuesta(self, plan, canasta, total, dias, personas, presupuesto, aparatos, comidas, extras, incluir_pasos, avisos):
        menu: dict[int, dict] = {}
        recetas: dict[str, dict] = {}
        for dia, comida, r, v in plan:
            menu.setdefault(dia, {"dia": dia, "comidas": []})["comidas"].append(
                {"comida": comida, "receta_id": r.id, "plato": r.nombre, **({"salsa": r.salsa["nombre"]} if r.salsa else {})}
            )
            if r.id not in recetas:
                info = {"nombre": r.nombre, "con": v["electrodomesticos"], "tiempo_min": v["tiempo_min"]}
                if incluir_pasos:
                    info["ingredientes"] = self._ingredientes(r, personas)
                    info["pasos"] = v["pasos"]
                    info["salsa"], info["tip"] = r.salsa, r.tip
                recetas[r.id] = info
        # Granos que se remojan: un recordatorio por tanda de días seguidos, y una sola olla por tanda.
        por_grano: dict[str, list[int]] = {}
        for dia, _, r, _ in plan:
            if r.remojo and dia not in por_grano.setdefault(r.remojo, []):
                por_grano[r.remojo].append(dia)
        for grano, usados in por_grano.items():
            tandas: list[list[int]] = []
            for d in sorted(usados):
                if tandas and d - tandas[-1][-1] <= 1:
                    tandas[-1].append(d)
                else:
                    tandas.append([d])
            for t in tandas:
                cuando = "esta noche" if t[0] > 1 else "desde temprano"
                para = f"el día {t[0]}" if len(t) == 1 else "los días " + " y ".join(map(str, t))
                nota = f"Remoja {grano} {cuando} para {para}" + (" (cocina una sola olla para todos)" if len(t) > 1 else "")
                menu[max(1, t[0] - 1)].setdefault("antes", []).append(nota)
        if extras["fruta"]:
            for d in menu.values():
                d["fruta"] = "1 banano por persona"
        if extras["limonada"] and "almuerzo" in comidas:
            for d in menu.values():
                d["bebida_almuerzo"] = "limonada de panela (licuadora)"
        filas = canasta.lista()
        basicos = canasta.costo(solo_basicos=True)
        platos = sum(1 for _ in plan) * personas
        extras_consumido = self._canasta_base(dias, personas, comidas, extras, canasta.excluir).consumido()
        consumido = canasta.consumido()
        aproximados = sum(c["aproximado"] for f in filas for c in f["compra"])
        holgura = sum(self.cat.productos[c["id"]].margen * c["precio_cop"] * c["paquetes"] for f in filas for c in f["compra"])
        resumen = {
            "tienda": self.cat.nombre_tienda,
            "productos_con_precio_aproximado": aproximados,
            "dias": dias,
            "personas": personas,
            "comidas": comidas,
            "electrodomesticos": sorted(aparatos),
            "total_cop": total,
            "basicos_de_despensa_cop": basicos,
            "valor_de_lo_que_se_come_cop": consumido,
            "por_persona_por_dia_cop": round(consumido / dias / personas),
            "por_plato_cop": round((consumido - extras_consumido) / platos) if platos else 0,
            "fruta_y_bebida_cop": extras_consumido,
            "platos_distintos": len(recetas),
            "precios_desde": self.cat.fecha_mas_antigua([c["id"] for f in filas for c in f["compra"]]),
        }
        if presupuesto is not None:
            resumen["presupuesto_cop"] = presupuesto
            resumen["alcanza"] = total <= presupuesto
            resumen["diferencia_cop"] = presupuesto - total
        if aproximados:
            # Como si todos los precios aproximados fallaran a la vez y hacia el mismo lado: mejor que sobre.
            resumen["total_minimo_cop"] = int((total - holgura) // 1000 * 1000)
            resumen["total_maximo_cop"] = int(-(-(total + holgura) // 1000) * 1000)
            if presupuesto is not None:
                resumen["alcanza_seguro"] = resumen["total_maximo_cop"] <= presupuesto
        if basicos:
            avisos.append(
                f"El total incluye {formatear_cop(basicos)} de básicos de despensa (sal, aceite, ajo...). "
                "Si ya los tienes, pásalos en tengo_en_casa y el total baja."
            )
        avisos.append(
            "total_cop es lo que pagas en caja. valor_de_lo_que_se_come_cop y por_plato_cop prorratean los paquetes "
            "por lo que se usa; lo que sobra (aceite, sal, arroz...) queda para la semana siguiente."
        )
        nombre = self.cat.nombre_tienda
        if aproximados:
            avisos.append(f"{aproximados} productos de esta lista tienen precio aproximado: en {nombre} calcula entre {formatear_cop(resumen['total_minimo_cop'])} y {formatear_cop(resumen['total_maximo_cop'])}.")
        avisos.append(f"Precios de una muestra de {self.cat.sitio} con fecha; cambian por tienda y semana. Proyecto no oficial, sin relación con {nombre}.")
        return {
            "resumen": resumen,
            "menu": [menu[d] for d in sorted(menu) if d >= 1],
            "recetas": recetas,
            "lista_de_compras": filas,
            "avisos": avisos,
        }


def _espaciar(plan):
    """Reordena los platos de cada comida para separar las repeticiones. El costo no cambia."""
    dias = sorted({d for d, _, _, _ in plan})
    slots = {(d, c) for d, c, _, _ in plan}
    asignado: dict[tuple[int, str], tuple] = {}
    for c in COMIDAS:
        elegidos = [(r, v) for _, cc, r, v in plan if cc == c]
        if not elegidos:
            continue
        pendientes = Counter(r.id for r, _ in elegidos)
        info = {r.id: (r, v) for r, v in elegidos}
        ultimo: dict[str, int] = {}
        for d in dias:
            if (d, c) not in slots:
                continue
            hoy = {asignado[(d, cc)][0].id for cc in COMIDAS if (d, cc) in asignado}
            opciones = [rid for rid, n in pendientes.items() if n > 0]
            rid = max(opciones, key=lambda x: (
                not (d == 1 and info[x][0].remojo),  # los granos que se remojan no van el primer día
                x not in hoy, d - ultimo.get(x, -99) > 1, pendientes[x], -ultimo.get(x, -99), x,
            ))
            pendientes[rid] -= 1
            ultimo[rid] = d
            asignado[(d, c)] = info[rid]
    return [(d, c, *asignado[(d, c)]) for d, c, _, _ in plan]


def _cantidad(valor: float, unidad: str) -> str:
    if unidad == "g" and valor >= 1000:
        return f"{valor / 1000:.2f}".rstrip("0").rstrip(".") + " kg"
    if unidad == "ml" and valor >= 1000:
        return f"{valor / 1000:.2f}".rstrip("0").rstrip(".") + " l"
    if unidad == "und":
        return f"{valor:g} und"
    return f"{round(valor):d} {unidad}"


def como_texto(menu: dict[str, Any]) -> str:
    """Versión en texto plano para pegar en WhatsApp."""
    r = menu["resumen"]
    tienda, aprox = r["tienda"], r["productos_con_precio_aproximado"]
    lineas = [
        f"🍽️ Menú de {r['dias']} días para {r['personas']} con {tienda}",
        f"Compra en {tienda}: {'≈ ' if aprox else ''}{formatear_cop(r['total_cop'])}",
        f"Cada plato sale a {formatear_cop(r['por_plato_cop'])} en lo que se usa (lo demás queda en la alacena)",
    ]
    if aprox:
        lineas.append(f"Lleva entre {formatear_cop(r['total_minimo_cop'])} y {formatear_cop(r['total_maximo_cop'])}")
    if "presupuesto_cop" in r:
        estado = "⚠️ no alcanza" if not r["alcanza"] else "⚠️ puede quedar justo" if r.get("alcanza_seguro") is False else "✅"
        lineas.append(f"Presupuesto: {formatear_cop(r['presupuesto_cop'])} {estado}")
    lineas.append("")
    for d in menu["menu"]:
        platos = " · ".join(f"{c['comida'].capitalize()}: {c['plato']}" for c in d["comidas"])
        lineas.append(f"Día {d['dia']}: {platos}")
        for a in d.get("antes", []):
            lineas.append(f"   ⏰ {a}")
    lineas.append("")
    lineas.append("🛒 Lista de compras")
    seccion = None
    for f in menu["lista_de_compras"]:
        s = "Básicos (si te faltan)" if f["basico_de_despensa"] else f["seccion"]
        if s != seccion:
            lineas.append(f"— {s}")
            seccion = s
        for c in f["compra"]:
            lineas.append(f"☐ {c['paquetes']} × {c['producto']} ({'≈ ' if c['aproximado'] else ''}{formatear_cop(c['precio_cop'] * c['paquetes'])})")
    lineas.append("")
    lineas.append(f"Precios de {tienda} desde el {r['precios_desde']}; pueden cambiar.{' ≈ es un precio aproximado.' if aprox else ''} Hecho con el MCP abierto de Isnos AI, no oficial de {tienda}.")
    return "\n".join(lineas)
