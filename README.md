# Piloto ABM — Red de captación de residuos (GIRO / Ley REP)

![Demo Streamlit del escenario Peñalolén](docs/piloto-penalolen.png)

*Captura ilustrativa de Streamlit: escenario Peñalolén con mapa Folium, IDs de agentes y rutas de gestores sobre calles OSM.*

![Mapa Folium de Peñalolén con manzanas censales](docs/piloto-penalolen-manzanas.png)

*Captura del escenario Peñalolén (manzanas censales): contornos de manzanas INE 2024, IDs de agentes y rutas OSM.*

![Streamlit del modo optimizado OR-Tools en manzanas](docs/piloto-penalolen-ortools.png)

*Captura del modo optimizado: tours diarios OR-Tools sobre la red OSM, con depósito en PL1 o PT1.*

![Streamlit de la versión 2 en manzanas](docs/piloto-v2-streamlit.png)

*Captura de v2 en Peñalolén (manzanas): materialidades A/B/C, cobertura de la muestra y supuestos ilustrativos. No declara cumplimiento legal.*

![Streamlit de la comparación v3](docs/piloto-v3-streamlit.png)

*Captura de v3: comparación de réplicas con media, VaR y CVaR. No declara cumplimiento legal.*

Demo conceptual TRL~2 de simulación basada en agentes para la red municipal/territorial de captación de reciclables. El material entra por rutas de gestores, compras a recicladores y entrega voluntaria a bateas o puntos limpios; se acopia y pretrata; se despacha a valorizadoras. Solo los kilos conciliados (despacho R y ticket V) avanzan la meta REP, con retardo de información.

No es el entregable FONDEF completo (L1–L8) ni la plataforma CIRCULAR. Los números del escenario Peñalolén son supuestos documentados, no datos auditados de la plataforma GIRO.

La formulación matemática de las reglas implementadas (v1, ruteo, v2 y la evaluación v3) está en [`docs/formulacion-matematica.md`](docs/formulacion-matematica.md). La definición de VaR y CVaR está en [`docs/formulacion-cvar-v3.md`](docs/formulacion-cvar-v3.md).

La versión por defecto es **v1**. La **v2** se activa con `--modelo v2` o con el selector de Streamlit. v2 suma materialidades genéricas A/B/C, categorías domiciliaria y no domiciliaria, y en manzanas canales, cobertura de la muestra, frecuencia e IRA ilustrativa. Esos números están en `data/modelo_v2.yaml`: son supuestos, no datos GIRO ni cifras del DS 12/2020, y no declaran cumplimiento legal.

La **v3** se activa con `--modelo v3` o con el selector de Streamlit. Conserva las reglas diarias de v2 y añade la comparación de réplicas: mismas semillas, pérdida de cierre \(L = \max(0, M - C)\), media, VaR y CVaR con \(\alpha = 0{,}90\). El N por defecto es 40 en escenarios geo y 200 en abstracto; `--replicas 200` deja disponible el N de la formulación. v3 no implementa una política nueva que minimice el CVaR: evalúa políticas que el código ya puede correr.

## Instalación

```bash
git clone https://github.com/mauricio-herrera/piloto-abm-residuos.git
cd piloto-abm-residuos
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -U pip
pip install -r requirements-abm.txt
```

`requirements.txt` en la raíz tiene las mismas dependencias; Streamlit Community Cloud lo lee desde ahí. En local puedes usar cualquiera de los dos archivos.

La carpeta `data/` debe quedar junto a los `.py`. Sin `data/penalolen_demo.yaml` y `data/penalolen_limite.geojson` el escenario Peñalolén demo no corre. El escenario de manzanas requiere además `data/penalolen_manzanas.yaml` y `data/penalolen_manzanas.geojson`.

## Streamlit

```bash
source .venv/bin/activate
streamlit run giro_abm_app.py
```

Abre `http://localhost:8501`. Deja el modelo en **v1** (default), elige **v2** o elige **v3**. Elige el escenario, revisa los supuestos en la barra lateral, ajusta los controles y pulsa **Correr**. En Peñalolén verás el mapa Folium con IDs, rutas de gestores sobre calles, series Plotly, tabla de agentes y descargas CSV/PNG. En **Peñalolén (manzanas censales)** el mapa suma el contorno tenue de las manzanas INE. En ese escenario aparece el selector **Modo de ruteo**: *Heurístico* (el comportamiento anterior) u *Optimizado (OR-Tools VRP)*. En v2, manzanas muestra además cobertura de la muestra, series por materialidad y el interruptor de IRA nueva. En v3, **Correr** lanza la comparación de réplicas y muestra la tabla de media, VaR y CVaR. En Streamlit local, v3 usa el N de siempre (40 en geo, 200 en abstracto). En la demo pública de Community Cloud, v3 parte con pocas réplicas y avisa que el lote grande es para la máquina local. El default del CLI no cambia.

