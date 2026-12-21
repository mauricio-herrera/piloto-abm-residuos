#!/usr/bin/env python3
"""
Interfaz Streamlit del piloto ABM GIRO (TRL~2 demo).
Escenarios, mapa Folium Peñalolén, IDs, series Plotly y export CSV/PNG.

  streamlit run giro_abm_app.py
"""

from __future__ import annotations

import io
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from giro_abm_piloto import (
    Params,
    agents_table,
    build_folium_map,
    hist_to_csv_string,
    list_scenarios,
    load_scenario,
    make_map_figure,
    make_plotly_figures,
    make_series_figure,
    missing_scenario_files,
    run_simulation,
    summary_dict,
)

st.set_page_config(
    page_title="Piloto ABM GIRO",
    layout="wide",
)

st.title("Piloto ABM — Red de captación GIRO")
st.caption(
    "Demo TRL~2 (Ley REP). Elige un escenario, ajusta parámetros y pulsa **Correr**. "
    "Los números del escenario Peñalolén son supuestos documentados, no datos auditados GIRO."
)

SCENARIO_LABELS = {
    "abstracto": "Abstracto",
    "penalolen_demo": "Peñalolén (demo)",
    "penalolen_manzanas": "Peñalolén (manzanas censales)",
}

# UI pública (Community Cloud): pocas réplicas. El CLI local no lee estos topes.
N_UI_NUBE = 8
N_UI_NUBE_MAX = 20


def _en_community_cloud() -> bool:
    """True en Streamlit Community Cloud; False en la máquina local.

    Cloud monta el repo en /mount/src. STREAMLIT_SHARING_MODE cubre runtimes
    antiguos. GIRO_ABM_CLOUD=1 fuerza el modo público para pruebas locales.
    """
    flag = (os.environ.get("GIRO_ABM_CLOUD") or "").strip().lower()
    if flag in {"1", "true", "yes"}:
        return True
    if os.environ.get("STREAMLIT_SHARING_MODE"):
        return True
    try:
        cwd = str(Path.cwd().resolve())
    except OSError:
        cwd = ""
    return cwd.startswith("/mount/src") or Path("/mount/src").is_dir()

scenarios = list_scenarios()  # abstracto + penalolen_demo + penalolen_manzanas
default_ix = scenarios.index("penalolen_demo") if "penalolen_demo" in scenarios else 0

