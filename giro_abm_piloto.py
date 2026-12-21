#!/usr/bin/env python3
"""
Piloto ABM — Red de captación GIRO (Ley REP)
Espejo ejecutable del modelo NetLogo + escenario Peñalolén (TRL~2).

Uso:
  python3 giro_abm_piloto.py --scenario penalolen_demo --seed 7
  python3 giro_abm_piloto.py --scenario penalolen_manzanas --seed 7
  python3 giro_abm_piloto.py --scenario penalolen_manzanas --ruteo optimizado --seed 7
  python3 giro_abm_piloto.py --out /ruta/dir --steps 120
  python3 giro_abm_piloto.py --modelo v3 --scenario penalolen_manzanas --seed 7 --steps 120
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
    # Ruteo: heuristico (camino más corto diario) | optimizado (OR-Tools VRP)
    routing_mode: str = "heuristico"
    vrp_max_paradas: int = 8
    vrp_jornada_min: float = 420.0
    vrp_servicio_hogar_min: float = 6.0
    vrp_servicio_batea_min: float = 12.0
    vrp_velocidad_kmh: float = 22.0
    vrp_max_hogares: int = 28
    vrp_time_limit_ms: int = 80
    # Interruptor de modelo. v1 es el default y no lee parámetros de v2.
    modelo: str = "v1"
    v2: Optional[Dict[str, Any]] = None
    # Prioridad suave de la meta en el VRP. auto = regla actual (solo si hay atraso).
    # siempre / nunca son variantes de esa misma prioridad, usadas por la comparación v3.
    prioridad_meta_vrp: str = "auto"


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
    tour_stop_ids: List[str] = field(default_factory=list)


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
        if raw.get("routing_mode"):
            p.routing_mode = str(raw["routing_mode"])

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


def _edge_speed_kmh(data: Dict[str, Any], default_kmh: float) -> float:
    raw = data.get("maxspeed")
    if isinstance(raw, (list, tuple)) and raw:
        raw = raw[0]
    if raw in (None, ""):
        return default_kmh
    text = str(raw).lower().replace("km/h", "").replace("kph", "").strip()
    token = text.split()[0] if text else ""
    try:
        val = float(token)
    except ValueError:
        return default_kmh
    if "mph" in str(raw).lower():
        val *= 1.60934
    return max(8.0, val)


def _annotate_travel_time(G, default_kmh: float) -> None:
    """Añade travel_s a cada arista a partir de length y maxspeed OSM."""
    for _u, _v, _k, data in G.edges(keys=True, data=True):
        length = float(data.get("length") or 1.0)
        data["length"] = length
        speed = _edge_speed_kmh(data, default_kmh)
        data["travel_s"] = length / (speed / 3.6)


class RoadRouter:
    """Rutas más cortas sobre la red vial OSM (peso = length en metros)."""

    def __init__(self, G, default_kmh: float = 22.0):
        import networkx as nx

        self.nx = nx
        self.G = G
        self.default_kmh = float(default_kmh)
        _annotate_travel_time(self.G, self.default_kmh)
        self.UG = self.G.to_undirected()
        _annotate_travel_time(self.UG, self.default_kmh)
        self._nodes = [
            (n, float(d["x"]), float(d["y"]))
            for n, d in G.nodes(data=True)
            if "x" in d and "y" in d
        ]
        self._xy = (
            np.array([[x, y] for _n, x, y in self._nodes], dtype=float)
            if self._nodes
            else np.zeros((0, 2))
        )
        self._node_ids = [n for n, _x, _y in self._nodes]
        self._nearest_cache: Dict[Tuple[float, float], Any] = {}
        self._len_from: Dict[Any, Dict[Any, float]] = {}
        self._time_from: Dict[Any, Dict[Any, float]] = {}
        self._path_from: Dict[Any, Dict[Any, List[Any]]] = {}
        self._ulen_from: Dict[Any, Dict[Any, float]] = {}
        self._utime_from: Dict[Any, Dict[Any, float]] = {}
        self._upath_from: Dict[Any, Dict[Any, List[Any]]] = {}

    def nearest_node(self, lon: float, lat: float):
        key = (round(float(lon), 6), round(float(lat), 6))
        cached = self._nearest_cache.get(key)
        if cached is not None:
            return cached
        if not self._node_ids:
            return None
        d = (self._xy[:, 0] - lon) ** 2 + (self._xy[:, 1] - lat) ** 2
        best = self._node_ids[int(np.argmin(d))]
        self._nearest_cache[key] = best
        return best

    def node_xy(self, n) -> Tuple[float, float]:
        d = self.G.nodes[n]
        return float(d["x"]), float(d["y"])

    def _ensure_from(self, n) -> None:
        if n in self._len_from:
            return
        try:
            lengths, paths = self.nx.single_source_dijkstra(self.G, n, weight="length")
            times, _ = self.nx.single_source_dijkstra(self.G, n, weight="travel_s")
        except (self.nx.NodeNotFound, self.nx.NetworkXError):
            lengths, paths, times = {}, {}, {}
        self._len_from[n] = {k: float(v) for k, v in lengths.items()}
        self._time_from[n] = {k: float(v) for k, v in times.items()}
        self._path_from[n] = paths

    def _ensure_undirected_from(self, n) -> None:
        if n in self._ulen_from:
            return
        try:
            ulen, upath = self.nx.single_source_dijkstra(self.UG, n, weight="length")
            utime, _ = self.nx.single_source_dijkstra(self.UG, n, weight="travel_s")
        except (self.nx.NodeNotFound, self.nx.NetworkXError):
            ulen, upath, utime = {}, {}, {}
        self._ulen_from[n] = {k: float(v) for k, v in ulen.items()}
        self._utime_from[n] = {k: float(v) for k, v in utime.items()}
        self._upath_from[n] = upath

    def _pair_cost(self, n1, n2, kind: str) -> Optional[float]:
        self._ensure_from(n1)
        table = self._len_from if kind == "length" else self._time_from
        val = table.get(n1, {}).get(n2)
        if val is not None:
            return float(val)
        self._ensure_undirected_from(n1)
        utable = self._ulen_from if kind == "length" else self._utime_from
        val = utable.get(n1, {}).get(n2)
        return None if val is None else float(val)

    def shortest_length_m(self, lon1: float, lat1: float, lon2: float, lat2: float) -> float:
        n1 = self.nearest_node(lon1, lat1)
        n2 = self.nearest_node(lon2, lat2)
        fallback = haversine_m(lon1, lat1, lon2, lat2)
        if n1 is None or n2 is None:
            return fallback
        if n1 == n2:
            return fallback
        dist = self._pair_cost(n1, n2, "length")
        if dist is None:
            return fallback * 1.35
        return float(dist) + haversine_m(lon1, lat1, *self.node_xy(n1)) + haversine_m(
            lon2, lat2, *self.node_xy(n2)
        )

    def shortest_time_s(self, lon1: float, lat1: float, lon2: float, lat2: float) -> float:
        n1 = self.nearest_node(lon1, lat1)
        n2 = self.nearest_node(lon2, lat2)
        fallback = haversine_m(lon1, lat1, lon2, lat2) / (self.default_kmh / 3.6)
        if n1 is None or n2 is None:
            return fallback
        if n1 == n2:
            return fallback
        t = self._pair_cost(n1, n2, "time")
        if t is None:
            return fallback * 1.35
        return float(t)

    def path_nodes(self, n1, n2) -> List[Any]:
        if n1 is None or n2 is None:
            return []
        if n1 == n2:
            return [n1]
        self._ensure_from(n1)
        nodes = self._path_from.get(n1, {}).get(n2)
        if nodes:
            return list(nodes)
        self._ensure_undirected_from(n1)
        nodes = self._upath_from.get(n1, {}).get(n2)
        if nodes:
            return list(nodes)
        return [n1, n2]

    def path_coords(
        self, lon1: float, lat1: float, lon2: float, lat2: float
    ) -> List[Tuple[float, float]]:
        n1 = self.nearest_node(lon1, lat1)
        n2 = self.nearest_node(lon2, lat2)
        coords: List[Tuple[float, float]] = [(lon1, lat1)]
        if n1 is None or n2 is None:
            coords.append((lon2, lat2))
            return coords
        for n in self.path_nodes(n1, n2):
            coords.append(self.node_xy(n))
        coords.append((lon2, lat2))
        cleaned: List[Tuple[float, float]] = []
        for pt in coords:
            if not cleaned or haversine_m(cleaned[-1][0], cleaned[-1][1], pt[0], pt[1]) > 1.0:
                cleaned.append(pt)
        return cleaned if len(cleaned) >= 2 else [(lon1, lat1), (lon2, lat2)]


def ortools_available() -> bool:
    try:
        from ortools.constraint_solver import pywrapcp  # noqa: F401

        return True
    except Exception:
        return False


def _concat_paths(parts: List[List[Tuple[float, float]]]) -> List[Tuple[float, float]]:
    out: List[Tuple[float, float]] = []
    for part in parts:
        for pt in part:
            if not out or haversine_m(out[-1][0], out[-1][1], pt[0], pt[1]) > 1.0:
                out.append(pt)
    return out


def solve_daily_vrp(
    dist_m: List[List[int]],
    time_s: List[List[int]],
    demands: List[int],
    service_s: List[int],
    starts: List[int],
    ends: List[int],
    vehicle_caps: List[int],
    max_stops: int,
    jornada_s: int,
    drop_penalties: List[int],
    stop_nodes: List[int],
    time_limit_ms: int,
) -> Optional[List[List[int]]]:
    """VRP diario OR-Tools: capacidad, jornada, tope de paradas y paradas opcionales."""
    try:
        from ortools.constraint_solver import pywrapcp, routing_enums_pb2
    except Exception:
        return None

    n_nodes = len(dist_m)
    n_veh = len(starts)
    if n_nodes == 0 or n_veh == 0:
        return [[] for _ in starts]

    manager = pywrapcp.RoutingIndexManager(n_nodes, n_veh, starts, ends)
    routing = pywrapcp.RoutingModel(manager)

    def dist_cb(from_index, to_index):
        a = manager.IndexToNode(from_index)
        b = manager.IndexToNode(to_index)
        return int(dist_m[a][b])

    def time_cb(from_index, to_index):
        a = manager.IndexToNode(from_index)
        b = manager.IndexToNode(to_index)
        return int(time_s[a][b]) + int(service_s[a])

    def demand_cb(from_index):
        return int(demands[manager.IndexToNode(from_index)])

    def stop_cb(from_index):
        node = manager.IndexToNode(from_index)
        return 1 if node in stop_set else 0

    stop_set = set(stop_nodes)
    dist_idx = routing.RegisterTransitCallback(dist_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(dist_idx)
    time_idx = routing.RegisterTransitCallback(time_cb)
    routing.AddDimension(time_idx, 0, max(60, int(jornada_s)), True, "Time")
    demand_idx = routing.RegisterUnaryTransitCallback(demand_cb)
    routing.AddDimensionWithVehicleCapacity(
        demand_idx, 0, [max(1, int(c)) for c in vehicle_caps], True, "Capacity"
    )
    stop_idx = routing.RegisterUnaryTransitCallback(stop_cb)
    routing.AddDimension(stop_idx, 0, max(1, int(max_stops)), True, "Stops")

    for node, penalty in zip(stop_nodes, drop_penalties):
        routing.AddDisjunction([manager.NodeToIndex(int(node))], max(1, int(penalty)))

    search = pywrapcp.DefaultRoutingSearchParameters()
    search.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    search.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search.time_limit.FromMilliseconds(max(20, int(time_limit_ms)))
    solution = routing.SolveWithParameters(search)
    if solution is None:
        return None

    routes: List[List[int]] = []
    for veh in range(n_veh):
        idx = routing.Start(veh)
        stops_on_route: List[int] = []
        while not routing.IsEnd(idx):
            node = manager.IndexToNode(idx)
            if node in stop_set:
                stops_on_route.append(node)
            idx = solution.Value(routing.NextVar(idx))
        routes.append(stops_on_route)
    return routes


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
            "trayectoria_meta": [],
            "brecha_meta": [],
            "paradas_no_servidas": [],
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
                self.router = RoadRouter(G, default_kmh=p.vrp_velocidad_kmh)

        self.rolled_stops: Dict[str, int] = {}
        self.paradas_no_servidas = 0
        self.paradas_servidas = 0
        self.last_vrp: Dict[str, Any] = {}
        self.meta_lag = False

        self._init_agents()
        if self.router is not None:
            for g in self.gestores:
                n = self.router.nearest_node(g.x, g.y)
                if n is not None:
                    g.x, g.y = self.router.node_xy(n)
            if self._wants_optimized():
                self._precompute_site_paths()
                for g in self.gestores:
                    n = self.router.nearest_node(g.x, g.y)
                    if n is not None:
                        self.router._ensure_from(n)
                if ortools_available():
                    self.routing_status = f"OR-Tools VRP · {self.routing_status}"
                else:
                    self.routing_status = (
                        f"optimizado pedido, falta ortools; heurístico · {self.routing_status}"
                    )
                    self.p.routing_mode = "heuristico"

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

    def _wants_optimized(self) -> bool:
        return (
            str(self.p.routing_mode).lower() in ("optimizado", "ortools", "vrp")
            and self.p.scenario_id == "penalolen_manzanas"
        )

    def _use_optimized(self) -> bool:
        return self._wants_optimized() and self.router is not None and ortools_available()

    def _precompute_site_paths(self) -> None:
        if self.router is None:
            return
        pts = [(h.x, h.y) for h in self.hogares]
        pts += [(b.x, b.y) for b in self.bateas]
        pts.append((self.punto_limpio.x, self.punto_limpio.y))
        pts.append((self.pretratamiento.x, self.pretratamiento.y))
        for lon, lat in pts:
            n = self.router.nearest_node(lon, lat)
            if n is not None:
                self.router._ensure_from(n)

    def trayectoria_meta_kg(self, t: Optional[int] = None) -> float:
        day = self.t if t is None else t
        horizonte = max(1, int(self.p.horizonte_dias))
        return float(self.p.meta_anual_kg) * min(1.0, float(day + 1) / float(horizonte))

    def brecha_meta_kg(self, t: Optional[int] = None) -> float:
        return self.trayectoria_meta_kg(t) - float(self.kg_conciliados)

    def _prioridad_meta_activa(self) -> bool:
        """Atraso de meta del VRP. auto conserva la regla ya implementada."""
        modo = str(getattr(self.p, "prioridad_meta_vrp", "auto") or "auto").strip().lower()
        if modo in ("siempre", "always", "on"):
            return True
        if modo in ("nunca", "never", "off"):
            return False
        return self.brecha_meta_kg() > 0.02 * max(1.0, self.trayectoria_meta_kg())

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
        if self._use_optimized():
            self._gestores_recolectan_vrp()
        elif self.router is None:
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
                    self._v2_after_pickup_hogar(g, obj, toma)

            if g.carga_kg >= p.capacidad_camion * 0.6:
                if self.rng.random() < 0.5:
                    pl_dest = self._v2_punto_descarga(g)
                    dest_x, dest_y = pl_dest.x, pl_dest.y
                    dest = "pl"
                else:
                    pl_dest = self.punto_limpio
                    dest_x, dest_y = self.pretratamiento.x, self.pretratamiento.y
                    dest = "pt"
                self._move_toward(g, dest_x, dest_y, p.move_speed_unload)
                if math.hypot(dest_x - g.x, dest_y - g.y) < p.proximity_unload:
                    if dest == "pl":
                        pl_dest.stock_kg += g.carga_kg
                    else:
                        self.pretratamiento.stock_patio_kg += g.carga_kg
                    self._v2_after_unload(g, dest)
                    g.carga_kg = 0.0

    def _gestores_recolectan_red(self) -> None:
        """Peñalolén: gestores recorren la red vial hacia hogares, bateas, PL o PT."""
        p = self.p
        claimed_bateas = set()
        for g in self.gestores:
            space = p.capacidad_camion - g.carga_kg

            if g.carga_kg >= p.capacidad_camion * 0.6:
                if self.rng.random() < 0.5:
                    pl_dest = self._v2_punto_descarga(g)
                    dest_x, dest_y = pl_dest.x, pl_dest.y
                    dest = "pl"
                    dest_id, dest_label = pl_dest.agent_id, "punto limpio"
                else:
                    pl_dest = self.punto_limpio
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
                        pl_dest.stock_kg += g.carga_kg
                    else:
                        self.pretratamiento.stock_patio_kg += g.carga_kg
                    self._v2_after_unload(g, dest)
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
                        self._v2_after_pickup_batea(g, b, toma)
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
                    self._v2_after_pickup_hogar(g, obj, toma)
                    g.route_dest_id = ""

    def _stop_demand_kg(self, kind: str, agent_id: str) -> float:
        if kind == "batea":
            b = next(bb for bb in self.bateas if bb.agent_id == agent_id)
            return (b.nivel_pct / 100.0) * b.capacidad_kg
        h = next(hh for hh in self.hogares if hh.agent_id == agent_id)
        return float(h.kg_pendiente)

    def _daily_candidate_stops(self) -> List[Dict[str, Any]]:
        """Paradas del día: bateas sobre umbral + muestra de hogares. Omite bateas bajo umbral."""
        p = self.p
        lag = self._prioridad_meta_activa()
        self.meta_lag = lag
        stops: List[Dict[str, Any]] = []
        for b in self.bateas:
            if b.nivel_pct < p.umbral_retiro:
                continue
            kg = (b.nivel_pct / 100.0) * b.capacidad_kg
            rolled = int(self.rolled_stops.get(b.agent_id, 0))
            fill = b.nivel_pct / 100.0
            prio = 40.0 + 0.9 * b.nivel_pct + 8.0 * rolled
            if lag:
                prio *= 1.0 + fill
            stops.append(
                {
                    "id": b.agent_id,
                    "kind": "batea",
                    "x": b.x,
                    "y": b.y,
                    "kg": kg,
                    "n_hog": 0,
                    "priority": prio,
                    "service_min": p.vrp_servicio_batea_min,
                    "rolled": rolled,
                }
            )

        hogares = [h for h in self.hogares if h.kg_pendiente > 2.0]
        rolled_h = [h for h in hogares if h.agent_id in self.rolled_stops]
        rest_h = [h for h in hogares if h.agent_id not in self.rolled_stops]
        if lag:
            rest_h.sort(key=lambda h: (h.n_hog_manzana, h.kg_pendiente), reverse=True)
        else:
            rest_h.sort(key=lambda h: h.kg_pendiente, reverse=True)
        chosen_h = rolled_h + rest_h
        cap_h = max(0, int(p.vrp_max_hogares))
        for h in chosen_h[:cap_h]:
            rolled = int(self.rolled_stops.get(h.agent_id, 0))
            prio = 12.0 + 1.4 * h.kg_pendiente + 0.15 * float(h.n_hog_manzana) + 6.0 * rolled
            if lag:
                dens = float(h.n_hog_manzana) / max(1.0, self.median_n_hog)
                prio *= 1.0 + min(2.5, dens)
            stops.append(
                {
                    "id": h.agent_id,
                    "kind": "hogar",
                    "x": h.x,
                    "y": h.y,
                    "kg": float(h.kg_pendiente),
                    "n_hog": int(h.n_hog_manzana),
                    "priority": prio,
                    "service_min": p.vrp_servicio_hogar_min,
                    "rolled": rolled,
                }
            )
        return stops

    def _choose_deposit(self, g: Gestor) -> Tuple[Any, str, str]:
        pl, pt = self._v2_punto_descarga(g), self.pretratamiento
        if self.router is None:
            d_pl = (pl.x - g.x) ** 2 + (pl.y - g.y) ** 2
            d_pt = (pt.x - g.x) ** 2 + (pt.y - g.y) ** 2
        else:
            d_pl = self.router.shortest_length_m(g.x, g.y, pl.x, pl.y)
            d_pt = self.router.shortest_length_m(g.x, g.y, pt.x, pt.y)
        if d_pl <= d_pt:
            return pl, "pl", "punto limpio"
        return pt, "pt", "pretratamiento"

    def _matrix_for_points(
        self, points: List[Tuple[float, float]]
    ) -> Tuple[List[List[int]], List[List[int]]]:
        n = len(points)
        dist = [[0] * n for _ in range(n)]
        times = [[0] * n for _ in range(n)]
        router = self.router
        for i in range(n):
            for j in range(n):
                if i == j:
                    continue
                if router is None:
                    meters = haversine_m(points[i][0], points[i][1], points[j][0], points[j][1])
                    secs = meters / (self.p.vrp_velocidad_kmh / 3.6)
                else:
                    meters = router.shortest_length_m(
                        points[i][0], points[i][1], points[j][0], points[j][1]
                    )
                    secs = router.shortest_time_s(
                        points[i][0], points[i][1], points[j][0], points[j][1]
                    )
                dist[i][j] = max(1, int(round(meters)))
                times[i][j] = max(1, int(round(secs)))
        return dist, times

    def _greedy_assign_stops(
        self, stops: List[Dict[str, Any]], deposits: List[Any]
    ) -> List[List[int]]:
        """Respaldo si OR-Tools no encuentra solución: asigna por cercanía y capacidad."""
        remaining = set(range(len(stops)))
        routes: List[List[int]] = []
        p = self.p
        jornada_s = p.vrp_jornada_min * 60.0
        for g, depot in zip(self.gestores, deposits):
            load = 0.0
            used_s = 0.0
            x, y = g.x, g.y
            route: List[int] = []
            while remaining and len(route) < p.vrp_max_paradas:
                best = None
                best_d = float("inf")
                for i in remaining:
                    st = stops[i]
                    if load + min(st["kg"], p.capacidad_camion) > p.capacidad_camion + 1e-6:
                        continue
                    if self.router is None:
                        d = haversine_m(x, y, st["x"], st["y"])
                        t = d / (p.vrp_velocidad_kmh / 3.6)
                    else:
                        d = self.router.shortest_length_m(x, y, st["x"], st["y"])
                        t = self.router.shortest_time_s(x, y, st["x"], st["y"])
                    if used_s + t + st["service_min"] * 60.0 > jornada_s:
                        continue
                    score = d / max(1.0, st["priority"])
                    if score < best_d:
                        best_d = score
                        best = (i, d, t)
                if best is None:
                    break
                i, _d, t = best
                st = stops[i]
                route.append(i)
                remaining.remove(i)
                load += min(st["kg"], max(0.0, p.capacidad_camion - load))
                used_s += t + st["service_min"] * 60.0
                x, y = st["x"], st["y"]
            routes.append(route)
            _ = depot
        return routes

    def _apply_stop(self, g: Gestor, stop: Dict[str, Any]) -> float:
        space = max(0.0, self.p.capacidad_camion - g.carga_kg)
        if space <= 0:
            return 0.0
        if stop["kind"] == "batea":
            b = next(bb for bb in self.bateas if bb.agent_id == stop["id"])
            kg = (b.nivel_pct / 100.0) * b.capacidad_kg
            toma = min(kg, space)
            if toma > 0 and kg > 0:
                frac = toma / kg
                b.nivel_pct = max(0.0, b.nivel_pct * (1.0 - frac))
                g.carga_kg += toma
                self.kg_recolectados += toma
                self.retiros += 1
                self._v2_after_pickup_batea(g, b, toma)
            return toma
        h = next(hh for hh in self.hogares if hh.agent_id == stop["id"])
        toma = min(h.kg_pendiente, space)
        h.kg_pendiente -= toma
        g.carga_kg += toma
        self.kg_recolectados += toma
        self._v2_after_pickup_hogar(g, h, toma)
        return toma

    def _deposit_carga(self, g: Gestor, dest_kind: str) -> None:
        if g.carga_kg <= 0:
            return
        if dest_kind == "pl":
            self._v2_punto_descarga(g).stock_kg += g.carga_kg
        else:
            self.pretratamiento.stock_patio_kg += g.carga_kg
        self._v2_after_unload(g, dest_kind)
        g.carga_kg = 0.0

    def _tour_geometry(
        self, origin: Tuple[float, float], waypoints: List[Tuple[float, float]]
    ) -> List[Tuple[float, float]]:
        pts = [origin] + waypoints
        parts: List[List[Tuple[float, float]]] = []
        for a, b in zip(pts, pts[1:]):
            if self.router is None:
                parts.append([a, b])
            else:
                parts.append(self.router.path_coords(a[0], a[1], b[0], b[1]))
        return _concat_paths(parts) if parts else [origin]

    def _gestores_recolectan_vrp(self) -> None:
        """Un VRP diario: un vehículo por gestor, depósito PL1 o PT1, paradas no servidas ruedan."""
        p = self.p
        stops = self._daily_candidate_stops()
        deposits = []
        for g in self.gestores:
            depot, kind, label = self._choose_deposit(g)
            deposits.append((depot, kind, label))

        assigned: List[List[int]] = [[] for _ in self.gestores]
        solver_ok = False
        if stops:
            points: List[Tuple[float, float]] = [(g.x, g.y) for g in self.gestores]
            points += [(s["x"], s["y"]) for s in stops]
            pl_idx = len(points)
            points.append((self.punto_limpio.x, self.punto_limpio.y))
            pt_idx = len(points)
            points.append((self.pretratamiento.x, self.pretratamiento.y))
            pl2 = getattr(self, "punto_limpio_2", None)
            pl2_idx = None
            if pl2 is not None:
                pl2_idx = len(points)
                points.append((pl2.x, pl2.y))
            dist_m, time_s = self._matrix_for_points(points)
            n_veh = len(self.gestores)
            demands = [0] * len(points)
            service = [0] * len(points)
            stop_nodes = []
            penalties = []
            for i, st in enumerate(stops):
                node = n_veh + i
                stop_nodes.append(node)
                demands[node] = max(1, int(round(min(st["kg"], p.capacidad_camion))))
                service[node] = max(30, int(round(st["service_min"] * 60.0)))
                penalties.append(max(50, int(round(st["priority"] * 800.0))))
            starts = list(range(n_veh))
            ends = []
            for dep in deposits:
                if dep[1] != "pl":
                    ends.append(pt_idx)
                elif pl2 is not None and dep[0] is pl2 and pl2_idx is not None:
                    ends.append(pl2_idx)
                else:
                    ends.append(pl_idx)
            caps = [
                max(1, int(round(p.capacidad_camion - g.carga_kg))) for g in self.gestores
            ]
            routes = solve_daily_vrp(
                dist_m=dist_m,
                time_s=time_s,
                demands=demands,
                service_s=service,
                starts=starts,
                ends=ends,
                vehicle_caps=caps,
                max_stops=p.vrp_max_paradas,
                jornada_s=int(round(p.vrp_jornada_min * 60.0)),
                drop_penalties=penalties,
                stop_nodes=stop_nodes,
                time_limit_ms=p.vrp_time_limit_ms,
            )
            if routes is not None:
                solver_ok = True
                for v, nodes in enumerate(routes):
                    assigned[v] = [n - n_veh for n in nodes]
            else:
                assigned = self._greedy_assign_stops(stops, [d[0] for d in deposits])

        served_ids = set()
        for v, g in enumerate(self.gestores):
            depot, kind, label = deposits[v]
            origin = (g.x, g.y)
            g.origin_xy = origin
            g.origin_label = "inicio" if self.t == 0 else (g.dest_label or "inicio")
            waypoints: List[Tuple[float, float]] = []
            stop_ids: List[str] = []
            for idx in assigned[v]:
                if idx < 0 or idx >= len(stops):
                    continue
                st = stops[idx]
                self._apply_stop(g, st)
                served_ids.add(st["id"])
                waypoints.append((st["x"], st["y"]))
                stop_ids.append(st["id"])
            if g.carga_kg > 0 or stop_ids:
                waypoints.append((depot.x, depot.y))
                stop_ids.append(depot.agent_id)
                path = self._tour_geometry(origin, waypoints)
                g.planned_route = path
                g.route_xy = list(path)
                g.x, g.y = depot.x, depot.y
                self._deposit_carga(g, kind)
                g.route_dest_id = depot.agent_id
                g.dest_label = label
            else:
                g.planned_route = [origin]
                g.route_xy = [origin]
                g.route_dest_id = ""
                g.dest_label = ""
            g.tour_stop_ids = stop_ids
            if self.router is not None:
                n = self.router.nearest_node(g.x, g.y)
                if n is not None:
                    g.x, g.y = self.router.node_xy(n)

        unserved = [s["id"] for s in stops if s["id"] not in served_ids]
        new_rolled: Dict[str, int] = {}
        for sid in unserved:
            new_rolled[sid] = int(self.rolled_stops.get(sid, 0)) + 1
        # Hogares con pendiente que no entraron a la muestra también ruedan como backlog suave
        sampled = {s["id"] for s in stops}
        for h in self.hogares:
            if h.kg_pendiente > 2.0 and h.agent_id not in sampled:
                new_rolled[h.agent_id] = int(self.rolled_stops.get(h.agent_id, 0)) + 1
        self.rolled_stops = new_rolled
        self.paradas_no_servidas = len(unserved)
        self.paradas_servidas = len(served_ids)
        self.last_vrp = {
            "solver": "ortools" if solver_ok else ("greedy" if stops else "vacio"),
            "candidatas": len(stops),
            "servidas": self.paradas_servidas,
            "no_servidas": self.paradas_no_servidas,
            "meta_lag": self.meta_lag,
            "brecha_meta_kg": round(self.brecha_meta_kg(), 1),
        }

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
                    self._v2_after_entrega(h, entrega, "batea", b)
                else:
                    dest_pl = self._v2_destino_entrega_pl(h)
                    dest_pl.stock_kg += entrega
                    self._v2_after_entrega(h, entrega, "pl", dest_pl)

    def _recicladores_venden(self) -> None:
        for rec in self.recicladores:
            rec.kg_stock += self.rng.uniform(0, 8)
            if rec.kg_stock > 15 and self.rng.random() < 0.4:
                venta = min(rec.kg_stock, 10 + self.rng.uniform(0, 20))
                rec.kg_stock -= venta
                self.compras += venta
                self.pretratamiento.stock_patio_kg += venta
                self.kg_recolectados += venta
                self._v2_after_venta_reciclador(rec, venta)

    def _bateas_se_llenan(self) -> None:
        for b in self.bateas:
            antes = b.nivel_pct
            b.nivel_pct = min(
                110.0,
                b.nivel_pct + b.tasa_llenado * (0.8 + self.rng.random() * 0.4),
            )
            self._v2_after_llenado_batea(b, antes)
            if b.nivel_pct > 100:
                self.desbordes += 1
                b.nivel_pct = 100.0

    def _nivel_a_ojo(self, b: Batea) -> float:
        return max(0.0, min(100.0, b.nivel_pct + self.rng.uniform(-15, 15)))

    def _retirar_bateas(self) -> None:
        # Respaldo: si un gestor no alcanzó una batea sobre umbral, retiro “de patio”
        # (el escenario abstracto sigue usando solo esta regla).
        # En modo optimizado las bateas no servidas ruedan al día siguiente.
        if self._use_optimized():
            return
        for b in self.bateas:
            if self._nivel_a_ojo(b) >= self.p.umbral_retiro:
                kg = (b.nivel_pct / 100.0) * b.capacidad_kg
                b.nivel_pct = 0.0
                self.retiros += 1
                self.pretratamiento.stock_patio_kg += kg
                self.kg_recolectados += kg
                self._v2_after_retiro_patio(b, kg)

    def _punto_limpio_despacha(self) -> None:
        if self.punto_limpio.stock_kg > 40:
            lote = min(self.punto_limpio.stock_kg, 60.0)
            self.punto_limpio.stock_kg -= lote
            self.pretratamiento.stock_patio_kg += lote
            self._v2_after_despacho_pl(self.punto_limpio, lote)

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
        self._v2_after_despacho_r(despacho, merma)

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

    def _v2_after_pickup_hogar(self, g: Gestor, h: Hogar, toma: float) -> None:
        return

    def _v2_after_pickup_batea(self, g: Gestor, b: Batea, toma: float) -> None:
        return

    def _v2_after_unload(self, g: Gestor, dest: str) -> None:
        return

    def _v2_destino_entrega_pl(self, h: Hogar) -> PuntoLimpio:
        return self.punto_limpio

    def _v2_punto_descarga(self, g: Gestor) -> PuntoLimpio:
        return self.punto_limpio

    def _v2_after_entrega(self, h: Hogar, entrega: float, dest: str, site: Any) -> None:
        return

    def _v2_after_venta_reciclador(self, rec: Reciclador, venta: float) -> None:
        return

    def _v2_after_llenado_batea(self, b: Batea, nivel_antes: float) -> None:
        return

    def _v2_after_retiro_patio(self, b: Batea, kg: float) -> None:
        return

    def _v2_after_despacho_pl(self, pl: PuntoLimpio, lote: float) -> None:
        return

    def _v2_after_despacho_r(self, despacho: float, merma: float) -> None:
        return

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
        traj = self.trayectoria_meta_kg()
        self.hist["trayectoria_meta"].append(traj)
        self.hist["brecha_meta"].append(traj - self.kg_conciliados)
        self.hist["paradas_no_servidas"].append(self.paradas_no_servidas)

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
    pl2 = getattr(model, "punto_limpio_2", None)
    if pl2 is not None:
        rows.append(row(pl2.agent_id, "punto_limpio", pl2.x, pl2.y, f"{pl2.stock_kg:.1f} kg"))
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
    pl2 = getattr(model, "punto_limpio_2", None)
    if pl2 is not None:
        ax.add_patch(
            Rectangle(
                (pl2.x - s, pl2.y - s),
                2 * s,
                2 * s,
                facecolor="#1abc9c",
                edgecolor="#0e6655",
                zorder=3,
            )
        )
        ax.text(
            pl2.x,
            pl2.y - (0.0025 if geo else 1.6),
            f"{pl2.agent_id} {pl2.stock_kg:.0f}kg",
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
        *(
            [Patch(facecolor="#1abc9c", edgecolor="#0e6655", label="IRA ilustrativa PL2")]
            if getattr(model, "punto_limpio_2", None) is not None
            else []
        ),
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
    if g.tour_stop_ids:
        seq = " → ".join(g.tour_stop_ids[:6])
        if len(g.tour_stop_ids) > 6:
            seq += " → …"
        return f"{g.agent_id}: {seq}"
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
    if model.hist.get("trayectoria_meta"):
        axes[0].plot(
            t,
            model.hist["trayectoria_meta"],
            label="Trayectoria meta",
            color="#e74c3c",
            linestyle=":",
        )
    axes[0].set_ylabel("kg acumulados")
    axes[0].set_title("Cadena de medición: recolección → R → V → meta conciliada")
    axes[0].legend(loc="upper left", fontsize=8)
    axes[0].grid(True, alpha=0.3)

    axes[1].plot(t, model.hist["nivel_bateas"], label="Nivel medio bateas %", color="#e67e22")
    axes[1].plot(t, model.hist["merma"], label="Merma acum. kg", color="#7f8c8d")
    axes[1].plot(t, model.hist["en_transito"], label="kg aún no vistos por meta", color="#16a085")
    if model.hist.get("brecha_meta"):
        axes[1].plot(t, model.hist["brecha_meta"], label="Brecha meta kg", color="#c0392b")
    if model.hist.get("desbordes"):
        axes[1].plot(t, model.hist["desbordes"], label="Desbordes acum.", color="#8e44ad")
    axes[1].set_xlabel("día")
    axes[1].set_ylabel("valor")
    axes[1].set_title("Bateas, desbordes, merma y brecha hacia la meta")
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
    if model.hist.get("trayectoria_meta"):
        fig1.add_trace(
            go.Scatter(
                x=t,
                y=model.hist["trayectoria_meta"],
                name="Trayectoria meta",
                line=dict(color="#e74c3c", dash="dot"),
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
    if model.hist.get("brecha_meta"):
        fig2.add_trace(go.Scatter(x=t, y=model.hist["brecha_meta"], name="Brecha meta kg", line=dict(color="#c0392b")))
    if model.hist.get("desbordes"):
        fig2.add_trace(go.Scatter(x=t, y=model.hist["desbordes"], name="Desbordes acum.", line=dict(color="#8e44ad")))
    if model.hist.get("paradas_no_servidas"):
        fig2.add_trace(
            go.Scatter(
                x=t,
                y=model.hist["paradas_no_servidas"],
                name="Paradas no servidas",
                line=dict(color="#34495e"),
            )
        )
    fig2.update_layout(
        title="Operación: bateas, desbordes, merma y brecha hacia la meta",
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
    pl2 = getattr(model, "punto_limpio_2", None)
    if pl2 is not None:
        folium.Marker(
            [pl2.y, pl2.x],
            tooltip=f"{pl2.agent_id} IRA ilustrativa",
            popup=f"<b>{pl2.agent_id}</b><br>IRA ilustrativa<br>Stock {pl2.stock_kg:.0f} kg",
            icon=folium.Icon(color="darkgreen", icon="home", prefix="fa"),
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
    out = {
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
        "modo_ruteo": model.p.routing_mode,
        "brecha_meta_kg": round(
            model.hist["brecha_meta"][-1] if model.hist.get("brecha_meta") else 0.0, 1
        ),
        "paradas_no_servidas": model.paradas_no_servidas,
        "vrp": model.last_vrp,
        "n_manzanas": len(model.manzanas),
        "hogares_censo_manzanas": sum(m["n_hog"] for m in model.manzanas),
        "personas_censo_manzanas": sum(m["n_per"] for m in model.manzanas),
    }
    modelo = str(getattr(model.p, "modelo", "v1")).lower()
    if modelo in ("v2", "v3") and hasattr(model, "resumen_v2"):
        out["modelo"] = modelo
        out.update(model.resumen_v2())
    return out


def run_simulation(
    params: Params,
    steps: Optional[int] = None,
    scenario_meta: Optional[Dict[str, Any]] = None,
) -> GiroRedCaptacion:
    modelo = str(getattr(params, "modelo", "v1")).lower()
    # v3 reutiliza las reglas diarias de v2. La comparación de réplicas vive en giro_abm_v3.
    usar_v2 = modelo in ("v2", "v3")
    if usar_v2:
        from giro_abm_v2 import GiroRedCaptacionV2, preparar_params_v2

        preparar_params_v2(params)
        model: GiroRedCaptacion = GiroRedCaptacionV2(params, scenario_meta=scenario_meta)
    else:
        model = GiroRedCaptacion(params, scenario_meta=scenario_meta)
    model.run(steps=steps)
    if usar_v2:
        from giro_abm_v2 import completar_contrafactual_ira

        completar_contrafactual_ira(model, steps=steps)
    if modelo == "v3":
        params.modelo = "v3"
        model.p.modelo = "v3"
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
    ap.add_argument(
        "--ruteo",
        type=str,
        default=None,
        help="heuristico | optimizado (solo penalolen_manzanas)",
    )
    ap.add_argument(
        "--modelo",
        type=str,
        default="v1",
        help="v1 | v2 | v3 (v1 por defecto; v2 lee data/modelo_v2.yaml; v3 compara réplicas)",
    )
    ap.add_argument(
        "--ira-nueva",
        action="store_true",
        help="v2 en penalolen_manzanas: agrega la IRA ilustrativa PL2",
    )
    ap.add_argument(
        "--frecuencia",
        type=int,
        default=None,
        help="v2 en penalolen_manzanas: cada cuántos días sale el gestor",
    )
    ap.add_argument(
        "--replicas",
        type=int,
        default=None,
        help="v3: número de réplicas N (default 40 en geo, 200 en abstracto; 200 queda disponible)",
    )
    ap.add_argument(
        "--alpha",
        type=float,
        default=0.90,
        help="v3: nivel α del VaR y del CVaR (default 0.90, supuesto ilustrativo)",
    )
    ap.add_argument(
        "--workers",
        type=int,
        default=None,
        help="v3: procesos en paralelo para las réplicas",
    )
    args = ap.parse_args()

    p, meta = load_scenario(args.scenario)
    p.modelo = (args.modelo or "v1").strip().lower()
    if p.modelo not in ("v1", "v2", "v3"):
        raise SystemExit(" --modelo debe ser v1, v2 o v3")
    if args.seed is not None:
        p.seed = args.seed
    if args.umbral is not None:
        p.umbral_retiro = args.umbral
    if args.steps is not None:
        p.horizonte_dias = args.steps
    if args.ruteo:
        p.routing_mode = args.ruteo.strip().lower()
    if p.modelo == "v3":
        from giro_abm_v3 import comparar_politicas, escribir_comparacion, imprimir_comparacion

        resultado = comparar_politicas(
            p.scenario_id,
            n=args.replicas,
            alpha=float(args.alpha),
            seed0=p.seed,
            steps=p.horizonte_dias,
            umbral=args.umbral,
            ira_nueva=bool(args.ira_nueva),
            frecuencia=args.frecuencia,
            workers=args.workers,
        )
        paths_v3 = escribir_comparacion(resultado, args.out)
        imprimir_comparacion(resultado)
        print(f"  tabla: {paths_v3['markdown']}")
        print(f"  csv: {paths_v3['csv']}")
        print(f"  replicas: {paths_v3['replicas']}")
        return
    if p.modelo == "v2":
        from giro_abm_v2 import preparar_params_v2

        preparar_params_v2(p)
        if args.ira_nueva and p.scenario_id == "penalolen_manzanas" and p.v2:
            p.v2["ira_nueva"]["activa"] = True
        if args.frecuencia is not None and p.v2:
            p.v2["frecuencia_recoleccion_dias"] = max(1, int(args.frecuencia))

    model = run_simulation(p, scenario_meta=meta)
    paths = save_figures(model, args.out)
    summary = write_summary(model, args.out)
    csv_path = write_hist_csv(model, args.out / "piloto-series.csv")

    print("OK piloto ABM GIRO")
    print(f"  modelo: {p.modelo}")
    print(f"  escenario: {p.scenario_id} ({meta.get('nombre')})")
    print(f"  ruteo: {model.routing_status} · modo {p.routing_mode}")
    if model.last_vrp:
        print(f"  vrp: {model.last_vrp}")
    print(f"  avance meta: {model.avance_meta_pct:.1f}%")
    print(f"  conciliados: {model.kg_conciliados:.0f} / meta {p.meta_anual_kg:.0f} kg")
    print(
        f"  tickets V:   {model.kg_tickets_v:.0f}  "
        f"(brecha info: {model.kg_tickets_v - model.kg_conciliados:.0f})"
    )
    print(f"  desbordes:   {model.desbordes}  retiros: {model.retiros}")
    if p.modelo in ("v2", "v3") and hasattr(model, "resumen_v2"):
        extra = model.resumen_v2()
        print("  v2: supuestos ilustrativos; no declara cumplimiento legal")
        if "cobertura_muestra" in extra:
            print(
                f"  cobertura de la muestra: {100.0 * extra['cobertura_muestra']:.1f}% "
                f"({extra.get('hogares_muestra_cubiertos')}/{extra.get('hogares_muestra')})"
            )
        if extra.get("ira_contrafactual"):
            cf = extra["ira_contrafactual"]
            print(
                f"  IRA nueva: captación sitio {cf.get('kg_captacion_sitio_nuevo')} kg; "
                f"cambio otros canales {cf.get('cambio_otros_canales_kg')}"
            )
    print(f"  agentes:     {len(agents_table(model))} filas")
    print(f"  resumen: {summary}")
    print(f"  csv: {csv_path}")
    for path in paths:
        print(f"  figura: {path}")


if __name__ == "__main__":
    main()
