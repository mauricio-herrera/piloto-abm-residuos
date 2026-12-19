# Plan de mejoras — piloto ABM hacia demo usable TRL ~2

Documento de acción para elevar el piloto actual (`giro_abm_piloto.py` + Streamlit + NetLogo) hacia una **demo de plataforma** creíble a nivel TRL 2 (concepto formulado con datos, territorio y reglas del borrador FONDEF GIRO), sin convertir el siguiente sprint en L1–L8 completos.

**Estado de partida:** mapa abstracto 32×32, hogares/bateas aleatorios, series matplotlib estáticas, agentes sin ID legible, parámetros genéricos no anclados a una comuna.

**Meta del siguiente sprint:** una corrida en Streamlit sobre **Peñalolén (RM)** con mapa comunal, IDs de actores, series más legibles y parámetros/órdenes de magnitud realistas — suficiente para decir “así se ve la red en territorio” ante colaboradores.

---

## Eje 1 — Mejores gráficos / visualización

| | |
| --- | --- |
| **Brecha** | Series matplotlib densas; mapa sin leyenda clara ni capas; sin zoom/hover; métricas solo al final; NetLogo y Streamlit no comparten el mismo lenguaje visual. |
| **Cambio propuesto** | (1) Leyenda fija de actores + escala de color por nivel de batea. (2) Series con dos paneles claros: *cadena R→V→meta* y *operación (bateas/merma/cola)*; opción de kg/día además de acumulados. (3) En Streamlit: `st.plotly_chart` o Altair para hover de series; mapa con anotaciones y, si hay geo, Folium/PyDeck. (4) Export PNG/CSV de la corrida. |
| **Datos / fuentes** | Ninguno nuevo; reutilizar `hist` del modelo. Paleta y leyenda documentadas en la UI. |
| **Esfuerzo** | **S–M** (S = leyenda + series limpias en matplotlib; M = Plotly/Altair + export). |
| **Siguiente build** | Leyenda + series duales + hover en Streamlit; screenshot actualizado en `media/`. NetLogo: solo alinear colores/labels si hay tiempo. |

---

## Eje 2 — Datos más realistas

| | |
| --- | --- |
| **Brecha** | Generación kg/hogar, capacidades, merma, meta y retardos son sliders ilustrativos; no hay manzanas/viviendas, ni órdenes de magnitud REP/comunales; un solo “material genérico”. |
| **Cambio propuesto** | Perfil **Peñalolén demo**: (a) meta REP anual *ilustrativa* por categoría (partir con 1 categoría, p.ej. envases/papel); (b) generación por vivienda acotada a rangos publicados o supuestos explícitos documentados; (c) 1 punto limpio / N bateas / 1 pretratamiento / 1–2 valorizadoras con capacidades del orden de t/día, no kg mágicos; (d) retardos ticket V y conciliación en días, etiquetados como “regla piloto, no calibrada con plataforma GIRO”. Tabla `defaults_penalolen.yaml` (o dict en código) con fuente y nota de incertidumbre. |
| **Datos / fuentes** | Censo/INE o CASEN a nivel comuna (n° viviendas, densidad) — públicos; límites comunales (ver eje 4); literatura/REP o cifras públicas de captación solo como **órdenes de magnitud** (no inventar series GIRO). Si Mauricio tiene totales anonimizados (kg/mes, n° gestores), sustituir defaults. **No** requiere API privada de la plataforma. |
| **Esfuerzo** | **M** (perfil + documentación de supuestos); **L** si se insiste en calibrar con datos reales GIRO (fuera de este sprint). |
| **Siguiente build** | Archivo de escenario `penalolen_demo` cargable desde Streamlit; supuestos listados en la sidebar (“fuente / supuesto”); CLI `--scenario penalolen`. |

---

## Eje 3 — Identificadores de agentes visibles

| | |
| --- | --- |
| **Brecha** | Gestores/bateas/valorizadoras sin ID en el mapa (solo carga o %); imposible narrar “el gestor G3” o “batea B-12”. |
| **Cambio propuesto** | IDs estables al crear: `H###` (hogares solo en tooltip o muestra), `G01…`, `B01…`, `R01…`, `PL1`, `PT1`, `V01…`. Etiquetas cortas en mapa para sitios y gestores; tabla Streamlit “agentes activos” (id, tipo, posición/stock, estado). En series futuras (post-sprint): filtro por id de batea. |
| **Datos / fuentes** | Generados en simulación; convención de nombres en el plan/docs. |
| **Esfuerzo** | **S**. |
| **Siguiente build** | Campo `agent_id` en cada agente; labels en `draw_world` / capa Folium; panel tabla en Streamlit. |

