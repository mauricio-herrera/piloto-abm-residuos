#!/usr/bin/env python3
"""
Piloto ABM — Red de captación GIRO (Ley REP)
Espejo ejecutable del modelo NetLogo + escenario Peñalolén (TRL~2).

Uso:
  python3 giro_abm_piloto.py --scenario penalolen_demo --seed 7
  python3 giro_abm_piloto.py --scenario penalolen_manzanas --seed 7
  python3 giro_abm_piloto.py --out /ruta/dir --steps 120
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import random
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib.pyplot as plt
import numpy as np
import yaml
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyBboxPatch, Patch, Rectangle

try:
    from shapely.geometry import Point, shape
except ImportError:  # pragma: no cover
    Point = None  # type: ignore
    shape = None  # type: ignore

DOCS_DIR = Path(__file__).resolve().parent
DATA_DIR = DOCS_DIR / "data"


# ---------------------------------------------------------------------------
# Parámetros
# ---------------------------------------------------------------------------


@dataclass
class Params:
    n_hogares: int = 80
    n_gestores: int = 4
    n_recicladores: int = 3
    n_bateas: int = 5
    n_valorizadoras: int = 2
    umbral_retiro: float = 75.0
    capacidad_batea: float = 150.0
    capacidad_camion: float = 80.0
    capacidad_pretratamiento: float = 100.0
    generacion_hogar_dia: float = 0.8
    fraccion_merma: float = 0.08
    meta_anual_kg: float = 8000.0
    retardo_dias: int = 7
    retardo_ticket_v: int = 3
    horizonte_dias: int = 120
    seed: int = 42
    width: float = 32.0
    height: float = 32.0
    # Escenario / geo
    scenario_id: str = "abstracto"
    coord_mode: str = "abstract"  # abstract | geo
    geojson_path: Optional[str] = None
    manzanas_path: Optional[str] = None
    site_punto_limpio: Optional[Tuple[float, float]] = None  # (lon, lat) o (x, y)
    site_pretratamiento: Optional[Tuple[float, float]] = None
    site_valorizadoras: Optional[List[Tuple[float, float]]] = None
    move_speed_collect: float = 1.0
    move_speed_unload: float = 1.2
    proximity_collect: float = 1.5
    proximity_unload: float = 1.8
    # Ruteo OSM (solo escenario geo / Peñalolén)
    use_road_routing: bool = False
    graphml_path: Optional[str] = None
    gestor_m_dia_collect: float = 1800.0
    gestor_m_dia_unload: float = 2500.0
    proximity_m: float = 90.0


# ---------------------------------------------------------------------------
# Agentes (con IDs estables)
# ---------------------------------------------------------------------------


@dataclass
class Hogar:
    agent_id: str
    x: float
    y: float
    kg_pendiente: float = 0.0
    manzana_id: str = ""
    n_hog_manzana: int = 0
    n_per_manzana: int = 0
    gen_factor: float = 1.0


@dataclass
class Gestor:
    agent_id: str
    x: float
    y: float
    carga_kg: float = 0.0
    route_xy: List[Tuple[float, float]] = field(default_factory=list)
    planned_route: List[Tuple[float, float]] = field(default_factory=list)
    route_dest_id: str = ""
    dest_label: str = ""
    origin_label: str = "inicio"
    origin_xy: Optional[Tuple[float, float]] = None


@dataclass
class Reciclador:
    agent_id: str
    x: float
    y: float
    kg_stock: float = 20.0


@dataclass
class Batea:
    agent_id: str
    x: float
    y: float
    nivel_pct: float = 20.0
    capacidad_kg: float = 150.0
    tasa_llenado: float = 5.0


@dataclass
class PuntoLimpio:
    agent_id: str
    x: float
    y: float
    stock_kg: float = 0.0


@dataclass
class Pretratamiento:
    agent_id: str
    x: float
    y: float
    stock_patio_kg: float = 0.0
    capacidad_dia: float = 100.0


@dataclass
class Valorizadora:
    agent_id: str
    x: float
    y: float
    cola: List[Tuple[int, float]] = field(default_factory=list)
    recibidos_kg: float = 0.0


# ---------------------------------------------------------------------------
# Escenarios
# ---------------------------------------------------------------------------


# Escenarios conocidos de la UI/CLI (siempre listados; los datos pueden faltar).
KNOWN_SCENARIOS = ("abstracto", "penalolen_demo", "penalolen_manzanas")


def list_scenarios() -> List[str]:
    """Lista fija de escenarios para UI/CLI (no oculta Peñalolén si falta data/)."""
    return list(KNOWN_SCENARIOS)


def scenario_required_relpaths(scenario_id: str) -> List[str]:
    """Rutas relativas a la raíz del repo requeridas por el escenario."""
    if scenario_id == "penalolen_demo":
        return ["data/penalolen_demo.yaml", "data/penalolen_limite.geojson"]
    if scenario_id == "penalolen_manzanas":
        return [
            "data/penalolen_manzanas.yaml",
            "data/penalolen_limite.geojson",
            "data/penalolen_manzanas.geojson",
        ]
    return []


def missing_scenario_files(scenario_id: str) -> List[str]:
    """Relpaths bajo la raíz del repo que faltan para poder cargar el escenario."""
    missing: List[str] = []
    for rel in scenario_required_relpaths(scenario_id):
        if not (DOCS_DIR / rel).exists():
            missing.append(rel)
    return missing


def load_scenario(scenario_id: str = "abstracto") -> Tuple[Params, Dict[str, Any]]:
    """Carga Params + metadata (supuestos, sitios, nombre).

    CLI: si faltan archivos de Peñalolén, lanza FileNotFoundError con rutas relativas.
    """
    if scenario_id in ("", "abstracto", "default", None):
        return Params(), {
            "id": "abstracto",
            "nombre": "Abstracto (rectángulo)",
            "supuestos": [
                "Territorio ficticio 32×32; sin georreferencia.",
                "Parámetros ilustrativos del piloto original.",
            ],
            "sitios": {},
        }

    missing = missing_scenario_files(scenario_id)
    if missing:
        rels = ", ".join(missing)
        raise FileNotFoundError(
            f"Faltan archivos del escenario '{scenario_id}'. "
            f"Copia la carpeta data/ junto a los .py. "
            f"Rutas relativas necesarias: {rels}"
        )

    path = DATA_DIR / f"{scenario_id}.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    p = Params(scenario_id=scenario_id)
    for k, v in (raw.get("params") or {}).items():
        if hasattr(p, k):
            setattr(p, k, v)

    p.coord_mode = raw.get("coord_mode", "geo")
    gj = raw.get("geojson")
    if gj:
        geo_path = DATA_DIR / gj
        if not geo_path.exists():
            raise FileNotFoundError(
                f"Falta el GeoJSON del escenario '{scenario_id}': data/{gj}"
            )
        p.geojson_path = str(geo_path)

    mz = raw.get("manzanas")
    if mz:
        mz_path = DATA_DIR / mz
        if not mz_path.exists():
            raise FileNotFoundError(
                f"Falta el GeoJSON de manzanas del escenario '{scenario_id}': data/{mz}"
            )
        p.manzanas_path = str(mz_path)

    sitios = raw.get("sitios") or {}
    pl = sitios.get("punto_limpio") or {}
    pt = sitios.get("pretratamiento") or {}
    if pl:
        p.site_punto_limpio = (float(pl["lon"]), float(pl["lat"]))
    if pt:
        p.site_pretratamiento = (float(pt["lon"]), float(pt["lat"]))
    vals = sitios.get("valorizadoras") or []
    if vals:
        p.site_valorizadoras = [(float(v["lon"]), float(v["lat"])) for v in vals]
        p.n_valorizadoras = len(p.site_valorizadoras)

    if p.coord_mode == "geo":
        # Velocidades ~ grados/día (≈ 150–250 m) si no hay red vial
        p.move_speed_collect = 0.0025
        p.move_speed_unload = 0.003
        p.proximity_collect = 0.004
        p.proximity_unload = 0.005
        p.use_road_routing = True
        gml = raw.get("graphml") or "penalolen_drive.graphml"
        p.graphml_path = str(DATA_DIR / gml)
        if raw.get("gestor_m_dia_collect") is not None:
            p.gestor_m_dia_collect = float(raw["gestor_m_dia_collect"])
        if raw.get("gestor_m_dia_unload") is not None:
            p.gestor_m_dia_unload = float(raw["gestor_m_dia_unload"])

    meta = {
        "id": raw.get("id", scenario_id),
        "nombre": raw.get("nombre", scenario_id),
        "comuna": raw.get("comuna"),
        "region": raw.get("region"),
        "supuestos": raw.get("supuestos") or [],
        "sitios": sitios,
        "yaml_path": str(path),
    }
    return p, meta


def load_commune_polygon(geojson_path: str):
    if shape is None:
        raise ImportError("shapely es requerido para el escenario geo")
    data = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    if data.get("type") == "FeatureCollection":
        geom = data["features"][0]["geometry"]
    elif data.get("type") == "Feature":
        geom = data["geometry"]
    else:
        geom = data
    return shape(geom)


def load_manzanas(geojson_path: str) -> List[Dict[str, Any]]:
    """Carga manzanas censales compactas (geometría + n_hog / n_per)."""
    if shape is None:
        raise ImportError("shapely es requerido para el escenario de manzanas")
    data = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    features = data.get("features") or []
    out: List[Dict[str, Any]] = []
    for feat in features:
        geom = feat.get("geometry")
        if not geom:
            continue
        poly = shape(geom)
        if poly.is_empty:
            continue
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty:
            continue
        props = feat.get("properties") or {}
        n_hog = int(props.get("n_hog") or 0)
        n_per = int(props.get("n_per") or 0)
        out.append(
            {
                "id": str(props.get("manzent") or props.get("MANZENT") or ""),
                "distrito": str(props.get("distrito") or ""),
                "n_hog": n_hog,
                "n_per": n_per,
                "n_vp": int(props.get("n_vp") or 0),
                "n_vp_ocupada": int(props.get("n_vp_ocupada") or 0),
                "geom": poly,
                "weight": float(n_hog if n_hog > 0 else n_per),
            }
        )
    if not out:
        raise ValueError(f"No hay manzanas válidas en {geojson_path}")
    return out


def sample_point_in_polygon(poly, rng: random.Random, max_tries: int = 500) -> Tuple[float, float]:
    minx, miny, maxx, maxy = poly.bounds
    for _ in range(max_tries):
        x = rng.uniform(minx, maxx)
        y = rng.uniform(miny, maxy)
        if poly.contains(Point(x, y)):
            return x, y
    # fallback: punto interior (mejor que el centroide en polígonos cóncavos)
    try:
        c = poly.representative_point()
    except Exception:
        c = poly.centroid
    return float(c.x), float(c.y)


def _median(values: List[float]) -> float:
    if not values:
        return 1.0
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return 0.5 * (float(s[mid - 1]) + float(s[mid]))


def generation_factor_for_manzana(
    n_hog: int, n_per: int, median_hog: float, median_per: float
) -> float:
    """Escala la tasa base según hogares (o personas) de la manzana."""
    if n_hog > 0 and median_hog > 0:
        return max(0.25, float(n_hog) / median_hog)
    if n_per > 0 and median_per > 0:
        return max(0.25, float(n_per) / median_per)
    return 1.0


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _normalize_road_graph(G):
    """Asegura x/y float y length numérico (GraphML puede devolver strings)."""
    for _n, data in G.nodes(data=True):
        if "x" in data:
            data["x"] = float(data["x"])
        if "y" in data:
            data["y"] = float(data["y"])
    for _u, _v, _k, data in G.edges(keys=True, data=True):
        if "length" in data:
            data["length"] = float(data["length"])
    return G


def load_road_graph(path: Path):
    """Carga GraphML cacheado. Usa OSMnx si está; si no, NetworkX."""
    import networkx as nx

    try:
        import osmnx as ox

        G = ox.load_graphml(path)
    except Exception:
        G = nx.read_graphml(path)
        if not isinstance(G, nx.MultiDiGraph):
            G = nx.MultiDiGraph(G)
    return _normalize_road_graph(G)


def download_road_graph(geojson_path: str, out_path: Path):
    """Descarga red drive OSM del polígono comunal y la guarda en out_path."""
    import osmnx as ox

    poly = load_commune_polygon(geojson_path)
    ox.settings.use_cache = True
    ox.settings.log_console = False
    G = ox.graph_from_polygon(poly, network_type="drive", simplify=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, out_path)
    return _normalize_road_graph(G)


def ensure_road_graph(graphml_path: Optional[str], geojson_path: Optional[str]):
    """
    Devuelve (grafo, mensaje).
    Prefiere cache local; si falta, intenta descargar y guardar.
    """
    if not graphml_path:
        return None, "sin ruta de grafo"
    path = Path(graphml_path)
    if path.exists():
        try:
            return load_road_graph(path), f"cache {path.name}"
        except Exception as exc:
            return None, f"no se pudo leer {path.name}: {exc}"
    if not geojson_path:
        return None, f"falta {path.name} y no hay GeoJSON para descargar"
    try:
        G = download_road_graph(geojson_path, path)
        return G, f"descargado y cacheado en {path.name}"
    except Exception as exc:
        return None, f"sin red vial ({exc}); se usa línea recta"


class RoadRouter:
    """Rutas más cortas sobre la red vial OSM (peso = length en metros)."""

    def __init__(self, G):
        import networkx as nx

        self.nx = nx
        self.G = G
        self._nodes = [
            (n, float(d["x"]), float(d["y"]))
            for n, d in G.nodes(data=True)
            if "x" in d and "y" in d
        ]

    def nearest_node(self, lon: float, lat: float):
        best = None
        best_d = float("inf")
        for n, x, y in self._nodes:
            d = (x - lon) ** 2 + (y - lat) ** 2
            if d < best_d:
                best_d = d
                best = n
        return best

    def node_xy(self, n) -> Tuple[float, float]:
        d = self.G.nodes[n]
        return float(d["x"]), float(d["y"])

    def path_coords(
        self, lon1: float, lat1: float, lon2: float, lat2: float
    ) -> List[Tuple[float, float]]:
        n1 = self.nearest_node(lon1, lat1)
        n2 = self.nearest_node(lon2, lat2)
        coords: List[Tuple[float, float]] = [(lon1, lat1)]
        if n1 is None or n2 is None:
            coords.append((lon2, lat2))
            return coords
        try:
            nodes = self.nx.shortest_path(self.G, n1, n2, weight="length")
        except (self.nx.NetworkXNoPath, self.nx.NodeNotFound):
            # Grafo dirigido: reintentar en sentido inverso / no dirigido
            try:
                UG = self.G.to_undirected()
                nodes = self.nx.shortest_path(UG, n1, n2, weight="length")
            except (self.nx.NetworkXNoPath, self.nx.NodeNotFound):
                coords.append((lon2, lat2))
                return coords
        for n in nodes:
            coords.append(self.node_xy(n))
        coords.append((lon2, lat2))
        # Quitar duplicados consecutivos
        cleaned: List[Tuple[float, float]] = []
        for pt in coords:
            if not cleaned or haversine_m(cleaned[-1][0], cleaned[-1][1], pt[0], pt[1]) > 1.0:
                cleaned.append(pt)
        return cleaned if len(cleaned) >= 2 else [(lon1, lat1), (lon2, lat2)]


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------


class GiroRedCaptacion:
    """Simulación territorial simplificada de la red GIRO."""

    def __init__(self, p: Params, scenario_meta: Optional[Dict[str, Any]] = None):
        self.p = p
        self.scenario_meta = scenario_meta or {"id": p.scenario_id, "supuestos": []}
        self.rng = random.Random(p.seed)
        self.t = 0
        self.polygon = None

        self.kg_recolectados = 0.0
        self.kg_despachados_r = 0.0
        self.kg_tickets_v = 0.0
        self.kg_conciliados = 0.0
        self.kg_merma = 0.0
        self.desbordes = 0
        self.retiros = 0
        self.compras = 0.0

        self.hist = {
            "t": [],
            "recolectados": [],
            "despacho_r": [],
            "ticket_v": [],
            "conciliados": [],
            "meta": [],
            "nivel_bateas": [],
            "merma": [],
            "desbordes": [],
            "en_transito": [],
        }

        if p.coord_mode == "geo" and p.geojson_path:
            self.polygon = load_commune_polygon(p.geojson_path)

        self.manzanas: List[Dict[str, Any]] = []
        self.manzanas_ocupadas: List[Dict[str, Any]] = []
        self.median_n_hog = 1.0
        self.median_n_per = 1.0
        self.manzanas_geojson: Optional[Dict[str, Any]] = None
        if p.manzanas_path:
            self.manzanas = load_manzanas(p.manzanas_path)
            self.manzanas_ocupadas = [m for m in self.manzanas if m["weight"] > 0]
            if not self.manzanas_ocupadas:
                self.manzanas_ocupadas = list(self.manzanas)
            hog_vals = [float(m["n_hog"]) for m in self.manzanas if m["n_hog"] > 0]
            per_vals = [float(m["n_per"]) for m in self.manzanas if m["n_per"] > 0]
            self.median_n_hog = _median(hog_vals) if hog_vals else 1.0
            self.median_n_per = _median(per_vals) if per_vals else 1.0
            self.manzanas_geojson = json.loads(
                Path(p.manzanas_path).read_text(encoding="utf-8")
            )

        self.router: Optional[RoadRouter] = None
        self.routing_status = "línea recta"
        if p.use_road_routing and p.coord_mode == "geo":
            G, msg = ensure_road_graph(p.graphml_path, p.geojson_path)
            self.routing_status = msg
            if G is not None:
                self.router = RoadRouter(G)

        self._init_agents()
        if self.router is not None:
            for g in self.gestores:
                n = self.router.nearest_node(g.x, g.y)
                if n is not None:
                    g.x, g.y = self.router.node_xy(n)

    def _pick_manzana(self, weighted: bool = True) -> Optional[Dict[str, Any]]:
        pool = self.manzanas_ocupadas if weighted else self.manzanas
        if not pool:
            return None
        if not weighted:
            return self.rng.choice(pool)
        total = sum(m["weight"] for m in pool)
        if total <= 0:
            return self.rng.choice(pool)
        pick = self.rng.random() * total
        acc = 0.0
        for m in pool:
            acc += m["weight"]
            if pick <= acc:
                return m
        return pool[-1]

    def _xy_on_manzana(self, manzana: Dict[str, Any]) -> Tuple[float, float]:
        return sample_point_in_polygon(manzana["geom"], self.rng)

    def _snap_to_manzana(self, lon: float, lat: float) -> Tuple[float, float]:
        """Ancla un sitio ilustrativo al interior de la manzana más cercana."""
        if not self.manzanas:
            return lon, lat
        pt = Point(lon, lat)
        best = None
        best_d = float("inf")
        for m in self.manzanas:
            geom = m["geom"]
            if geom.contains(pt) or geom.covers(pt):
                return sample_point_in_polygon(geom, self.rng)
            d = geom.distance(pt)
            if d < best_d:
                best_d = d
                best = m
        if best is None:
            return lon, lat
        return self._xy_on_manzana(best)

    def _rand_xy(self) -> Tuple[float, float]:
        if self.manzanas:
            mz = self._pick_manzana(weighted=True)
            if mz is not None:
                return self._xy_on_manzana(mz)
        if self.polygon is not None:
            return sample_point_in_polygon(self.polygon, self.rng)
        return (
            self.rng.uniform(2, self.p.width * 0.55),
            self.rng.uniform(2, self.p.height * 0.9),
        )

    def _init_agents(self) -> None:
        p = self.p
        r = self.rng

        self.hogares = []
        for i in range(p.n_hogares):
            mz = self._pick_manzana(weighted=True) if self.manzanas else None
            if mz is not None:
                x, y = self._xy_on_manzana(mz)
                factor = generation_factor_for_manzana(
                    mz["n_hog"], mz["n_per"], self.median_n_hog, self.median_n_per
                )
                self.hogares.append(
                    Hogar(
                        agent_id=f"H{i+1:03d}",
                        x=x,
                        y=y,
                        manzana_id=mz["id"],
                        n_hog_manzana=mz["n_hog"],
                        n_per_manzana=mz["n_per"],
                        gen_factor=factor,
                    )
                )
            else:
                x, y = self._rand_xy()
                self.hogares.append(Hogar(agent_id=f"H{i+1:03d}", x=x, y=y))

        self.gestores = []
        for i in range(p.n_gestores):
            x, y = self._rand_xy()
            self.gestores.append(Gestor(agent_id=f"G{i+1:02d}", x=x, y=y))

        self.recicladores = []
        for i in range(p.n_recicladores):
            x, y = self._rand_xy()
            self.recicladores.append(
                Reciclador(
                    agent_id=f"R{i+1:02d}",
                    x=x,
                    y=y,
                    kg_stock=r.uniform(10, 50),
                )
            )

        self.bateas = []
        for i in range(p.n_bateas):
            x, y = self._rand_xy()
            self.bateas.append(
                Batea(
                    agent_id=f"B{i+1:02d}",
                    x=x,
                    y=y,
                    nivel_pct=r.uniform(0, 40),
                    capacidad_kg=p.capacidad_batea,
                    tasa_llenado=3 + r.uniform(0, 6),
                )
            )

        if p.site_punto_limpio:
            plx, ply = p.site_punto_limpio
        elif self.polygon is not None:
            plx, ply = sample_point_in_polygon(self.polygon, r)
        else:
            plx, ply = 10.0, 26.0
        if self.manzanas:
            plx, ply = self._snap_to_manzana(plx, ply)
        self.punto_limpio = PuntoLimpio(agent_id="PL1", x=plx, y=ply)

        if p.site_pretratamiento:
            ptx, pty = p.site_pretratamiento
        elif self.polygon is not None:
            ptx, pty = sample_point_in_polygon(self.polygon, r)
        else:
            ptx, pty = 20.0, 16.0
        if self.manzanas:
            ptx, pty = self._snap_to_manzana(ptx, pty)
        self.pretratamiento = Pretratamiento(
            agent_id="PT1",
            x=ptx,
            y=pty,
            capacidad_dia=p.capacidad_pretratamiento,
        )

        self.valorizadoras = []
        if p.site_valorizadoras:
            coords = p.site_valorizadoras
        else:
            coords = []
            for i in range(p.n_valorizadoras):
                if self.polygon is not None:
                    coords.append(sample_point_in_polygon(self.polygon, r))
                else:
                    coords.append((28.0, 8.0 + 8.0 * i))
        for i, (vx, vy) in enumerate(coords):
            if self.manzanas:
                vx, vy = self._snap_to_manzana(vx, vy)
            self.valorizadoras.append(
                Valorizadora(agent_id=f"V{i+1:02d}", x=vx, y=vy)
            )

    def step(self) -> None:
        self._generar_residuos()
        self._gestores_recolectan()
        self._vecinos_entregan()
        self._recicladores_venden()
        self._bateas_se_llenan()
        self._retirar_bateas()
        self._punto_limpio_despacha()
        self._pretratamiento_procesa()
        self._valorizadoras_emiten_tickets()
        self._conciliar_meta()
        self._record()
        self.t += 1

    def run(self, steps: Optional[int] = None) -> None:
        n = steps if steps is not None else self.p.horizonte_dias
        for _ in range(n):
            self.step()

    def _generar_residuos(self) -> None:
        g = self.p.generacion_hogar_dia
        for h in self.hogares:
            h.kg_pendiente += g * h.gen_factor * (0.7 + self.rng.random() * 0.6)

    def _move_toward(self, agent, tx: float, ty: float, speed: float) -> None:
        dx, dy = tx - agent.x, ty - agent.y
        dist = math.hypot(dx, dy) or 1e-12
        step = min(speed, dist)
        agent.x += step * dx / dist
        agent.y += step * dy / dist

    def _near(self, agent, tx: float, ty: float, abstract_prox: float) -> bool:
        if self.router is not None:
            return haversine_m(agent.x, agent.y, tx, ty) <= self.p.proximity_m
        return math.hypot(tx - agent.x, ty - agent.y) < abstract_prox

    def _advance_on_route(self, g: Gestor, meters: float) -> None:
        remaining = meters
        while remaining > 0 and len(g.route_xy) >= 2:
            nlon, nlat = g.route_xy[1]
            d = haversine_m(g.x, g.y, nlon, nlat)
            if d <= 1e-6:
                g.route_xy.pop(0)
                continue
            if d <= remaining:
                g.x, g.y = nlon, nlat
                g.route_xy.pop(0)
                remaining -= d
            else:
                frac = remaining / d
                g.x = g.x + frac * (nlon - g.x)
                g.y = g.y + frac * (nlat - g.y)
                remaining = 0.0

    def _move_gestor(
        self,
        g: Gestor,
        tx: float,
        ty: float,
        dest_id: str,
        dest_label: str,
        speed_abstract: float,
        meters: float,
    ) -> None:
        new_trip = g.route_dest_id != dest_id or len(g.route_xy) < 2
        if new_trip:
            g.origin_label = g.dest_label or "inicio"
            g.origin_xy = (g.x, g.y)
        g.dest_label = dest_label
        if self.router is None:
            self._move_toward(g, tx, ty, speed_abstract)
            g.route_xy = [(g.x, g.y), (tx, ty)]
            g.planned_route = [(g.origin_xy or (g.x, g.y)), (tx, ty)]
            g.route_dest_id = dest_id
            return
        if new_trip:
            g.route_xy = self.router.path_coords(g.x, g.y, tx, ty)
            g.planned_route = list(g.route_xy)
            g.route_dest_id = dest_id
        self._advance_on_route(g, meters)
        if g.route_xy:
            g.route_xy[0] = (g.x, g.y)

    def _gestores_recolectan(self) -> None:
        if self.router is None:
            self._gestores_recolectan_recto()
        else:
            self._gestores_recolectan_red()

    def _gestores_recolectan_recto(self) -> None:
        """Comportamiento original: línea recta, hogares + descarga PL/PT."""
        p = self.p
        for g in self.gestores:
            candidatos = [h for h in self.hogares if h.kg_pendiente > 2]
            if candidatos:
                obj = min(
                    candidatos,
                    key=lambda h: (h.x - g.x) ** 2 + (h.y - g.y) ** 2,
                )
                self._move_toward(g, obj.x, obj.y, p.move_speed_collect)
                if math.hypot(obj.x - g.x, obj.y - g.y) < p.proximity_collect:
                    toma = min(obj.kg_pendiente, p.capacidad_camion)
                    obj.kg_pendiente -= toma
                    g.carga_kg += toma
                    self.kg_recolectados += toma

            if g.carga_kg >= p.capacidad_camion * 0.6:
                if self.rng.random() < 0.5:
                    dest_x, dest_y = self.punto_limpio.x, self.punto_limpio.y
                    dest = "pl"
                else:
                    dest_x, dest_y = self.pretratamiento.x, self.pretratamiento.y
                    dest = "pt"
                self._move_toward(g, dest_x, dest_y, p.move_speed_unload)
                if math.hypot(dest_x - g.x, dest_y - g.y) < p.proximity_unload:
                    if dest == "pl":
                        self.punto_limpio.stock_kg += g.carga_kg
                    else:
                        self.pretratamiento.stock_patio_kg += g.carga_kg
                    g.carga_kg = 0.0

    def _gestores_recolectan_red(self) -> None:
        """Peñalolén: gestores recorren la red vial hacia hogares, bateas, PL o PT."""
        p = self.p
        claimed_bateas = set()
        for g in self.gestores:
            space = p.capacidad_camion - g.carga_kg

            if g.carga_kg >= p.capacidad_camion * 0.6:
                if self.rng.random() < 0.5:
                    dest_x, dest_y = self.punto_limpio.x, self.punto_limpio.y
                    dest = "pl"
                    dest_id, dest_label = self.punto_limpio.agent_id, "punto limpio"
                else:
                    dest_x, dest_y = self.pretratamiento.x, self.pretratamiento.y
                    dest = "pt"
                    dest_id, dest_label = self.pretratamiento.agent_id, "pretratamiento"
                self._move_gestor(
                    g,
                    dest_x,
                    dest_y,
                    dest_id,
                    dest_label,
                    p.move_speed_unload,
                    p.gestor_m_dia_unload,
                )
                if self._near(g, dest_x, dest_y, p.proximity_unload):
                    if dest == "pl":
                        self.punto_limpio.stock_kg += g.carga_kg
                    else:
                        self.pretratamiento.stock_patio_kg += g.carga_kg
                    g.carga_kg = 0.0
                    g.route_dest_id = ""
                continue

            bateas_llenas = [
                b
                for b in self.bateas
                if b.agent_id not in claimed_bateas
                and b.nivel_pct >= p.umbral_retiro
                and space > 1
            ]
            if bateas_llenas:
                b = min(
                    bateas_llenas,
                    key=lambda bb: (bb.x - g.x) ** 2 + (bb.y - g.y) ** 2,
                )
                claimed_bateas.add(b.agent_id)
                self._move_gestor(
                    g,
                    b.x,
                    b.y,
                    b.agent_id,
                    f"batea {b.agent_id}",
                    p.move_speed_collect,
                    p.gestor_m_dia_collect,
                )
                if self._near(g, b.x, b.y, p.proximity_collect):
                    kg = (b.nivel_pct / 100.0) * b.capacidad_kg
                    toma = min(kg, space)
                    if toma > 0:
                        frac = toma / max(kg, 1e-9)
                        b.nivel_pct = max(0.0, b.nivel_pct * (1.0 - frac))
                        g.carga_kg += toma
                        self.kg_recolectados += toma
                        self.retiros += 1
                    g.route_dest_id = ""
                continue

            candidatos = [h for h in self.hogares if h.kg_pendiente > 2]
            if candidatos:
                obj = min(
                    candidatos,
                    key=lambda h: (h.x - g.x) ** 2 + (h.y - g.y) ** 2,
                )
                self._move_gestor(
                    g,
                    obj.x,
                    obj.y,
                    obj.agent_id,
                    f"hogar {obj.agent_id}",
                    p.move_speed_collect,
                    p.gestor_m_dia_collect,
                )
                if self._near(g, obj.x, obj.y, p.proximity_collect):
                    toma = min(obj.kg_pendiente, max(0.0, p.capacidad_camion - g.carga_kg))
                    obj.kg_pendiente -= toma
                    g.carga_kg += toma
                    self.kg_recolectados += toma
                    g.route_dest_id = ""

    def _vecinos_entregan(self) -> None:
        for h in self.hogares:
            if h.kg_pendiente > 5 and self.rng.random() < 0.25:
                entrega = min(h.kg_pendiente, 8.0)
                h.kg_pendiente -= entrega
                if self.rng.random() < 0.6 and self.bateas:
                    b = self.rng.choice(self.bateas)
                    b.nivel_pct = min(
                        100.0, b.nivel_pct + 100.0 * entrega / b.capacidad_kg
                    )
                else:
                    self.punto_limpio.stock_kg += entrega

    def _recicladores_venden(self) -> None:
        for rec in self.recicladores:
            rec.kg_stock += self.rng.uniform(0, 8)
            if rec.kg_stock > 15 and self.rng.random() < 0.4:
                venta = min(rec.kg_stock, 10 + self.rng.uniform(0, 20))
                rec.kg_stock -= venta
                self.compras += venta
                self.pretratamiento.stock_patio_kg += venta
                self.kg_recolectados += venta

    def _bateas_se_llenan(self) -> None:
        for b in self.bateas:
            b.nivel_pct = min(
                110.0,
                b.nivel_pct + b.tasa_llenado * (0.8 + self.rng.random() * 0.4),
            )
            if b.nivel_pct > 100:
                self.desbordes += 1
                b.nivel_pct = 100.0

    def _nivel_a_ojo(self, b: Batea) -> float:
        return max(0.0, min(100.0, b.nivel_pct + self.rng.uniform(-15, 15)))

    def _retirar_bateas(self) -> None:
        # Respaldo: si un gestor no alcanzó una batea sobre umbral, retiro “de patio”
        # (el escenario abstracto sigue usando solo esta regla).
        for b in self.bateas:
            if self._nivel_a_ojo(b) >= self.p.umbral_retiro:
                kg = (b.nivel_pct / 100.0) * b.capacidad_kg
                b.nivel_pct = 0.0
                self.retiros += 1
                self.pretratamiento.stock_patio_kg += kg
                self.kg_recolectados += kg

    def _punto_limpio_despacha(self) -> None:
        if self.punto_limpio.stock_kg > 40:
            lote = min(self.punto_limpio.stock_kg, 60.0)
            self.punto_limpio.stock_kg -= lote
            self.pretratamiento.stock_patio_kg += lote

    def _pretratamiento_procesa(self) -> None:
        pt = self.pretratamiento
        procesable = min(pt.stock_patio_kg, pt.capacidad_dia)
        if procesable <= 0:
            return
        merma = procesable * (
            self.p.fraccion_merma * (0.7 + self.rng.random() * 0.6)
        )
        despacho = procesable - merma
        pt.stock_patio_kg -= procesable
        self.kg_merma += merma
        self.kg_despachados_r += despacho
        val = self.rng.choice(self.valorizadoras)
        val.cola.append((self.t + self.p.retardo_ticket_v, despacho))

    def _valorizadoras_emiten_tickets(self) -> None:
        for v in self.valorizadoras:
            restantes = []
            for t_listo, kg in v.cola:
                if self.t >= t_listo:
                    ticket = kg * (0.95 + self.rng.random() * 0.08)
                    v.recibidos_kg += ticket
                    self.kg_tickets_v += ticket
                else:
                    restantes.append((t_listo, kg))
            v.cola = restantes

    def _conciliar_meta(self) -> None:
        if self.t > self.p.retardo_dias:
            delta = max(0.0, self.kg_tickets_v - self.kg_conciliados)
            self.kg_conciliados += delta * 0.15

    def _record(self) -> None:
        nivel = (
            float(np.mean([b.nivel_pct for b in self.bateas]))
            if self.bateas
            else 0.0
        )
        self.hist["t"].append(self.t)
        self.hist["recolectados"].append(self.kg_recolectados)
        self.hist["despacho_r"].append(self.kg_despachados_r)
        self.hist["ticket_v"].append(self.kg_tickets_v)
        self.hist["conciliados"].append(self.kg_conciliados)
        self.hist["meta"].append(self.p.meta_anual_kg)
        self.hist["nivel_bateas"].append(nivel)
        self.hist["merma"].append(self.kg_merma)
        self.hist["desbordes"].append(self.desbordes)
        self.hist["en_transito"].append(
            max(0.0, self.kg_tickets_v - self.kg_conciliados)
        )

    @property
    def avance_meta_pct(self) -> float:
        if self.p.meta_anual_kg <= 0:
            return 0.0
        return 100.0 * self.kg_conciliados / self.p.meta_anual_kg


# ---------------------------------------------------------------------------
# Tablas / export
# ---------------------------------------------------------------------------


def agents_table(model: GiroRedCaptacion) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    geo = model.p.coord_mode == "geo"
    xlab, ylab = ("lon", "lat") if geo else ("x", "y")

    def row(agent_id, tipo, x, y, estado, detalle=""):
        return {
            "id": agent_id,
            "tipo": tipo,
            xlab: round(x, 5) if geo else round(x, 2),
            ylab: round(y, 5) if geo else round(y, 2),
            "estado": estado,
            "detalle": detalle,
        }

    for h in model.hogares:
        detalle = ""
        if h.manzana_id:
            detalle = (
                f"manzana {h.manzana_id} · {h.n_hog_manzana} hog · "
                f"{h.n_per_manzana} pers · factor {h.gen_factor:.2f}"
            )
        rows.append(
            row(
                h.agent_id,
                "hogar",
                h.x,
                h.y,
                f"{h.kg_pendiente:.1f} kg pend.",
                detalle,
            )
        )
    for g in model.gestores:
        rows.append(row(g.agent_id, "gestor", g.x, g.y, f"carga {g.carga_kg:.1f} kg"))
    for r in model.recicladores:
        rows.append(row(r.agent_id, "reciclador", r.x, r.y, f"stock {r.kg_stock:.1f} kg"))
    for b in model.bateas:
        rows.append(
            row(
                b.agent_id,
                "batea",
                b.x,
                b.y,
                f"{b.nivel_pct:.0f}%",
                f"cap {b.capacidad_kg:.0f} kg",
            )
        )
    pl = model.punto_limpio
    rows.append(row(pl.agent_id, "punto_limpio", pl.x, pl.y, f"{pl.stock_kg:.1f} kg"))
    pt = model.pretratamiento
    rows.append(
        row(pt.agent_id, "pretratamiento", pt.x, pt.y, f"patio {pt.stock_patio_kg:.1f} kg")
    )
    for v in model.valorizadoras:
        rows.append(
            row(
                v.agent_id,
                "valorizadora",
                v.x,
                v.y,
                f"V={v.recibidos_kg:.1f} kg",
                f"cola {len(v.cola)}",
            )
        )
    return rows


def hist_to_csv_string(model: GiroRedCaptacion) -> str:
    buf = io.StringIO()
    keys = list(model.hist.keys())
    w = csv.writer(buf)
    w.writerow(keys)
    n = len(model.hist["t"])
    for i in range(n):
        w.writerow([model.hist[k][i] for k in keys])
    return buf.getvalue()


def write_hist_csv(model: GiroRedCaptacion, path: Path) -> Path:
    path.write_text(hist_to_csv_string(model), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Visualización matplotlib (esquemática / IDs + leyenda)
# ---------------------------------------------------------------------------


def draw_world(model: GiroRedCaptacion, ax, show_hogares: bool = True) -> None:
    ax.clear()
    geo = model.p.coord_mode == "geo"

    title = (
        f"Red GIRO — {model.scenario_meta.get('nombre', model.p.scenario_id)} — "
        f"día {model.t} | meta {model.avance_meta_pct:.1f}% | "
        f"desbordes {model.desbordes} | retiros {model.retiros}"
    )
    ax.set_title(title, fontsize=10)

    if geo and model.polygon is not None:
        # dibujar contorno
        if model.polygon.geom_type == "Polygon":
            rings = [model.polygon.exterior.coords]
        else:
            rings = [g.exterior.coords for g in model.polygon.geoms]
        for ring in rings:
            xs, ys = zip(*ring)
            ax.fill(xs, ys, color="#d8e8d0", alpha=0.5, zorder=0)
            ax.plot(xs, ys, color="#2f5d3a", linewidth=1.2, zorder=1)
        if model.manzanas:
            for mz in model.manzanas:
                geom = mz["geom"]
                parts = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
                for part in parts:
                    mx, my = zip(*part.exterior.coords)
                    ax.plot(mx, my, color="#7a8f78", linewidth=0.35, alpha=0.55, zorder=1)
        minx, miny, maxx, maxy = model.polygon.bounds
        pad_x = (maxx - minx) * 0.05
        pad_y = (maxy - miny) * 0.05
        ax.set_xlim(minx - pad_x, maxx + pad_x)
        ax.set_ylim(miny - pad_y, maxy + pad_y)
        ax.set_xlabel("lon")
        ax.set_ylabel("lat")
        ax.set_aspect("equal")
    else:
        ax.set_xlim(0, model.p.width)
        ax.set_ylim(0, model.p.height)
        ax.set_aspect("equal")
        ax.add_patch(Rectangle((0, 0), 22, 32, color="#d8e8d0", zorder=0))
        ax.add_patch(Rectangle((22, 0), 10, 32, color="#d0d8e8", zorder=0))
        ax.text(6, 30.5, "Comuna / captación", fontsize=8, color="#335533")
        ax.text(23.2, 30.5, "Valorización", fontsize=8, color="#333366")
        ax.set_xticks([])
        ax.set_yticks([])

    if show_hogares:
        hx = [h.x for h in model.hogares]
        hy = [h.y for h in model.hogares]
        ax.scatter(hx, hy, s=8, c="#8B6914", marker="s", alpha=0.55, zorder=2, label="_h")

    examples = example_gestor_routes(model, k=3)
    example_ids = {g.agent_id for g, _c, _col in examples}
    # Rutas no destacadas: gris tenue para no tapar el mapa
    for g in model.gestores:
        if g.agent_id in example_ids:
            continue
        path = g.planned_route if len(g.planned_route) >= 2 else g.route_xy
        if path and len(path) >= 2:
            ax.plot(
                [pt[0] for pt in path],
                [pt[1] for pt in path],
                color="#95a5a6",
                linewidth=1.0,
                alpha=0.35,
                zorder=2,
            )
    for g, caption, color in examples:
        path = g.planned_route if len(g.planned_route) >= 2 else g.route_xy
        if not path or len(path) < 2:
            continue
        ax.plot(
            [pt[0] for pt in path],
            [pt[1] for pt in path],
            color=color,
            linewidth=2.6,
            alpha=0.95,
            zorder=3,
        )
        sx, sy = path[0]
        ex, ey = path[-1]
        ax.scatter([sx], [sy], s=28, c=color, marker="o", zorder=6, edgecolors="white")
        ax.scatter([ex], [ey], s=36, c=color, marker="X", zorder=6)
        ax.text(sx, sy, f" {g.agent_id} inicio", fontsize=6, color=color, zorder=6)
        ax.text(ex, ey, f" {caption.split('→')[-1].strip()}", fontsize=6, color=color, zorder=6)

    for b in model.bateas:
        color = "#c45c26" if b.nivel_pct >= model.p.umbral_retiro else "#e6a057"
        s = 0.0012 if geo else 0.6
        ax.add_patch(
            FancyBboxPatch(
                (b.x - s, b.y - s),
                2 * s,
                2 * s,
                boxstyle="round,pad=0.0001" if geo else "round,pad=0.05",
                facecolor=color,
                edgecolor="#5a2e0c",
                zorder=3,
            )
        )
        off = 0.0018 if geo else 1.1
        ax.text(
            b.x,
            b.y + off,
            f"{b.agent_id} {b.nivel_pct:.0f}%",
            ha="center",
            fontsize=6,
            color="#5a2e0c",
            zorder=5,
        )

    pl = model.punto_limpio
    s = 0.0015 if geo else 1.0
    ax.add_patch(
        Rectangle(
            (pl.x - s, pl.y - s),
            2 * s,
            2 * s,
            facecolor="#3d8b6e",
            edgecolor="#1f4d3a",
            zorder=3,
        )
    )
    ax.text(
        pl.x,
        pl.y - (0.0025 if geo else 1.6),
        f"{pl.agent_id} {pl.stock_kg:.0f}kg",
        ha="center",
        fontsize=6,
        zorder=5,
    )

    pt = model.pretratamiento
    s = 0.0018 if geo else 1.2
    ax.add_patch(
        Rectangle(
            (pt.x - s, pt.y - s),
            2 * s,
            2 * s,
            facecolor="#4a6fa5",
            edgecolor="#243b5c",
            zorder=3,
        )
    )
    ax.text(
        pt.x,
        pt.y - (0.0028 if geo else 1.9),
        f"{pt.agent_id} {pt.stock_patio_kg:.0f}kg",
        ha="center",
        fontsize=6,
        zorder=5,
    )

    for v in model.valorizadoras:
        rad = 0.0015 if geo else 1.1
        ax.add_patch(
            Circle(
                (v.x, v.y),
                rad,
                facecolor="#6b4c9a",
                edgecolor="#2f1f4a",
                zorder=3,
            )
        )
        ax.text(
            v.x,
            v.y - (0.0028 if geo else 1.8),
            f"{v.agent_id} V={v.recibidos_kg:.0f}",
            ha="center",
            fontsize=6,
            zorder=5,
        )

    for g in model.gestores:
        ax.plot(g.x, g.y, marker="^", color="#c0392b", markersize=8, zorder=4)
        ax.text(
            g.x,
            g.y + (0.0015 if geo else 0.5),
            f"{g.agent_id}" + (f" {g.carga_kg:.0f}" if g.carga_kg > 0 else ""),
            fontsize=6,
            color="#c0392b",
            zorder=5,
        )

    for rec in model.recicladores:
        ax.plot(rec.x, rec.y, marker="o", color="#16a085", markersize=6, zorder=4)
        ax.text(
            rec.x,
            rec.y + (0.0012 if geo else 0.4),
            rec.agent_id,
            fontsize=6,
            color="#0e6655",
            zorder=5,
        )

    legend_elements = [
        Line2D([0], [0], marker="s", color="w", markerfacecolor="#8B6914", markersize=6, label="Hogar (muestra)"),
        Line2D([0], [0], marker="^", color="w", markerfacecolor="#c0392b", markersize=8, label="Gestor G##"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#16a085", markersize=7, label="Reciclador R##"),
        Patch(facecolor="#e6a057", edgecolor="#5a2e0c", label="Batea B##"),
        Patch(facecolor="#3d8b6e", edgecolor="#1f4d3a", label="Punto limpio PL1"),
        Patch(facecolor="#4a6fa5", edgecolor="#243b5c", label="Pretratamiento PT1"),
        Patch(facecolor="#6b4c9a", edgecolor="#2f1f4a", label="Valorizadora V##"),
    ]
    for _g, caption, color in examples:
        legend_elements.append(
            Line2D([0], [0], color=color, linewidth=2.6, label=caption)
        )
    ax.legend(handles=legend_elements, loc="upper right", fontsize=7, framealpha=0.9)


EXAMPLE_ROUTE_COLORS = ["#d62728", "#1f77b4", "#9467bd"]


def _short_place(label: str, dest_id: str = "") -> str:
    if dest_id:
        if dest_id.startswith("H"):
            return f"hogar {dest_id}"
        if dest_id.startswith("B"):
            return dest_id
        if dest_id in ("PL1", "PT1") or dest_id.startswith("V"):
            return dest_id
    text = (label or "").strip()
    if text.startswith("hogar "):
        return text
    if text.startswith("batea "):
        return text.replace("batea ", "")
    if text == "punto limpio":
        return "PL1"
    if text == "pretratamiento":
        return "PT1"
    return text or "destino"


def route_caption(g: Gestor) -> str:
    start = _short_place(g.origin_label, "")
    if start == "inicio" and g.origin_label and g.origin_label != "inicio":
        start = _short_place(g.origin_label)
    end = _short_place(g.dest_label, g.route_dest_id)
    return f"{g.agent_id}: {start} → {end}"


def example_gestor_routes(model: GiroRedCaptacion, k: int = 3):
    """Elige hasta k rutas de ejemplo (las más largas / visibles)."""
    scored = []
    for g in model.gestores:
        path = g.planned_route if len(g.planned_route) >= 2 else g.route_xy
        if not path or len(path) < 2:
            continue
        length = 0.0
        for a, b in zip(path, path[1:]):
            length += math.hypot(b[0] - a[0], b[1] - a[1])
        scored.append((length, len(path), g))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    chosen = []
    for i, (_ln, _n, g) in enumerate(scored[:k]):
        chosen.append((g, route_caption(g), EXAMPLE_ROUTE_COLORS[i % len(EXAMPLE_ROUTE_COLORS)]))
    return chosen


def make_map_figure(model: GiroRedCaptacion, figsize=(9, 8), show_hogares: bool = True):
    fig, ax = plt.subplots(figsize=figsize)
    draw_world(model, ax, show_hogares=show_hogares)
    fig.tight_layout()
    return fig


def make_series_figure(model: GiroRedCaptacion, figsize=(10, 7)):
    fig, axes = plt.subplots(2, 1, figsize=figsize, sharex=True)
    t = model.hist["t"]
    axes[0].plot(t, model.hist["recolectados"], label="Recolectado", color="#2980b9")
    axes[0].plot(t, model.hist["despacho_r"], label="Despacho R", color="#e67e22")
    axes[0].plot(t, model.hist["ticket_v"], label="Ticket V", color="#8e44ad")
    axes[0].plot(t, model.hist["conciliados"], label="Conciliado (meta)", color="#27ae60")
    axes[0].plot(t, model.hist["meta"], label="Meta REP", color="#c0392b", linestyle="--")
    axes[0].set_ylabel("kg acumulados")
    axes[0].set_title("Cadena de medición: recolección → R → V → meta conciliada")
    axes[0].legend(loc="upper left", fontsize=8)
    axes[0].grid(True, alpha=0.3)

    axes[1].plot(t, model.hist["nivel_bateas"], label="Nivel medio bateas %", color="#e67e22")
    axes[1].plot(t, model.hist["merma"], label="Merma acum. kg", color="#7f8c8d")
    axes[1].plot(t, model.hist["en_transito"], label="kg aún no vistos por meta", color="#16a085")
    axes[1].set_xlabel("día")
    axes[1].set_ylabel("valor")
    axes[1].set_title("Bateas, merma y retardo de información hacia la meta")
    axes[1].legend(loc="upper left", fontsize=8)
    axes[1].grid(True, alpha=0.3)
    fig.tight_layout()
    return fig


def make_plotly_figures(model: GiroRedCaptacion):
    """Devuelve (fig_cadena, fig_operacion) Plotly."""
    import plotly.graph_objects as go

    t = model.hist["t"]
    fig1 = go.Figure()
    fig1.add_trace(go.Scatter(x=t, y=model.hist["recolectados"], name="Recolectado", line=dict(color="#2980b9")))
    fig1.add_trace(go.Scatter(x=t, y=model.hist["despacho_r"], name="Despacho R", line=dict(color="#e67e22")))
    fig1.add_trace(go.Scatter(x=t, y=model.hist["ticket_v"], name="Ticket V", line=dict(color="#8e44ad")))
    fig1.add_trace(go.Scatter(x=t, y=model.hist["conciliados"], name="Conciliado", line=dict(color="#27ae60")))
    fig1.add_trace(
        go.Scatter(
            x=t,
            y=model.hist["meta"],
            name="Meta REP",
            line=dict(color="#c0392b", dash="dash"),
        )
    )
    fig1.update_layout(
        title="Cadena de medición: recolección → R → V → meta",
        xaxis_title="día",
        yaxis_title="kg acumulados",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        margin=dict(l=40, r=20, t=60, b=40),
        height=360,
    )

    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(x=t, y=model.hist["nivel_bateas"], name="Nivel medio bateas %", line=dict(color="#e67e22")))
    fig2.add_trace(go.Scatter(x=t, y=model.hist["merma"], name="Merma acum. kg", line=dict(color="#7f8c8d")))
    fig2.add_trace(go.Scatter(x=t, y=model.hist["en_transito"], name="kg no vistos por meta", line=dict(color="#16a085")))
    fig2.update_layout(
        title="Operación: bateas, merma y retardo hacia la meta",
        xaxis_title="día",
        yaxis_title="valor",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        margin=dict(l=40, r=20, t=60, b=40),
        height=360,
    )
    return fig1, fig2


def build_folium_map(model: GiroRedCaptacion, show_hogares: bool = True):
    """Mapa Leaflet con polígono comunal e IDs de agentes."""
    import folium
    from folium import FeatureGroup

    if model.polygon is None:
        # centro abstracto
        m = folium.Map(location=[-33.48, -70.55], zoom_start=12, tiles="OpenStreetMap")
        return m

    minx, miny, maxx, maxy = model.polygon.bounds
    center = [(miny + maxy) / 2, (minx + maxx) / 2]
    m = folium.Map(location=center, zoom_start=13, tiles="OpenStreetMap")

    # polígono
    def _rings(poly):
        if poly.geom_type == "Polygon":
            return [list(poly.exterior.coords)]
        return [list(g.exterior.coords) for g in poly.geoms]

    for ring in _rings(model.polygon):
        folium.Polygon(
            locations=[(lat, lon) for lon, lat in ring],
            color="#2f5d3a",
            weight=2,
            fill=True,
            fill_color="#a8d5a2",
            fill_opacity=0.25,
            tooltip=model.scenario_meta.get("nombre", "Comuna"),
        ).add_to(m)

    if model.manzanas_geojson:
        fg_mz = FeatureGroup(name="Manzanas censales", show=True)
        folium.GeoJson(
            model.manzanas_geojson,
            name="Manzanas censales",
            style_function=lambda _feat: {
                "color": "#4d6358",
                "weight": 1.05,
                "fillColor": "#c5d5c0",
                "fillOpacity": 0.07,
                "opacity": 0.78,
            },
            highlight_function=lambda _feat: {
                "weight": 1.6,
                "color": "#2f5d3a",
                "fillOpacity": 0.12,
            },
            tooltip=folium.GeoJsonTooltip(
                fields=["manzent", "distrito", "n_hog", "n_per"],
                aliases=["Manzana", "Distrito", "Hogares", "Personas"],
                sticky=False,
            ),
        ).add_to(fg_mz)
        fg_mz.add_to(m)

    if show_hogares:
        fg_h = FeatureGroup(name="Hogares (muestra)", show=True)
        for h in model.hogares:
            extra = ""
            if h.manzana_id:
                extra = f" · manzana {h.manzana_id} ({h.n_hog_manzana} hog)"
            folium.CircleMarker(
                location=[h.y, h.x],
                radius=2,
                color="#8B6914",
                fill=True,
                fill_opacity=0.6,
                tooltip=f"{h.agent_id}: {h.kg_pendiente:.1f} kg{extra}",
            ).add_to(fg_h)
        fg_h.add_to(m)

    examples = example_gestor_routes(model, k=3)
    example_ids = {g.agent_id for g, _c, _col in examples}

    fg_bg = FeatureGroup(name="Otras rutas (tenue)", show=True)
    for g in model.gestores:
        if g.agent_id in example_ids:
            continue
        path = g.planned_route if len(g.planned_route) >= 2 else g.route_xy
        if path and len(path) >= 2:
            folium.PolyLine(
                locations=[(lat, lon) for lon, lat in path],
                color="#95a5a6",
                weight=2,
                opacity=0.35,
                tooltip=f"{g.agent_id} → {g.dest_label or g.route_dest_id}",
            ).add_to(fg_bg)
    fg_bg.add_to(m)

    fg_ex = FeatureGroup(name="Rutas de ejemplo", show=True)
    legend_rows = []
    for g, caption, color in examples:
        path = g.planned_route if len(g.planned_route) >= 2 else g.route_xy
        if not path or len(path) < 2:
            continue
        folium.PolyLine(
            locations=[(lat, lon) for lon, lat in path],
            color=color,
            weight=5,
            opacity=0.9,
            tooltip=caption,
        ).add_to(fg_ex)
        slon, slat = path[0]
        elon, elat = path[-1]
        folium.CircleMarker(
            location=[slat, slon],
            radius=6,
            color=color,
            fill=True,
            fill_color="#ffffff",
            fill_opacity=0.95,
            tooltip=f"{g.agent_id} inicio",
        ).add_to(fg_ex)
        folium.Marker(
            location=[slat, slon],
            icon=folium.DivIcon(
                html=(
                    f'<div style="font-size:10px;font-weight:700;color:{color};'
                    f'white-space:nowrap;text-shadow:0 0 3px #fff">{g.agent_id} inicio</div>'
                )
            ),
        ).add_to(fg_ex)
        end_name = caption.split("→")[-1].strip()
        folium.CircleMarker(
            location=[elat, elon],
            radius=6,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.9,
            tooltip=f"{g.agent_id} fin: {end_name}",
        ).add_to(fg_ex)
        folium.Marker(
            location=[elat, elon],
            icon=folium.DivIcon(
                html=(
                    f'<div style="font-size:10px;font-weight:700;color:{color};'
                    f'white-space:nowrap;text-shadow:0 0 3px #fff">{g.agent_id} → {end_name}</div>'
                )
            ),
        ).add_to(fg_ex)
        legend_rows.append(
            f'<div><span style="display:inline-block;width:18px;height:4px;'
            f'background:{color};margin-right:6px;vertical-align:middle"></span>{caption}</div>'
        )
    fg_ex.add_to(m)

    if legend_rows:
        legend_html = (
            '<div style="position:fixed;bottom:28px;left:28px;z-index:9999;'
            'background:rgba(255,255,255,0.92);padding:8px 10px;border:1px solid #bbb;'
            'border-radius:4px;font-size:12px;line-height:1.45;max-width:280px">'
            "<b>Rutas de ejemplo</b>"
            + "".join(legend_rows)
            + '<div style="color:#666;margin-top:4px">Otras rutas en gris tenue.</div></div>'
        )
        m.get_root().html.add_child(folium.Element(legend_html))

    for b in model.bateas:
        color = "#c45c26" if b.nivel_pct >= model.p.umbral_retiro else "#e6a057"
        folium.Marker(
            location=[b.y, b.x],
            tooltip=f"{b.agent_id} — {b.nivel_pct:.0f}%",
            popup=f"<b>{b.agent_id}</b><br>Nivel {b.nivel_pct:.0f}%<br>Cap {b.capacidad_kg:.0f} kg",
            icon=folium.Icon(color="orange", icon="cube", prefix="fa"),
        ).add_to(m)
        folium.Marker(
            location=[b.y, b.x],
            icon=folium.DivIcon(
                html=f'<div style="font-size:10px;color:#5a2e0c;font-weight:600">{b.agent_id}</div>'
            ),
        ).add_to(m)

    pl = model.punto_limpio
    folium.Marker(
        [pl.y, pl.x],
        tooltip=f"{pl.agent_id}",
        popup=f"<b>{pl.agent_id}</b><br>Stock {pl.stock_kg:.0f} kg",
        icon=folium.Icon(color="green", icon="home", prefix="fa"),
    ).add_to(m)
    folium.Marker(
        [pl.y, pl.x],
        icon=folium.DivIcon(
            html=f'<div style="font-size:11px;color:#1f4d3a;font-weight:700">{pl.agent_id}</div>'
        ),
    ).add_to(m)

    pt = model.pretratamiento
    folium.Marker(
        [pt.y, pt.x],
        tooltip=f"{pt.agent_id}",
        popup=f"<b>{pt.agent_id}</b><br>Patio {pt.stock_patio_kg:.0f} kg",
        icon=folium.Icon(color="blue", icon="cog", prefix="fa"),
    ).add_to(m)
    folium.Marker(
        [pt.y, pt.x],
        icon=folium.DivIcon(
            html=f'<div style="font-size:11px;color:#243b5c;font-weight:700">{pt.agent_id}</div>'
        ),
    ).add_to(m)

    for v in model.valorizadoras:
        folium.Marker(
            [v.y, v.x],
            tooltip=f"{v.agent_id}",
            popup=f"<b>{v.agent_id}</b><br>Tickets V={v.recibidos_kg:.0f} kg",
            icon=folium.Icon(color="purple", icon="flag", prefix="fa"),
        ).add_to(m)
        folium.Marker(
            [v.y, v.x],
            icon=folium.DivIcon(
                html=f'<div style="font-size:11px;color:#2f1f4a;font-weight:700">{v.agent_id}</div>'
            ),
        ).add_to(m)

    for g in model.gestores:
        folium.Marker(
            [g.y, g.x],
            tooltip=f"{g.agent_id} carga {g.carga_kg:.0f}",
            popup=f"<b>{g.agent_id}</b><br>Carga {g.carga_kg:.1f} kg",
            icon=folium.Icon(color="red", icon="truck", prefix="fa"),
        ).add_to(m)
        folium.Marker(
            [g.y, g.x],
            icon=folium.DivIcon(
                html=f'<div style="font-size:10px;color:#c0392b;font-weight:700">{g.agent_id}</div>'
            ),
        ).add_to(m)

    for rec in model.recicladores:
        folium.CircleMarker(
            [rec.y, rec.x],
            radius=6,
            color="#16a085",
            fill=True,
            tooltip=f"{rec.agent_id}",
            popup=f"<b>{rec.agent_id}</b><br>Stock {rec.kg_stock:.1f} kg",
        ).add_to(m)

    folium.LayerControl().add_to(m)
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    return m


def summary_dict(model: GiroRedCaptacion) -> dict:
    return {
        "días": model.t,
        "escenario": model.p.scenario_id,
        "kg_recolectados": round(model.kg_recolectados, 1),
        "kg_despachados_R": round(model.kg_despachados_r, 1),
        "kg_tickets_V": round(model.kg_tickets_v, 1),
        "kg_conciliados": round(model.kg_conciliados, 1),
        "avance_meta_pct": round(model.avance_meta_pct, 2),
        "kg_merma": round(model.kg_merma, 1),
        "desbordes_bateas": model.desbordes,
        "retiros_bateas": model.retiros,
        "compras_recicladores": round(model.compras, 1),
        "kg_no_vistos_por_meta": round(
            max(0.0, model.kg_tickets_v - model.kg_conciliados), 1
        ),
        "meta_kg": model.p.meta_anual_kg,
        "ruteo": model.routing_status,
        "n_manzanas": len(model.manzanas),
        "hogares_censo_manzanas": sum(m["n_hog"] for m in model.manzanas),
        "personas_censo_manzanas": sum(m["n_per"] for m in model.manzanas),
    }


def run_simulation(
    params: Params,
    steps: Optional[int] = None,
    scenario_meta: Optional[Dict[str, Any]] = None,
) -> GiroRedCaptacion:
    model = GiroRedCaptacion(params, scenario_meta=scenario_meta)
    model.run(steps=steps)
    return model


def save_figures(model: GiroRedCaptacion, out_dir: Path) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []

    fig = make_map_figure(model)
    p1 = out_dir / "piloto-mapa-final.png"
    fig.savefig(p1, dpi=140)
    plt.close(fig)
    paths.append(p1)

    fig = make_series_figure(model)
    p2 = out_dir / "piloto-series-meta.png"
    fig.savefig(p2, dpi=140)
    plt.close(fig)
    paths.append(p2)

    mid = GiroRedCaptacion(replace(model.p), scenario_meta=model.scenario_meta)
    mid.run(steps=max(1, model.p.horizonte_dias // 2))
    fig = make_map_figure(mid)
    p3 = out_dir / "piloto-mapa-mitad.png"
    fig.savefig(p3, dpi=140)
    plt.close(fig)
    paths.append(p3)

    return paths


def write_summary(model: GiroRedCaptacion, out_dir: Path) -> Path:
    path = out_dir / "piloto-resumen.txt"
    s = summary_dict(model)
    lines = [f"{k}={v}" for k, v in s.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Piloto ABM red GIRO")
    ap.add_argument("--out", type=Path, default=DOCS_DIR)
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--umbral", type=float, default=None)
    ap.add_argument(
        "--scenario",
        type=str,
        default="abstracto",
        help="abstracto | penalolen_demo | penalolen_manzanas",
    )
    args = ap.parse_args()

    p, meta = load_scenario(args.scenario)
    if args.seed is not None:
        p.seed = args.seed
    if args.umbral is not None:
        p.umbral_retiro = args.umbral
    if args.steps is not None:
        p.horizonte_dias = args.steps

    model = run_simulation(p, scenario_meta=meta)
    paths = save_figures(model, args.out)
    summary = write_summary(model, args.out)
    csv_path = write_hist_csv(model, args.out / "piloto-series.csv")

    print("OK piloto ABM GIRO")
    print(f"  escenario: {p.scenario_id} ({meta.get('nombre')})")
    print(f"  ruteo: {model.routing_status}")
    print(f"  avance meta: {model.avance_meta_pct:.1f}%")
    print(f"  conciliados: {model.kg_conciliados:.0f} / meta {p.meta_anual_kg:.0f} kg")
    print(
        f"  tickets V:   {model.kg_tickets_v:.0f}  "
        f"(brecha info: {model.kg_tickets_v - model.kg_conciliados:.0f})"
    )
    print(f"  desbordes:   {model.desbordes}  retiros: {model.retiros}")
    print(f"  agentes:     {len(agents_table(model))} filas")
    print(f"  resumen: {summary}")
    print(f"  csv: {csv_path}")
    for path in paths:
        print(f"  figura: {path}")


if __name__ == "__main__":
    main()