with st.sidebar:
    st.header("Modelo")
    modelo = st.radio(
        "Versión del modelo",
        options=["v1", "v2", "v3"],
        index=0,
        horizontal=True,
        help=(
            "v1 es el piloto ya demostrado. v2 suma materialidades y categorías "
            "con supuestos ilustrativos. v3 compara réplicas con media, VaR y CVaR."
        ),
    )
    if modelo == "v2":
        st.caption(
            "v2 usa supuestos ilustrativos de data/modelo_v2.yaml. "
            "No son datos GIRO ni cifras del DS 12/2020. No declara cumplimiento legal."
        )
    if modelo == "v3":
        st.caption(
            "v3 evalúa la cola de incumplimiento ilustrativo de la meta conciliada. "
            "No cambia las reglas diarias de v2, salvo una variante de la prioridad "
            "de meta que el VRP ya tiene. No declara cumplimiento legal."
        )

    st.header("Escenario")
    scenario_id = st.selectbox(
        "Escenario",
        scenarios,
        index=default_ix,
        format_func=lambda s: SCENARIO_LABELS.get(s, s),
    )

    missing_files = missing_scenario_files(scenario_id)
    scenario_ready = not missing_files
    geo_scenario = scenario_id in ("penalolen_demo", "penalolen_manzanas")
    if missing_files:
        st.error(
            "Faltan archivos del escenario **Peñalolén**. "
            "Copia también la carpeta `data/` junto a los `.py` (no solo los scripts). "
            "Rutas relativas necesarias:\n\n"
            + "\n".join(f"- `{rel}`" for rel in missing_files)
        )
        # Sliders usables aunque falte data: defaults del Params, sin cargar YAML.
        base_params = Params(scenario_id=scenario_id)
        scenario_meta = {
            "id": scenario_id,
            "nombre": SCENARIO_LABELS.get(scenario_id, scenario_id),
            "supuestos": [
                "No se pudieron cargar los supuestos: faltan archivos en data/.",
            ],
            "sitios": {},
        }
    else:
        base_params, scenario_meta = load_scenario(scenario_id)

    with st.expander("Supuestos del escenario", expanded=geo_scenario):
        for line in scenario_meta.get("supuestos") or []:
            st.markdown(f"- {line}")
        if scenario_meta.get("comuna"):
            st.caption(
                f"{scenario_meta.get('comuna')} · {scenario_meta.get('region', '')}"
            )

    st.header("Parámetros")
    seed = st.number_input(
        "Semilla (seed)", min_value=0, max_value=999_999, value=int(base_params.seed), step=1
    )
    horizonte = st.slider(
        "Horizonte (días)", 30, 365, int(base_params.horizonte_dias), 10
    )
    umbral = st.slider(
        "Umbral retiro bateas (%)", 40, 100, int(base_params.umbral_retiro), 5
    )
    meta = st.slider(
        "Meta REP (kg)",
        1000,
        50000,
        int(base_params.meta_anual_kg),
        500,
        help="Meta ilustrativa del escenario; no es una meta REP oficial cargada desde GIRO.",
    )

    st.subheader("Capacidad y merma")
    cap_batea = st.slider(
        "Capacidad batea (kg)", 50, 400, int(base_params.capacidad_batea), 10
    )
    cap_pret = st.slider(
        "Capacidad pretratamiento (kg/día)",
        20,
        400,
        int(base_params.capacidad_pretratamiento),
        10,
    )
    merma = st.slider(
        "Fracción merma",
        0.0,
        0.30,
        float(base_params.fraccion_merma),
        0.01,
    )

    st.subheader("Retardos")
    retardo_conc = st.slider(
        "Retardo conciliación (días)",
        0,
        30,
        int(base_params.retardo_dias),
        1,
        help="Regla piloto: días hasta que empiezan a conciliarse tickets V.",
    )
    retardo_v = st.slider(
        "Retardo ticket V (días)",
        0,
        21,
        int(base_params.retardo_ticket_v),
        1,
        help="Demora entre despacho R y registro del ticket V.",
    )

    with st.expander("Actores (opcional)"):
        n_hogares = st.slider("N° hogares (muestra)", 20, 200, int(base_params.n_hogares), 5)
        n_gestores = st.slider("N° gestores", 1, 12, int(base_params.n_gestores), 1)
        n_bateas = st.slider("N° bateas", 1, 12, int(base_params.n_bateas), 1)
        n_valorizadoras = st.slider(
            "N° valorizadoras",
            1,
            4,
            int(base_params.n_valorizadoras),
            1,
            disabled=geo_scenario,
            help="En los escenarios Peñalolén las valorizadoras vienen fijas del YAML.",
        )
        show_hogares = st.checkbox("Mostrar hogares en el mapa", value=True)

    ruteo_mode = "heuristico"
    if scenario_id == "penalolen_manzanas":
        st.subheader("Ruteo de gestores")
        ruteo_label = st.radio(
            "Modo de ruteo",
            options=["heuristico", "optimizado"],
            format_func=lambda m: (
                "Heurístico (camino más corto diario)"
                if m == "heuristico"
                else "Optimizado (OR-Tools VRP)"
            ),
            help=(
                "El modo optimizado arma un VRP diario con capacidad, jornada y "
                "prioridad suave de la meta REP. No es un plan GIRO calibrado."
            ),
        )
        ruteo_mode = ruteo_label
        if ruteo_mode == "optimizado":
            st.caption(
                "Paradas: bateas sobre umbral y una muestra de hogares. "
                "Cada gestor es un vehículo con capacidad y tope de paradas/jornada; "
                "deposita en PL1 o PT1. Lo no servido pasa al día siguiente. "
                "Sigue minimizando distancia."
            )

    v3_n = None
    v3_alpha = 0.90
    if modelo == "v3":
        from giro_abm_v3 import ALPHA_DEFAULT, N_FORMULACION, n_default_para

        en_nube = _en_community_cloud()
        st.header("Comparación v3")
        if en_nube:
            n_ui_default = N_UI_NUBE
            n_ui_max = N_UI_NUBE_MAX
            st.warning(
                "En esta demo pública v3 parte con pocas réplicas "
                f"(N={N_UI_NUBE}, tope {N_UI_NUBE_MAX}) para no saturar la nube. "
                "El lote grande (N=40 en escenarios geo, N=200 en abstracto, "
                "o `--replicas 200`) es para la máquina local."
            )
            n_help = (
                f"En la nube el default es {N_UI_NUBE} y el máximo {N_UI_NUBE_MAX}. "
                "El lote grande se corre en local con el CLI o con Streamlit en tu máquina."
            )
        else:
            n_ui_default = int(n_default_para(scenario_id))
            n_ui_max = N_FORMULACION
            n_help = (
                f"N por defecto es menor que {N_FORMULACION} en escenarios geo, "
                f"porque {N_FORMULACION} réplicas de manzanas no caben en un tiempo "
                f"razonable. {N_FORMULACION} queda disponible."
            )
        v3_n = st.number_input(
            "Réplicas N",
            min_value=1,
            max_value=n_ui_max,
            value=n_ui_default,
            step=1,
            key=f"v3_n_{scenario_id}_{'nube' if en_nube else 'local'}",
            help=n_help,
        )
        v3_alpha = st.number_input(
            "Nivel α de VaR y CVaR",
            min_value=0.50,
            max_value=0.99,
            value=float(ALPHA_DEFAULT),
            step=0.01,
            help="Supuesto ilustrativo. α = 0,90 mira el 10 % de réplicas con mayor pérdida.",
        )
        st.caption(
            "Misma lista de semillas para cada política. "
            "Pérdida de cierre L = max(0, M − C). "
            "La política que minimiza el CVaR no está implementada: faltan costos y un menú de ruteo CVaR."
        )

    v2_ui = {}
    if modelo in ("v2", "v3"):
        from giro_abm_v2 import load_modelo_v2

        try:
            v2_defaults = load_modelo_v2()
        except FileNotFoundError as exc:
            st.error(str(exc))
            v2_defaults = {"materialidades": [], "supuestos": []}
        st.header("Supuestos v2 (ilustrativos)")
        st.caption("Ninguno de estos números es un dato GIRO ni una cifra del DS 12/2020.")
        mats_ui = []
        for mat in v2_defaults.get("materialidades") or []:
            mid = str(mat.get("id"))
            with st.expander(f"Materialidad {mid}", expanded=False):
                gen = st.slider(
                    f"Fracción de generación {mid}",
                    0.05,
                    0.80,
                    float(mat.get("fraccion_generacion") or 0.3),
                    0.05,
                    key=f"v2_gen_{mid}",
                )
                mer = st.slider(
                    f"Merma pretratamiento {mid}",
                    0.0,
                    0.30,
                    float(mat.get("fraccion_merma") or 0.08),
                    0.01,
                    key=f"v2_mer_{mid}",
                )
                rec = st.slider(
                    f"Rechazo valorizadora {mid}",
                    0.0,
                    0.30,
                    float(mat.get("fraccion_rechazo") or 0.05),
                    0.01,
                    key=f"v2_rec_{mid}",
                )
                meta_m = st.slider(
                    f"Meta ilustrativa {mid} (kg)",
                    500,
                    20000,
                    int(mat.get("meta_kg") or 3000),
                    100,
                    key=f"v2_meta_{mid}",
                    help="Meta ilustrativa en kg. No es una meta legal.",
                )
                mats_ui.append(
                    {
                        **mat,
                        "fraccion_generacion": gen,
                        "fraccion_merma": mer,
                        "fraccion_rechazo": rec,
                        "meta_kg": meta_m,
                    }
                )
        no_dom = st.number_input(
            "Flujo no domiciliario supuesto (kg/día)",
            min_value=0.0,
            max_value=200.0,
            value=float(
                ((v2_defaults.get("categorias") or {}).get("no_domiciliaria") or {}).get(
                    "flujo_kg_dia"
                )
                or 0.0
            ),
            step=1.0,
            help="0 deja la categoría no domiciliaria en cero. Un valor mayor es un flujo supuesto. Sin HORECA, comercio ni industria.",
        )
        cap_val = st.slider(
            "Tope ilustrativo valorizadora (kg/día)",
            20,
            300,
            int((v2_defaults.get("valorizadora") or {}).get("capacidad_kg_dia") or 90),
            5,
        )
        freq = 1
        ira_on = False
        ira_part = 0.0
        if scenario_id == "penalolen_manzanas":
            freq = st.slider(
                "Frecuencia de recolección (días)",
                1,
                14,
                int(v2_defaults.get("frecuencia_recoleccion_dias") or 1),
                1,
                help="Cada cuántos días sale el gestor. No cambia la conducta de los hogares.",
            )
            ira_on = st.checkbox(
                "Escenario IRA nueva (PL2 ilustrativa)",
                value=bool((v2_defaults.get("ira_nueva") or {}).get("activa")),
            )
            ira_part = st.slider(
                "Participación extra IRA nueva (supuesto)",
                0.0,
                0.30,
                float((v2_defaults.get("ira_nueva") or {}).get("participacion_extra") or 0.0),
                0.01,
                help="0 mantiene la entrega actual. Cualquier valor es un supuesto, no una tasa observada.",
            )
            st.caption("Punto verde apagado. Canales: puerta a puerta, IRA/punto limpio, reciclador.")
        v2_ui = {
            "materialidades": mats_ui,
            "flujo_no_domiciliario": no_dom,
            "capacidad_valorizadora": cap_val,
            "frecuencia": freq,
            "ira_nueva": ira_on,
            "participacion_extra": ira_part,
            "raw": v2_defaults,
        }

    correr = st.button("Correr", type="primary", use_container_width=True)