## Despliegue gratuito

1. Entra a https://share.streamlit.io e inicia sesión.
2. Conecta GitHub.
3. Elige el repo `mauricio-herrera/piloto-abm-residuos`.
4. Rama `main`.
5. Archivo `giro_abm_app.py`.
6. Pulsa **Deploy**.

Community Cloud instala `requirements.txt` desde la raíz y lee `.streamlit/config.toml`. La URL pública la asigna la plataforma al terminar el deploy.

## CLI

```bash
source .venv/bin/activate
python3 giro_abm_piloto.py --scenario penalolen_demo --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario penalolen_manzanas --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario penalolen_manzanas --ruteo optimizado --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario abstracto --seed 7 --steps 120 --out ./salida
python3 giro_abm_piloto.py --modelo v2 --scenario penalolen_manzanas --seed 7 --steps 120
python3 giro_abm_piloto.py --modelo v2 --scenario penalolen_manzanas --ira-nueva --frecuencia 3 --seed 7 --steps 120
python3 giro_abm_piloto.py --modelo v3 --scenario penalolen_manzanas --seed 7 --steps 120 --replicas 40 --alpha 0.90 --out ./salida-v3
python3 giro_abm_piloto.py --modelo v3 --scenario abstracto --seed 42 --steps 120 --replicas 200 --out ./salida-v3
```

Opciones: `--modelo` (`v1` por defecto | `v2` | `v3`), `--scenario` (`abstracto` | `penalolen_demo` | `penalolen_manzanas`), `--ruteo` (`heuristico` | `optimizado`, solo manzanas), `--seed`, `--steps`, `--umbral`, `--out`. En v2 y manzanas: `--ira-nueva` y `--frecuencia`. En v3: `--replicas`, `--alpha` y `--workers`. v1 y v2 generan mapa PNG, series PNG, `piloto-resumen.txt` y `piloto-series.csv`. v3 escribe `comparacion-v3.md`, `comparacion-v3.csv` y `comparacion-v3-replicas.csv`. Sin `--modelo`, o con `--modelo v1`, el resultado es el de la versión 1.

## NetLogo

