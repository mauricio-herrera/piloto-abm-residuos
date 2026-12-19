#!/usr/bin/env python3
"""
Interfaz Streamlit del piloto ABM GIRO (TRL~2 demo).
Escenarios, mapa Folium Peñalolén, IDs, series Plotly y export CSV/PNG.

  streamlit run giro_abm_app.py
"""

from __future__ import annotations

import io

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

scenarios = list_scenarios()  # abstracto + penalolen_demo + penalolen_manzanas
default_ix = scenarios.index("penalolen_demo") if "penalolen_demo" in scenarios else 0

with st.sidebar:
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
                "deposita en PL1 o PT1. Lo no servido pasa al día siguiente."
            )

    correr = st.button("Correr", type="primary", use_container_width=True)

if "model" not in st.session_state:
    st.session_state.model = None
    st.session_state.resumen = None
    st.session_state.scenario_meta = None
    st.session_state.show_hogares = True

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

model = st.session_state.model
resumen = st.session_state.resumen
scenario_meta = st.session_state.scenario_meta
show_h = st.session_state.get("show_hogares", True)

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
    f"días={resumen['días']} · meta={resumen['meta_kg']:.0f} kg · "
    f"ruteo: {resumen.get('ruteo', model.routing_status)} · "
    f"modo: {resumen.get('modo_ruteo', model.p.routing_mode)}"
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
