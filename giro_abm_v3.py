#!/usr/bin/env python3
"""Evaluación v3 del piloto ABM: réplicas, VaR y CVaR de la brecha de meta.

v3 no cambia las reglas diarias de v2, salvo una variante de la prioridad suave
de meta que el VRP ya implementa. No hay costos de recolección ni una política
nueva de destinos: la comparación evalúa políticas que el código ya puede correr.

Los números siguen siendo ilustrativos. No son datos GIRO ni cifras del
DS N.º 12/2020, y no declaran cumplimiento legal.
"""

from __future__ import annotations

import csv
import math
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from giro_abm_piloto import Params, load_scenario, run_simulation

ALPHA_DEFAULT = 0.90
# N ilustrativo de la formulación: 200. En manzanas, 200 réplicas con VRP
# no caben en un tiempo razonable en esta máquina; el default operativo es 40.
N_FORMULACION = 200
N_DEFAULT = 40
N_DEFAULT_ABSTRACTO = 200


def n_default_para(scenario_id: str) -> int:
    if scenario_id in ("", "abstracto", "default"):
        return N_DEFAULT_ABSTRACTO
    return N_DEFAULT


def perdida_cierre(kg_conciliados: float, meta_kg: float) -> float:
    """L^Δ = max(0, M − C) al cierre del horizonte."""
    return max(0.0, float(meta_kg) - float(kg_conciliados))


def perdida_trayectoria(brechas: Sequence[float]) -> float:
    """L^tray = max(0, max_t Δ^meta(t)), informe complementario."""
    if not brechas:
        return 0.0
    return max(0.0, max(float(x) for x in brechas))


def var_cvar(perdidas: Sequence[float], alpha: float = ALPHA_DEFAULT) -> Dict[str, float]:
    """Estimadores empíricos de la formulación: VaR = L_(⌈α N⌉), CVaR = media de la cola."""
    if not perdidas:
        raise ValueError("No hay pérdidas para estimar VaR y CVaR")
    if not (0.0 < float(alpha) < 1.0):
        raise ValueError("alpha debe estar en (0, 1)")
    orden = sorted(float(x) for x in perdidas)
    n = len(orden)
    idx_var = min(n, max(1, math.ceil(float(alpha) * n)))
    n_cola = max(1, math.ceil((1.0 - float(alpha)) * n))
    var = orden[idx_var - 1]
    cola = orden[-n_cola:]
    cvar = sum(cola) / float(n_cola)
    return {
        "n": float(n),
        "alpha": float(alpha),
        "var": var,
        "cvar": cvar,
        "n_cola": float(n_cola),
        "indice_var": float(idx_var),
    }


def _media(xs: Sequence[float]) -> float:
    return sum(xs) / float(len(xs)) if xs else 0.0


def clonar_params(base: Params) -> Params:
    p = replace(base)
    if base.v2 is not None:
        p.v2 = deepcopy(base.v2)
    if base.site_valorizadoras is not None:
        p.site_valorizadoras = list(base.site_valorizadoras)
    return p


def semillas(s0: int, n: int) -> List[int]:
    return [int(s0) + i for i in range(int(n))]


def politicas_para(scenario_id: str) -> List[Dict[str, Any]]:
    """Menú finito de políticas que el código ya puede correr."""
    pols: List[Dict[str, Any]] = [
        {
            "id": "v1_heuristico",
            "nombre": "v1 heurístico",
            "modelo": "v1",
            "ruteo": "heuristico",
            "prioridad_meta_vrp": "auto",
        },
        {
            "id": "v2_heuristico",
            "nombre": "v2 heurístico",
            "modelo": "v2",
            "ruteo": "heuristico",
            "prioridad_meta_vrp": "auto",
        },
    ]
    if scenario_id == "penalolen_manzanas":
        pols.extend(
            [
                {
                    "id": "v1_optimizado",
                    "nombre": "v1 VRP optimizado",
                    "modelo": "v1",
                    "ruteo": "optimizado",
                    "prioridad_meta_vrp": "auto",
                },
                {
                    "id": "v2_optimizado",
                    "nombre": "v2 VRP optimizado",
                    "modelo": "v2",
                    "ruteo": "optimizado",
                    "prioridad_meta_vrp": "auto",
                },
                {
                    "id": "v2_optimizado_prioridad_siempre",
                    "nombre": "v2 VRP, prioridad de meta siempre activa",
                    "modelo": "v2",
                    "ruteo": "optimizado",
                    "prioridad_meta_vrp": "siempre",
                },
            ]
        )
    return pols