if "model" not in st.session_state:
    st.session_state.model = None
    st.session_state.resumen = None
    st.session_state.scenario_meta = None
    st.session_state.show_hogares = True
    st.session_state.comparacion_v3 = None

if correr:
    if not scenario_ready:
        st.error(
            "No se puede correr **Peñalolén** hasta copiar los archivos de `data/`. "
            "Rutas relativas:\n\n"
            + "\n".join(f"- `{rel}`" for rel in missing_files)
        )
    else:
        params, scenario_meta = load_scenario(scenario_id)
        params.seed = int(seed)
        params.horizonte_dias = int(horizonte)
        params.umbral_retiro = float(umbral)
        params.meta_anual_kg = float(meta)
        params.capacidad_batea = float(cap_batea)
        params.capacidad_pretratamiento = float(cap_pret)
        params.fraccion_merma = float(merma)
        params.retardo_dias = int(retardo_conc)
        params.retardo_ticket_v = int(retardo_v)
        params.n_hogares = int(n_hogares)
        params.n_gestores = int(n_gestores)
        params.n_bateas = int(n_bateas)
        if scenario_id not in ("penalolen_demo", "penalolen_manzanas"):
            params.n_valorizadoras = int(n_valorizadoras)
        params.routing_mode = (
            ruteo_mode if scenario_id == "penalolen_manzanas" else "heuristico"
        )
        params.modelo = modelo
        if modelo == "v3":
            from giro_abm_v3 import comparar_politicas

            n_run = int(v3_n or 1)
            if _en_community_cloud():
                n_run = max(1, min(n_run, N_UI_NUBE_MAX))
            spin_v3 = (
                f"Comparando {n_run} réplicas por política "
                f"(α={float(v3_alpha):.2f})…"
            )
            with st.spinner(spin_v3):
                resultado_v3 = comparar_politicas(
                    scenario_id,
                    n=n_run,
                    alpha=float(v3_alpha),
                    seed0=int(seed),
                    steps=int(horizonte),
                    umbral=float(umbral),
                    ira_nueva=bool(v2_ui.get("ira_nueva")),
                    frecuencia=int(v2_ui.get("frecuencia") or 1)
                    if scenario_id == "penalolen_manzanas"
                    else None,
                    workers=1,
                )
            st.session_state.model = None
            st.session_state.resumen = None
            st.session_state.scenario_meta = scenario_meta
            st.session_state.show_hogares = show_hogares
            st.session_state.comparacion_v3 = resultado_v3
            st.rerun()
        elif modelo == "v2":
            from giro_abm_v2 import preparar_params_v2

            preparar_params_v2(params)
            cfg = params.v2 or {}
            if v2_ui.get("materialidades"):
                cfg["materialidades"] = v2_ui["materialidades"]
            cfg.setdefault("categorias", {}).setdefault("no_domiciliaria", {})[
                "flujo_kg_dia"
            ] = float(v2_ui.get("flujo_no_domiciliario") or 0.0)
            cfg.setdefault("valorizadora", {})["capacidad_kg_dia"] = float(
                v2_ui.get("capacidad_valorizadora") or 90
            )
            cfg["frecuencia_recoleccion_dias"] = int(v2_ui.get("frecuencia") or 1)
            cfg.setdefault("ira_nueva", {})["activa"] = bool(v2_ui.get("ira_nueva"))
            cfg["ira_nueva"]["participacion_extra"] = float(
                v2_ui.get("participacion_extra") or 0.0
            )
            cfg.setdefault("canales", {})["punto_verde"] = False
            params.v2 = cfg
            params.meta_anual_kg = sum(
                float(m.get("meta_kg") or 0.0) for m in cfg.get("materialidades") or []
            ) or params.meta_anual_kg
            st.session_state.comparacion_v3 = None

        spin = (
            "Simulando rutas OR-Tools…"
            if params.routing_mode == "optimizado"
            else "Simulando…"
        )
        with st.spinner(spin):
            model = run_simulation(params, scenario_meta=scenario_meta)
            st.session_state.model = model
            st.session_state.resumen = summary_dict(model)
            st.session_state.scenario_meta = scenario_meta
            st.session_state.show_hogares = show_hogares
            st.session_state.comparacion_v3 = None