1. Instalar [NetLogo](https://ccl.northwestern.edu/netlogo/) 6.x o 7.x.
2. Abrir `giro-red-captacion.nlogo`.
3. **setup** → **go**.

El modelo NetLogo cubre el escenario abstracto. El escenario georreferenciado de Peñalolén está en la vía Python/Streamlit.

## Escenarios

- **abstracto** — rectángulo ilustrativo 32×32, sin georreferencia. Es el default del CLI.
- **penalolen_demo** — comuna Peñalolén (RM) con polígono OSM, sitios ilustrativos, IDs de agentes y supuestos en YAML. Es el default de Streamlit.
- **penalolen_manzanas** — mismo territorio y ruteo OSM, con hogares, bateas y gestores colocados sobre manzanas censales del Censo 2024 (INE). La generación de cada hogar de la muestra se escala con `n_hog` de su manzana. Admite ruteo heurístico o el modo optimizado OR-Tools.

## Datos

| Archivo | Contenido |
| --- | --- |
| `data/penalolen_demo.yaml` | Parámetros, sitios ilustrativos y supuestos del escenario demo |
| `data/penalolen_manzanas.yaml` | Parámetros y supuestos del escenario con manzanas |
| `data/modelo_v2.yaml` | Supuestos ilustrativos de v2; v1 no lo lee |
| `data/penalolen_limite.geojson` | Límite comunal (OpenStreetMap / Nominatim) |
| `data/penalolen_manzanas.geojson` | Manzanas censales de Peñalolén (Censo 2024, INE), compactadas |
| `data/penalolen_drive.graphml` | Red vial *drive* de OSM, cacheada |

Los sitios PL1, PT1, V01 y V02 son ubicaciones ilustrativas dentro del polígono, no instalaciones oficiales GIRO. El número de hogares del ABM es una muestra espacial, no el censo.

### Fuente de manzanas

Capa pública **Manzanas** del Censo de Población y Vivienda 2024 (INE), servicio ArcGIS:

`https://services.arcgis.com/r7t1P5pnkoOLRdhr/arcgis/rest/services/Microdatos_Censo_2024/FeatureServer/0`

Filtro `CUT=13122` (Peñalolén). Campos conservados: identificador `MANZENT`, distrito, `n_hog`, `n_per`, `n_vp` y `n_vp_ocupada`. En la descarga hay 2 355 manzanas urbanas, 74 510 hogares y 232 654 personas. El GeoJSON del repo redondea coordenadas a 5 decimales y simplifica la geometría (~3 m); se omitieron 2 geometrías vacías tras la compactación. La cartografía INE es referencial y no tiene validez geodésica. No se usó un padrón de viviendas ni microdato de persona.

## Ruteo

En Peñalolén los gestores recorren la red vial OSM hacia hogares, bateas sobre umbral, punto limpio o pretratamiento. El grafo se carga desde `data/penalolen_drive.graphml`. Si falta, el piloto intenta descargarlo (requiere red y `osmnx`) y lo cachea. Si la red no está disponible, los gestores se mueven en línea recta.

En el escenario abstracto el movimiento es en línea recta. En `penalolen_demo` y en el modo por defecto de `penalolen_manzanas` el ruteo heurístico sigue un camino más corto diario sobre la red (`length` en metros).

### Modo optimizado (OR-Tools), solo `penalolen_manzanas`

Cada día el piloto arma las paradas y resuelve un VRP:

- **Paradas:** bateas con nivel ≥ umbral de retiro; una muestra de hogares con kg pendientes (tope `vrp_max_hogares`); depósito en PL1 o PT1, el más cercano por red al gestor. Las bateas bajo umbral no entran al problema.
- **Flota:** un vehículo por gestor. Capacidad = `capacidad_camion`. Tope de paradas (`vrp_max_paradas`) y jornada (`vrp_jornada_min`), con tiempo de servicio por hogar o batea.
- **Viaje:** matriz de distancia (m) y tiempo (s) sobre el grafo *drive* OSM. El tiempo usa `maxspeed` cuando existe; si no, `vrp_velocidad_kmh`.
- **Qué se optimiza:** se minimiza la distancia recorrida. Las paradas son opcionales con penalización de no servicio, así que el solver puede dejar alguna fuera si no cabe en capacidad, jornada o tope de paradas.
- **Meta REP (suave):** la trayectoria de referencia es lineal hasta `meta_anual_kg` en el horizonte. Si los kg conciliados van atrasados, sube la prioridad de bateas más llenas y de hogares en manzanas con más `n_hog`. No es una restricción dura ni un nowcast.
- **Rezago:** las paradas no servidas ruedan al día siguiente y ganan prioridad. En este modo no hay retiro “de patio” instantáneo de bateas.

Las series siguen la cadena recolectado → despacho R → ticket V → conciliado, más desbordes y la brecha respecto de la trayectoria de meta. El mapa muestra el tour diario de cada gestor.

Límites: es un piloto TRL~2, no un plan de ruteo GIRO calibrado. Sitios, tiempos de servicio, jornada y meta son supuestos. El solver usa un límite corto de tiempo y no garantiza el óptimo global.

## Versión 2

v1 no cambia: una categoría agregada, los mismos escenarios, sliders y cadena. v2, apagada por defecto, suma solo esto:

- Tres materialidades genéricas A/B/C, con generación, merma, rechazo y meta en kg ilustrativos.
- Categorías domiciliaria y no domiciliaria. La no domiciliaria parte en cero; un flujo mayor es un supuesto. Sin HORECA, comercio ni industria.
- En `abstracto` y `penalolen_demo`, v2 se limita a materialidades y esas dos categorías.
- En `penalolen_manzanas`, además: canales como etiqueta del kilo (puerta a puerta, IRA/punto limpio, reciclador; punto verde apagado), cobertura de la muestra, frecuencia de salida del gestor, e IRA nueva ilustrativa.
- La frecuencia no cambia la conducta de los hogares.
- Tope ilustrativo de valorizadora y rechazo antes del ticket. Se conserva la merma de pretratamiento.
- Una materialidad solo va a un subconjunto ilustrativo de valorizadoras.
- Heurístico y OR-Tools siguen minimizando distancia.
- Las series muestran kg conciliados por materialidad frente a su meta ilustrativa. No declaran cumplimiento legal.

Fuera de esta versión: sanciones, porcentajes legales, nombres oficiales de materialidad, precios, tarifas, contratos y la plataforma CIRCULAR completa.

## Versión 3

v3 no cambia el default v1 ni los resultados de v2. Añade la evaluación de cola de la formulación CVaR:

- Una réplica es una corrida completa, determinada por escenario, modelo, ruteo, parámetros, horizonte y semilla.
- Semillas \(s_i = s_0 + i - 1\), con \(s_0\) igual a la semilla del escenario salvo que se declare otra.
- Pérdida principal al cierre: \(L^{\Delta} = \max(0, M - C)\), con \(C\) = kg conciliados y \(M\) = meta ilustrativa que el resumen ya usa.
- Se informa también \(L^{\mathrm{tray}}\) y, en políticas v2, el rechazo de valorizadora \(L^{\rho}\).
- Estimadores: media, \(\widehat{\mathrm{VaR}}_{\alpha} = L_{(\lceil \alpha N \rceil)}\) y \(\widehat{\mathrm{CVaR}}_{\alpha}\) = media de las \(\lceil (1-\alpha)N \rceil\) pérdidas más altas. \(\alpha = 0{,}90\).
- N por defecto: 40 en `penalolen_demo` y `penalolen_manzanas`; 200 en abstracto. `--replicas 200` corre el N de la formulación.

Políticas comparadas, con las mismas semillas:

- v1 heurístico
- v2 heurístico
- en manzanas: v1 VRP optimizado, v2 VRP optimizado, y v2 VRP con la prioridad de meta **siempre activa** (los mismos multiplicadores que el VRP ya usa cuando hay atraso)

La política de referencia del VRP sigue minimizando distancia. No se inventaron costos de recolección, otra conducta de hogares ni una regla nueva de destinos. Por eso v3 **no** elige todavía una política que minimice el CVaR de la brecha. Falta, entre otras cosas: un menú de ruteo orientado a kg conciliables, costos por metro/hora/kg rechazado, una regla de destino distinta del barajado actual, y la forma lineal de Rockafellar–Uryasev sobre ese menú.

El VRP con límite corto de tiempo no es bit-reproducible: la misma semilla puede devolver conciliados distintos. El heurístico sí reproduce la trayectoria. Un ranking de CVaR ilustrativo no es una recomendación operativa ni una declaración de cumplimiento.

La tabla de la corrida documentada está en [`docs/comparacion-v3.md`](docs/comparacion-v3.md).

## Limitaciones

- v1: una categoría de material; sin precios ni contratos (L7).
- v2: materialidades A/B/C y metas en kg son supuestos ilustrativos, no datos GIRO ni cifras del DS 12/2020.
- Sin L1/L2/L3; los retardos son reglas piloto, no calibradas con la plataforma GIRO.
- Sitios PL/PT/V de Peñalolén ilustrativos, no oficiales. La IRA nueva PL2 también es ilustrativa.
- En `penalolen_manzanas` los hogares son una muestra; no se simulan los 74 510 hogares censales. La escala usa `n_hog` relativo a la mediana de manzanas ocupadas. La cobertura v2 es cobertura de esa muestra.
- El modo heurístico sigue siendo un camino más corto diario. El modo optimizado es un VRP piloto, no un plan GIRO calibrado ni un óptimo certificado.
- v3 compara políticas ya existentes con media, VaR y CVaR. No implementa la política que minimiza el CVaR ni el aprendizaje por refuerzo.
- NetLogo no replica aún el escenario geo, el VRP, la v2 ni la v3.

## Archivos

| Archivo | Rol |
| --- | --- |
| `giro_abm_app.py` | Interfaz Streamlit |
| `giro_abm_piloto.py` | Modelo v1, CLI y helpers |
| `giro_abm_v2.py` | Extensión v2, y reglas diarias que v3 reutiliza |
| `giro_abm_v3.py` | Comparación de réplicas, VaR y CVaR |
| `data/modelo_v2.yaml` | Supuestos ilustrativos de v2 |
| `giro-red-captacion.nlogo` | Modelo NetLogo (abstracto) |
| `requirements-abm.txt` | Dependencias pip (instalación local) |
| `requirements.txt` | Las mismas dependencias; lo lee Streamlit Community Cloud |
| `.streamlit/config.toml` | Arranque headless de Streamlit |
| `data/` | YAML, GeoJSON comunal, manzanas censales y GraphML de Peñalolén |
| `docs/piloto-penalolen.png` | Captura ilustrativa de la demo en Peñalolén |
| `docs/piloto-penalolen-manzanas.png` | Captura del mapa Folium con manzanas censales |
| `docs/piloto-penalolen-ortools.png` | Captura del modo optimizado OR-Tools |
| `docs/piloto-v2-streamlit.png` | Captura Streamlit de la versión 2 |
| `docs/piloto-v3-streamlit.png` | Captura Streamlit de la comparación v3 |
| `docs/formulacion-matematica.md` | Formulación matemática de las reglas implementadas |
| `docs/formulacion-cvar-v3.md` | Definición de VaR, CVaR y comparación v3 |
| `docs/comparacion-v3.md` | Tabla de la comparación v3 documentada |
| `piloto-abm-residuos.md` | Notas del piloto |
| `plan-mejoras-tlr2.md` | Plan del sprint TRL~2 |
| `LICENSE` | MIT |

## Licencia

MIT. Ver `LICENSE`.