---

## Eje 4 — Mapa comunal (Peñalolén, RM, Santiago)

| | |
| --- | --- |
| **Brecha** | Territorio ficticio rectangular; no hay límite comunal, calles ni manzanas; valorizadoras “a la derecha” sin georreferencia. |
| **Cambio propuesto** | **Fase A (sprint):** polígono comunal Peñalolén + puntos de infraestructura colocados a mano o por geocoding aproximado; hogares/bateas muestrean *dentro del polígono* (o en grilla de manzanas si hay capa). Mapa base OSM vía Folium/contextily. **Fase B (después):** manzanas censales + asignación de gestores a zonas (eco L4 distritos), sin GPS de trayectoria (coherente con el borrador). |
| **Datos / fuentes** | Límite comunal: Biblioteca del Congreso / IDE Chile / datos abiertos RM / Overpass-OSM (`admin_level` comuna Peñalolén). Manzanas: INE (geoestadística) o capas públicas equivalentes. Red vial: OSM (opcional en sprint). Sitios GIRO reales: solo si el equipo aporta coordenadas; si no, **marcadores demo** etiquetados “ubicaciones ilustrativas”. |
| **Esfuerzo** | **M** (polígono + Folium + muestreo interno); **L** (manzanas + ruteo sobre red vial). |
| **Siguiente build** | GeoJSON/GeoPackage de Peñalolén en `docs/data/`; escenario que inicializa agentes en CRS WGS84 → plot proyectado; Streamlit muestra mapa Leaflet bajo el mapa esquemático o en reemplazo. |

---

## Orden recomendado — un sprint (hacia TRL ~2)

Objetivo del sprint: **demo contable** (“esto es Peñalolén + estos actores con ID + estos supuestos + esta cadena R→V→meta”), no investigación L1–L3.

| Orden | Ítem | Eje | Esfuerzo | Por qué primero |
| --- | --- | --- | --- | --- |
| 1 | IDs de agentes + leyenda | 3, 1 | S | Barato; mejora narración inmediata en cualquier mapa. |
| 2 | Escenario `penalolen_demo` (defaults + supuestos documentados) | 2 | M | Ancla “realismo” sin esperar geodatos perfectos. |
| 3 | Polígono Peñalolén + Folium + colocación de sitios/agentes | 4 | M | Convierte el piloto en demo territorial. |
| 4 | Series Plotly/Altair + export CSV/PNG | 1 | S–M | Cierra la historia cuantitativa en la misma UI. |
| 5 | (Backlog) Manzanas + zonas de gestores | 4 / L4 | L | Solo si 1–4 están estables. |

**Fuera de este sprint (explícito):** reconciliación de masa, nowcasting, control predictivo, pago a gestores, agentes de IA, calibración con bitácora GIRO, NetLogo feature-parity completa.

**Criterio TRL ~2 “listo para mostrar”:** (a) un no-modelador abre Streamlit, elige Peñalolén, corre y ve mapa comunal + IDs; (b) los supuestos de datos están escritos en pantalla; (c) la brecha recolectado→conciliado sigue siendo el mensaje central del borrador.

---

## Boceto de cambio en Streamlit

```
┌ Sidebar ─────────────────────┐  ┌ Main ──────────────────────────────┐
│ Escenario: [Peñalolén demo ▼]│  │ Métricas: avance | V | conciliado… │
│ Semilla / horizonte          │  │ ┌ Folium Peñalolén (IDs B/G/V) ──┐ │
│ Umbral / meta / capacidades  │  │ │  polígono + sitios + agentes   │ │
│ Retardos (con tooltip fuente)│  │ └────────────────────────────────┘ │
│ ☑ Mostrar hogares (muestra)  │  │ Series Plotly (hover)               │
│ [ Correr ]                   │  │ Tabla agentes (id, tipo, stock)     │
│ Supuestos del escenario ▾    │  │ Descargar CSV / PNG                 │
└──────────────────────────────┘  └────────────────────────────────────┘
```

- Selector de escenario arriba; sliders siguen siendo overrides del perfil.
- Mapa Leaflet sustituye (o acompaña) el rectángulo matplotlib.
- Bloque “Supuestos” evita que los números se lean como datos GIRO auditados.

---

## Dependencias técnicas probables del sprint

`streamlit`, `matplotlib`/`plotly`, `numpy`, `geopandas` o `shapely`+GeoJSON, `folium` (+ `streamlit-folium`), archivo `docs/data/penalolen_limite.geojson`. NetLogo: actualización opcional al final (mismo escenario no es obligatorio en el primer corte).