model = st.session_state.model
resumen = st.session_state.resumen
scenario_meta = st.session_state.scenario_meta
show_h = st.session_state.get("show_hogares", True)
comparacion_v3 = st.session_state.get("comparacion_v3")

if comparacion_v3:
    from giro_abm_v3 import tabla_markdown

    st.subheader("Comparación v3: media, VaR y CVaR")
    st.caption(
        f"Escenario {comparacion_v3['scenario_id']} · N={comparacion_v3['n']} · "
        f"α={comparacion_v3['alpha']:.2f} · semillas "
        f"{comparacion_v3['semillas'][0]}…{comparacion_v3['semillas'][-1]}. "
        "Pérdida L = max(0, M − C) al cierre. No declara cumplimiento legal."
    )
    filas = []
    for pol in comparacion_v3["politicas"]:
        d = pol["L_delta"]
        filas.append(
            {
                "Política": pol["nombre"],
                "Media LΔ (kg)": round(float(d["media_perdida"]), 1),
                "VaR (kg)": round(float(d["var"]), 1),
                "CVaR (kg)": round(float(d["cvar"]), 1),
                "Media conciliados (kg)": round(float(d["media_conciliados"]), 1),
                "Media brecha con signo (kg)": round(float(d["media_brecha_con_signo"]), 1),
                "Fracción LΔ = 0": round(float(d["fraccion_sin_incumplimiento"]), 2),
            }
        )
    st.dataframe(filas, use_container_width=True, hide_index=True)
    st.markdown("**Qué falta para una política que minimice el CVaR**")
    for item in comparacion_v3.get("falta_politica_cvar") or []:
        st.markdown(f"- {item}")
    st.download_button(
        "Descargar tabla v3",
        data=tabla_markdown(comparacion_v3).encode("utf-8"),
        file_name="comparacion-v3.md",
        mime="text/markdown",
    )
    st.stop()