def _aplicar_politica(params: Params, politica: Dict[str, Any], seed: int) -> Params:
    p = clonar_params(params)
    p.seed = int(seed)
    p.modelo = str(politica["modelo"])
    p.routing_mode = str(politica.get("ruteo") or p.routing_mode or "heuristico")
    p.prioridad_meta_vrp = str(politica.get("prioridad_meta_vrp") or "auto")
    if p.scenario_id != "penalolen_manzanas":
        p.routing_mode = "heuristico"
        p.prioridad_meta_vrp = "auto"
    return p


def correr_replica(
    params: Params,
    scenario_meta: Dict[str, Any],
    politica: Dict[str, Any],
    seed: int,
) -> Dict[str, Any]:
    p = _aplicar_politica(params, politica, seed)
    modelo_pedido = p.modelo
    model = run_simulation(p, scenario_meta=scenario_meta)
    c = float(model.kg_conciliados)
    m = float(model.p.meta_anual_kg)
    brechas = [float(x) for x in (model.hist.get("brecha_meta") or [])]
    brecha_cierre = float(brechas[-1]) if brechas else (m - c)
    out: Dict[str, Any] = {
        "politica": politica["id"],
        "seed": int(seed),
        "modelo": modelo_pedido,
        "ruteo": model.p.routing_mode,
        "prioridad_meta_vrp": getattr(model.p, "prioridad_meta_vrp", "auto"),
        "kg_conciliados": c,
        "meta_kg": m,
        "brecha_cierre_kg": brecha_cierre,
        "perdida_delta": perdida_cierre(c, m),
        "perdida_trayectoria": perdida_trayectoria(brechas),
        "kg_rechazo_valorizadora": None,
    }
    if hasattr(model, "kg_rechazo_val"):
        out["kg_rechazo_valorizadora"] = float(model.kg_rechazo_val)
    return out


def _correr_replica_worker(payload: Dict[str, Any]) -> Dict[str, Any]:
    params, meta = load_scenario(payload["scenario_id"])
    params.horizonte_dias = int(payload["horizonte_dias"])
    if payload.get("umbral") is not None:
        params.umbral_retiro = float(payload["umbral"])
    if payload.get("v2") is not None:
        params.v2 = payload["v2"]
    elif payload["politica"].get("modelo") == "v2" or payload.get("ira_nueva") or payload.get(
        "frecuencia"
    ) is not None:
        from giro_abm_v2 import load_modelo_v2

        params.v2 = load_modelo_v2()
    if payload.get("ira_nueva") and params.v2:
        params.v2.setdefault("ira_nueva", {})["activa"] = True
    if payload.get("frecuencia") is not None and params.v2:
        params.v2["frecuencia_recoleccion_dias"] = max(1, int(payload["frecuencia"]))
    replica = correr_replica(params, meta, payload["politica"], int(payload["seed"]))
    replica["politica_nombre"] = payload["politica"]["nombre"]
    return replica


def _resumen_perdidas(
    replicas: Sequence[Dict[str, Any]],
    clave: str,
    alpha: float,
) -> Optional[Dict[str, Any]]:
    vals = [r.get(clave) for r in replicas]
    if any(v is None for v in vals):
        return None
    perdidas = [float(v) for v in vals]
    stats = var_cvar(perdidas, alpha=alpha)
    conciliados = [float(r["kg_conciliados"]) for r in replicas]
    brechas = [float(r["brecha_cierre_kg"]) for r in replicas]
    ceros = sum(1 for x in perdidas if x <= 1e-12)
    return {
        "media_perdida": _media(perdidas),
        "var": stats["var"],
        "cvar": stats["cvar"],
        "n_cola": int(stats["n_cola"]),
        "indice_var": int(stats["indice_var"]),
        "media_conciliados": _media(conciliados),
        "media_brecha_con_signo": _media(brechas),
        "fraccion_sin_incumplimiento": ceros / float(len(perdidas)),
        "min_conciliados": min(conciliados),
        "max_conciliados": max(conciliados),
    }