if model is None:
    st.info("Configura el escenario y parámetros en la barra lateral y pulsa **Correr**.")
    st.stop()

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Avance meta", f"{resumen['avance_meta_pct']:.1f}%")
c2.metric("Conciliados", f"{resumen['kg_conciliados']:.0f} kg")
c3.metric("Tickets V", f"{resumen['kg_tickets_V']:.0f} kg")
c4.metric("No vistos por meta", f"{resumen['kg_no_vistos_por_meta']:.0f} kg")
c5.metric(
    "Desbordes / retiros",
    f"{resumen['desbordes_bateas']} / {resumen['retiros_bateas']}",
)
c6.metric("Brecha meta", f"{resumen.get('brecha_meta_kg', 0):.0f} kg")

st.markdown(
    f"**Escenario:** {scenario_meta.get('nombre', model.p.scenario_id)} · "
    f"modelo={getattr(model.p, 'modelo', 'v1')} · "
    f"días={resumen['días']} · meta={resumen['meta_kg']:.0f} kg · "
    f"ruteo: {resumen.get('ruteo', model.routing_status)} · "
    f"modo: {resumen.get('modo_ruteo', model.p.routing_mode)}"
)
if getattr(model.p, "modelo", "v1") == "v2":
    st.caption(
        "v2: kg conciliados por materialidad frente a metas ilustrativas. "
        "No declara cumplimiento legal. Los supuestos no son datos GIRO ni cifras del DS 12/2020."
    )
    if "cobertura_muestra" in resumen:
        st.metric(
            "Cobertura de la muestra",
            f"{100.0 * float(resumen['cobertura_muestra']):.1f}%",
            help="Hogares de la muestra con al menos un servicio o una entrega en el horizonte. No es cobertura del padrón.",
        )
    cols_m = st.columns(3)
    for i, mid in enumerate(("A", "B", "C")):
        if f"conciliados_{mid}" in resumen:
            conc_m = float(resumen[f"conciliados_{mid}"])
            meta_m = float(resumen.get(f"meta_{mid}_kg", 0) or 0)
            cols_m[i].metric(
                f"Materialidad {mid}",
                f"{conc_m:.0f} / {meta_m:.0f} kg",
            )
    if resumen.get("ira_contrafactual"):
        cf = resumen["ira_contrafactual"]
        st.info(
            f"IRA nueva, misma semilla {cf.get('misma_semilla')}: "
            f"captación del sitio nuevo {cf.get('kg_captacion_sitio_nuevo')} kg. "
            f"Cambio en otros canales: {cf.get('cambio_otros_canales_kg')}. "
            "La participación sigue siendo un supuesto."
        )
if model.p.routing_mode == "optimizado" and model.last_vrp:
    st.caption(
        f"Último día VRP ({model.last_vrp.get('solver')}): "
        f"{model.last_vrp.get('servidas', 0)} paradas servidas, "
        f"{model.last_vrp.get('no_servidas', 0)} no servidas (ruedan), "
        f"prioridad meta={'sí' if model.last_vrp.get('meta_lag') else 'no'}."
    )
if model.p.coord_mode == "geo" and model.router is None:
    st.warning(
        "No hay red vial cargada; los gestores se mueven en línea recta. "
        "Copia `data/penalolen_drive.graphml` o instala osmnx para descargarla."
    )

# ---- Mapas ----
tab_folium, tab_mpl = st.tabs(["Mapa comunal (Folium)", "Mapa esquemático"])

with tab_folium:
    if model.p.coord_mode == "geo" and model.polygon is not None:
        try:
            from streamlit_folium import st_folium

            fmap = build_folium_map(model, show_hogares=show_h)
            st_folium(fmap, width=None, height=520, returned_objects=[])
            caption = (
                "Leyenda: hogares marrón · gestores G## (rojo) · recicladores R## · "
                "bateas B## · PL1 · PT1 · valorizadoras V##. "
                "Se destacan 2–3 rutas de ejemplo (colores distintos, inicio/fin). "
                "El resto de rutas va en gris tenue. Sitios ilustrativos."
            )
            if model.p.scenario_id == "penalolen_manzanas":
                caption += (
                    " Las manzanas censales INE se dibujan con contorno claro; "
                    "al pasar el cursor se ven hogares y personas del Censo 2024."
                )
            if model.p.routing_mode == "optimizado":
                caption += (
                    " En modo optimizado cada ruta de color es el tour diario "
                    "OR-Tools del gestor (paradas y depósito PL1/PT1)."
                )
            st.caption(caption)
        except Exception as exc:
            st.warning(f"No se pudo renderizar Folium ({exc}). Usando mapa esquemático.")
            fig_map = make_map_figure(model, figsize=(9, 7), show_hogares=show_h)
            st.pyplot(fig_map, clear_figure=True)
            plt.close(fig_map)
    else:
        st.info("El escenario abstracto no tiene polígono comunal; ver pestaña esquemática.")

with tab_mpl:
    fig_map = make_map_figure(model, figsize=(9, 7), show_hogares=show_h)
    st.pyplot(fig_map, clear_figure=True)
    plt.close(fig_map)