def resumir_politica(
    politica: Dict[str, Any],
    replicas: Sequence[Dict[str, Any]],
    alpha: float,
) -> Dict[str, Any]:
    delta = _resumen_perdidas(replicas, "perdida_delta", alpha) or {}
    tray = _resumen_perdidas(replicas, "perdida_trayectoria", alpha)
    rechazo = _resumen_perdidas(replicas, "kg_rechazo_valorizadora", alpha)
    return {
        "id": politica["id"],
        "nombre": politica["nombre"],
        "modelo": politica["modelo"],
        "ruteo": politica.get("ruteo"),
        "prioridad_meta_vrp": politica.get("prioridad_meta_vrp") or "auto",
        "n": len(replicas),
        "alpha": alpha,
        "L_delta": delta,
        "L_trayectoria": tray,
        "L_rechazo": rechazo,
        "replicas": list(replicas),
    }


def comparar_politicas(
    scenario_id: str,
    *,
    n: Optional[int] = None,
    alpha: float = ALPHA_DEFAULT,
    seed0: Optional[int] = None,
    steps: Optional[int] = None,
    umbral: Optional[float] = None,
    ira_nueva: bool = False,
    frecuencia: Optional[int] = None,
    workers: Optional[int] = None,
    politicas: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    params, meta = load_scenario(scenario_id)
    if steps is not None:
        params.horizonte_dias = int(steps)
    if umbral is not None:
        params.umbral_retiro = float(umbral)
    n_rep = int(n if n is not None else n_default_para(params.scenario_id))
    if n_rep < 1:
        raise ValueError("N debe ser al menos 1")
    s0 = int(seed0 if seed0 is not None else params.seed)
    seeds = semillas(s0, n_rep)
    pols = list(politicas) if politicas is not None else politicas_para(params.scenario_id)
    n_workers = int(workers if workers is not None else max(1, os.cpu_count() or 1))
    n_workers = max(1, min(n_workers, n_rep * max(1, len(pols))))

    jobs: List[Dict[str, Any]] = []
    for pol in pols:
        for seed in seeds:
            jobs.append(
                {
                    "scenario_id": params.scenario_id,
                    "horizonte_dias": params.horizonte_dias,
                    "umbral": umbral,
                    "ira_nueva": bool(ira_nueva),
                    "frecuencia": frecuencia,
                    "politica": pol,
                    "seed": seed,
                    "v2": None,
                }
            )

    replicas_por: Dict[str, List[Dict[str, Any]]] = {p["id"]: [] for p in pols}
    if n_workers == 1 or len(jobs) == 1:
        for job in jobs:
            replica = _correr_replica_worker(job)
            replicas_por[replica["politica"]].append(replica)
    else:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            futuros = [pool.submit(_correr_replica_worker, job) for job in jobs]
            for fut in as_completed(futuros):
                replica = fut.result()
                replicas_por[replica["politica"]].append(replica)

    resumenes = []
    for pol in pols:
        reps = sorted(replicas_por[pol["id"]], key=lambda r: int(r["seed"]))
        resumenes.append(resumir_politica(pol, reps, alpha))

    return {
        "scenario_id": params.scenario_id,
        "horizonte_dias": params.horizonte_dias,
        "n": n_rep,
        "n_formulacion": N_FORMULACION,
        "alpha": float(alpha),
        "semilla_inicial": s0,
        "semillas": seeds,
        "ira_nueva": bool(ira_nueva),
        "frecuencia": frecuencia,
        "politicas": resumenes,
        "nombre_escenario": meta.get("nombre"),
        "nota": (
            "Comparación ilustrativa bajo los supuestos del piloto. "
            "No declara cumplimiento legal. α y N son supuestos de muestreo."
        ),
        "falta_politica_cvar": FALTA_POLITICA_CVAR,
    }


FALTA_POLITICA_CVAR = [
    "Un menú explícito de reglas de ruteo orientadas a kg que aún pueden conciliarse antes del cierre, distinto de minimizar distancia.",
    "Costos por metro, por hora o por kg rechazado. Sin ellos, minimizar solo el CVaR de la brecha puede alargar rutas o saturar un destino.",
    "Una regla de destino entre valorizadoras permitidas distinta del barajado actual, si esa elección cambiara espera, rechazo y tickets.",
    "La forma lineal de Rockafellar–Uryasev sobre un menú ya simulado, una vez exista ese menú de políticas CVaR.",
    "Aprendizaje por refuerzo: estado, acción, recompensa y validación con semillas distintas de las de entrenamiento.",
]


def _fmt(x: Optional[float], digits: int = 1) -> str:
    if x is None:
        return "—"
    return f"{float(x):.{digits}f}"


def tabla_markdown(resultado: Dict[str, Any]) -> str:
    alpha = float(resultado["alpha"])
    n = int(resultado["n"])
    seeds = resultado["semillas"]
    lines = [
        "# Comparación v3: media, VaR y CVaR de la brecha de meta",
        "",
        "Pérdida principal de cada réplica: LΔ = max(0, M − C) al cierre.",
        "Los kg conciliados son contexto. Un CVaR más bajo no declara cumplimiento legal.",
        "",
        f"- Escenario: `{resultado['scenario_id']}` ({resultado.get('nombre_escenario')})",
        f"- Horizonte: {resultado['horizonte_dias']} días",
        f"- N: {n} (la formulación propone {resultado['n_formulacion']}; 200 queda como opción `--replicas 200`)",
        f"- α: {alpha:.2f}",
        f"- Semillas: {seeds[0]} … {seeds[-1]} (`s_i = s_0 + i - 1`)",
        f"- IRA nueva: {'sí' if resultado.get('ira_nueva') else 'no'}",
        "",
        "## LΔ de incumplimiento ilustrativo de la meta conciliada",
        "",
        "| Política | Media LΔ (kg) | VaR α (kg) | CVaR α (kg) | Media C (kg) | Media brecha con signo (kg) | Fracción LΔ = 0 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for pol in resultado["politicas"]:
        d = pol["L_delta"]
        lines.append(
            "| {nombre} | {media} | {var} | {cvar} | {conc} | {brecha} | {frac:.2f} |".format(
                nombre=pol["nombre"],
                media=_fmt(d.get("media_perdida")),
                var=_fmt(d.get("var")),
                cvar=_fmt(d.get("cvar")),
                conc=_fmt(d.get("media_conciliados")),
                brecha=_fmt(d.get("media_brecha_con_signo")),
                frac=float(d.get("fraccion_sin_incumplimiento") or 0.0),
            )
        )

    lines.extend(
        [
            "",
            "## L trayectoria (informe complementario)",
            "",
            "| Política | Media L tray (kg) | VaR α (kg) | CVaR α (kg) |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for pol in resultado["politicas"]:
        t = pol.get("L_trayectoria") or {}
        lines.append(
            "| {nombre} | {media} | {var} | {cvar} |".format(
                nombre=pol["nombre"],
                media=_fmt(t.get("media_perdida")),
                var=_fmt(t.get("var")),
                cvar=_fmt(t.get("cvar")),
            )
        )

    if any(pol.get("L_rechazo") for pol in resultado["politicas"]):
        lines.extend(
            [
                "",
                "## Lρ rechazo de valorizadora (solo políticas v2)",
                "",
                "| Política | Media rechazo (kg) | VaR α (kg) | CVaR α (kg) |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for pol in resultado["politicas"]:
            r = pol.get("L_rechazo")
            if not r:
                lines.append(f"| {pol['nombre']} | — | — | — |")
                continue
            lines.append(
                "| {nombre} | {media} | {var} | {cvar} |".format(
                    nombre=pol["nombre"],
                    media=_fmt(r.get("media_perdida")),
                    var=_fmt(r.get("var")),
                    cvar=_fmt(r.get("cvar")),
                )
            )

    lines.extend(
        [
            "",
            "## Lectura",
            "",
            "- La política de referencia del VRP, cuando el escenario lo admite, es el modo optimizado que minimiza distancia.",
            "- La variante «prioridad de meta siempre activa» reutiliza los mismos multiplicadores de prioridad que el VRP ya aplica cuando hay atraso. No introduce costos nuevos.",
            "- El heurístico de camino más corto es una referencia adicional. No sustituye al VRP como política de referencia.",
            "- El VRP con límite corto de tiempo (`vrp_time_limit_ms`) no es bit-reproducible: la misma semilla puede devolver conciliados distintos entre corridas. El heurístico sí reproduce la trayectoria.",
            "- Estas cifras comparan políticas bajo los supuestos del piloto. No son un resultado de GIRO ni una declaración de cumplimiento.",
            "",
            "## Qué falta para una política que minimice el CVaR",
            "",
        ]
    )
    for item in resultado.get("falta_politica_cvar") or FALTA_POLITICA_CVAR:
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


def escribir_comparacion(resultado: Dict[str, Any], out_dir: Path) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "comparacion-v3.md"
    csv_path = out_dir / "comparacion-v3.csv"
    replicas_path = out_dir / "comparacion-v3-replicas.csv"
    md_path.write_text(tabla_markdown(resultado), encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "politica",
                "nombre",
                "modelo",
                "ruteo",
                "prioridad_meta_vrp",
                "n",
                "alpha",
                "media_L_delta",
                "var_L_delta",
                "cvar_L_delta",
                "media_conciliados",
                "media_brecha_con_signo",
                "fraccion_L_delta_cero",
                "media_L_trayectoria",
                "cvar_L_trayectoria",
                "media_rechazo",
                "cvar_rechazo",
            ],
        )
        writer.writeheader()
        for pol in resultado["politicas"]:
            d = pol["L_delta"]
            t = pol.get("L_trayectoria") or {}
            r = pol.get("L_rechazo") or {}
            writer.writerow(
                {
                    "politica": pol["id"],
                    "nombre": pol["nombre"],
                    "modelo": pol["modelo"],
                    "ruteo": pol.get("ruteo"),
                    "prioridad_meta_vrp": pol.get("prioridad_meta_vrp"),
                    "n": pol["n"],
                    "alpha": pol["alpha"],
                    "media_L_delta": round(float(d.get("media_perdida") or 0.0), 3),
                    "var_L_delta": round(float(d.get("var") or 0.0), 3),
                    "cvar_L_delta": round(float(d.get("cvar") or 0.0), 3),
                    "media_conciliados": round(float(d.get("media_conciliados") or 0.0), 3),
                    "media_brecha_con_signo": round(
                        float(d.get("media_brecha_con_signo") or 0.0), 3
                    ),
                    "fraccion_L_delta_cero": round(
                        float(d.get("fraccion_sin_incumplimiento") or 0.0), 4
                    ),
                    "media_L_trayectoria": round(float(t.get("media_perdida") or 0.0), 3)
                    if t
                    else "",
                    "cvar_L_trayectoria": round(float(t.get("cvar") or 0.0), 3) if t else "",
                    "media_rechazo": round(float(r.get("media_perdida") or 0.0), 3) if r else "",
                    "cvar_rechazo": round(float(r.get("cvar") or 0.0), 3) if r else "",
                }
            )

    with replicas_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "politica",
                "seed",
                "modelo",
                "ruteo",
                "prioridad_meta_vrp",
                "kg_conciliados",
                "meta_kg",
                "brecha_cierre_kg",
                "perdida_delta",
                "perdida_trayectoria",
                "kg_rechazo_valorizadora",
            ],
        )
        writer.writeheader()
        for pol in resultado["politicas"]:
            for rep in pol["replicas"]:
                writer.writerow(
                    {
                        "politica": rep["politica"],
                        "seed": rep["seed"],
                        "modelo": rep["modelo"],
                        "ruteo": rep["ruteo"],
                        "prioridad_meta_vrp": rep.get("prioridad_meta_vrp"),
                        "kg_conciliados": round(float(rep["kg_conciliados"]), 3),
                        "meta_kg": round(float(rep["meta_kg"]), 3),
                        "brecha_cierre_kg": round(float(rep["brecha_cierre_kg"]), 3),
                        "perdida_delta": round(float(rep["perdida_delta"]), 3),
                        "perdida_trayectoria": round(float(rep["perdida_trayectoria"]), 3),
                        "kg_rechazo_valorizadora": (
                            ""
                            if rep.get("kg_rechazo_valorizadora") is None
                            else round(float(rep["kg_rechazo_valorizadora"]), 3)
                        ),
                    }
                )

    return {"markdown": md_path, "csv": csv_path, "replicas": replicas_path}


def imprimir_comparacion(resultado: Dict[str, Any]) -> None:
    print("OK comparación v3 (ilustrativa; no declara cumplimiento legal)")
    print(f"  escenario: {resultado['scenario_id']}")
    print(f"  N={resultado['n']}  alpha={resultado['alpha']:.2f}  semillas {resultado['semillas'][0]}..{resultado['semillas'][-1]}")
    print("  política | media LΔ | VaR | CVaR | media C")
    for pol in resultado["politicas"]:
        d = pol["L_delta"]
        print(
            f"  {pol['nombre']}: "
            f"{d['media_perdida']:.1f} | {d['var']:.1f} | {d['cvar']:.1f} | "
            f"{d['media_conciliados']:.1f}"
        )