# ---- Series Plotly ----
st.subheader("Series de flujo y meta")
fig1, fig2 = make_plotly_figures(model)
st.plotly_chart(fig1, use_container_width=True)
st.plotly_chart(fig2, use_container_width=True)
if getattr(model.p, "modelo", "v1") == "v2":
    import plotly.graph_objects as go

    fig_v2 = go.Figure()
    t_v2 = model.hist["t"]
    for mid, color in (("A", "#1f77b4"), ("B", "#ff7f0e"), ("C", "#2ca02c")):
        key = f"conciliados_{mid}"
        if model.hist.get(key):
            fig_v2.add_trace(
                go.Scatter(x=t_v2, y=model.hist[key], name=f"Conciliado {mid}", line=dict(color=color))
            )
            meta_key = f"meta_{mid}"
            if model.hist.get(meta_key):
                fig_v2.add_trace(
                    go.Scatter(
                        x=t_v2,
                        y=model.hist[meta_key],
                        name=f"Meta ilustrativa {mid}",
                        line=dict(color=color, dash="dash"),
                    )
                )
    if model.hist.get("cobertura_muestra") and model.p.scenario_id == "penalolen_manzanas":
        fig_v2.add_trace(
            go.Scatter(
                x=t_v2,
                y=[100.0 * v for v in model.hist["cobertura_muestra"]],
                name="Cobertura de la muestra %",
                yaxis="y2",
                line=dict(color="#7f8c8d"),
            )
        )
        fig_v2.update_layout(yaxis2=dict(overlaying="y", side="right", title="cobertura %"))
    fig_v2.update_layout(
        title="v2: kg conciliados por materialidad frente a meta ilustrativa",
        xaxis_title="día",
        yaxis_title="kg conciliados",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        margin=dict(l=40, r=40, t=60, b=40),
        height=380,
    )
    st.plotly_chart(fig_v2, use_container_width=True)
    st.caption(
        "Las metas por materialidad son ilustrativas. Esta vista no declara cumplimiento legal."
    )

# ---- Tabla agentes ----
st.subheader("Agentes (identificadores)")
df_agents = pd.DataFrame(agents_table(model))
# ocultar hogares por defecto en tabla densa
tipos = st.multiselect(
    "Filtrar tipos",
    options=sorted(df_agents["tipo"].unique()),
    default=[t for t in sorted(df_agents["tipo"].unique()) if t != "hogar"],
)
st.dataframe(
    df_agents[df_agents["tipo"].isin(tipos)] if tipos else df_agents,
    use_container_width=True,
    hide_index=True,
)

# ---- Export ----
st.subheader("Exportar")
col_a, col_b, col_c = st.columns(3)

csv_bytes = hist_to_csv_string(model).encode("utf-8")
col_a.download_button(
    "Descargar series CSV",
    data=csv_bytes,
    file_name=f"giro_{model.p.scenario_id}_series.csv",
    mime="text/csv",
)

# PNG mapa
buf_map = io.BytesIO()
fig_png = make_map_figure(model, figsize=(9, 8), show_hogares=show_h)
fig_png.savefig(buf_map, format="png", dpi=140)
plt.close(fig_png)
col_b.download_button(
    "Descargar mapa PNG",
    data=buf_map.getvalue(),
    file_name=f"giro_{model.p.scenario_id}_mapa.png",
    mime="image/png",
)

buf_series = io.BytesIO()
fig_s = make_series_figure(model, figsize=(10, 7))
fig_s.savefig(buf_series, format="png", dpi=140)
plt.close(fig_s)
col_c.download_button(
    "Descargar series PNG",
    data=buf_series.getvalue(),
    file_name=f"giro_{model.p.scenario_id}_series.png",
    mime="image/png",
)

st.subheader("Resumen")
st.write(
    f"Recolectados: **{resumen['kg_recolectados']:.0f} kg** · "
    f"Despacho R: **{resumen['kg_despachados_R']:.0f} kg** · "
    f"Merma: **{resumen['kg_merma']:.0f} kg** · "
    f"Compras recicladores: **{resumen['compras_recicladores']:.0f} kg**"
)

with st.expander("Detalle numérico"):
    st.json(resumen)
