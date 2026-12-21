# Piloto ABM — Red de captación de residuos (GIRO / Ley REP)

![Demo Streamlit del escenario Peñalolén](docs/piloto-penalolen.png)

*Captura ilustrativa de Streamlit: escenario Peñalolén con mapa Folium, IDs de agentes y rutas de gestores sobre calles OSM.*

![Mapa Folium de Peñalolén con manzanas censales](docs/piloto-penalolen-manzanas.png)

*Captura del escenario Peñalolén (manzanas censales): contornos de manzanas INE 2024, IDs de agentes y rutas OSM.*

![Streamlit del modo optimizado OR-Tools en manzanas](docs/piloto-penalolen-ortools.png)

*Captura del modo optimizado: tours diarios OR-Tools sobre la red OSM, con depósito en PL1 o PT1.*

![Streamlit de la versión 2 en manzanas](docs/piloto-v2-streamlit.png)

*Captura de v2 en Peñalolén (manzanas): materialidades A/B/C, cobertura de la muestra y supuestos ilustrativos. No declara cumplimiento legal.*

Demo conceptual TRL~2 de simulación basada en agentes para la red municipal/territorial de captación de reciclables. El material entra por rutas de gestores, compras a recicladores y entrega voluntaria a bateas o puntos limpios; se acopia y pretrata; se despacha a valorizadoras. Solo los kilos conciliados (despacho R y ticket V) avanzan la meta REP, con retardo de información.

No es el entregable FONDEF completo (L1–L8) ni la plataforma CIRCULAR. Los números del escenario Peñalolén son supuestos documentados, no datos auditados de la plataforma GIRO.

La formulación matemática de las reglas implementadas (v1, ruteo y v2) está en [`docs/formulacion-matematica.md`](docs/formulacion-matematica.md).

La versión por defecto es **v1**. La **v2** se activa con `--modelo v2` o con el selector de Streamlit. v2 suma materialidades genéricas A/B/C, categorías domiciliaria y no domiciliaria, y en manzanas canales, cobertura de la muestra, frecuencia e IRA ilustrativa. Esos números están en `data/modelo_v2.yaml`: son supuestos, no datos GIRO ni cifras del DS 12/2020, y no declaran cumplimiento legal.

## Instalación

```bash
git clone https://github.com/mauricio-herrera/piloto-abm-residuos.git
cd piloto-abm-residuos
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -U pip
pip install -r requirements-abm.txt
```

La carpeta `data/` debe quedar junto a los `.py`. Sin `data/penalolen_demo.yaml` y `data/penalolen_limite.geojson` el escenario Peñalolén demo no corre. El escenario de manzanas requiere además `data/penalolen_manzanas.yaml` y `data/penalolen_manzanas.geojson`.

## Streamlit

```bash
source .venv/bin/activate
streamlit run giro_abm_app.py
```

Abre `http://localhost:8501`. Deja el modelo en **v1** (default) o elige **v2**. Elige el escenario, revisa los supuestos en la barra lateral, ajusta los controles y pulsa **Correr**. En Peñalolén verás el mapa Folium con IDs, rutas de gestores sobre calles, series Plotly, tabla de agentes y descargas CSV/PNG. En **Peñalolén (manzanas censales)** el mapa suma el contorno tenue de las manzanas INE. En ese escenario aparece el selector **Modo de ruteo**: *Heurístico* (el comportamiento anterior) u *Optimizado (OR-Tools VRP)*. En v2, manzanas muestra además cobertura de la muestra, series por materialidad y el interruptor de IRA nueva.

## CLI

```bash
source .venv/bin/activate
python3 giro_abm_piloto.py --scenario penalolen_demo --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario penalolen_manzanas --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario penalolen_manzanas --ruteo optimizado --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario abstracto --seed 7 --steps 120 --out ./salida
python3 giro_abm_piloto.py --modelo v2 --scenario penalolen_manzanas --seed 7 --steps 120
python3 giro_abm_piloto.py --modelo v2 --scenario penalolen_manzanas --ira-nueva --frecuencia 3 --seed 7 --steps 120
```

Opciones: `--modelo` (`v1` por defecto | `v2`), `--scenario` (`abstracto` | `penalolen_demo` | `penalolen_manzanas`), `--ruteo` (`heuristico` | `optimizado`, solo manzanas), `--seed`, `--steps`, `--umbral`, `--out`. En v2 y manzanas: `--ira-nueva` y `--frecuencia`. Genera mapa PNG, series PNG, `piloto-resumen.txt` y `piloto-series.csv`. Sin `--modelo`, o con `--modelo v1`, el resultado es el de la versión 1.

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

## Limitaciones

- v1: una categoría de material; sin precios ni contratos (L7).
- v2: materialidades A/B/C y metas en kg son supuestos ilustrativos, no datos GIRO ni cifras del DS 12/2020.
- Sin L1/L2/L3; los retardos son reglas piloto, no calibradas con la plataforma GIRO.
- Sitios PL/PT/V de Peñalolén ilustrativos, no oficiales. La IRA nueva PL2 también es ilustrativa.
- En `penalolen_manzanas` los hogares son una muestra; no se simulan los 74 510 hogares censales. La escala usa `n_hog` relativo a la mediana de manzanas ocupadas. La cobertura v2 es cobertura de esa muestra.
- El modo heurístico sigue siendo un camino más corto diario. El modo optimizado es un VRP piloto, no un plan GIRO calibrado ni un óptimo certificado.
- NetLogo no replica aún el escenario geo, el VRP ni la v2.

## Archivos

| Archivo | Rol |
| --- | --- |
| `giro_abm_app.py` | Interfaz Streamlit |
| `giro_abm_piloto.py` | Modelo v1, CLI y helpers |
| `giro_abm_v2.py` | Extensión v2, solo si el interruptor está activo |
| `data/modelo_v2.yaml` | Supuestos ilustrativos de v2 |
| `giro-red-captacion.nlogo` | Modelo NetLogo (abstracto) |
| `requirements-abm.txt` | Dependencias pip |
| `data/` | YAML, GeoJSON comunal, manzanas censales y GraphML de Peñalolén |
| `docs/piloto-penalolen.png` | Captura ilustrativa de la demo en Peñalolén |
| `docs/piloto-penalolen-manzanas.png` | Captura del mapa Folium con manzanas censales |
| `docs/piloto-penalolen-ortools.png` | Captura del modo optimizado OR-Tools |
| `docs/piloto-v2-streamlit.png` | Captura Streamlit de la versión 2 |
| `docs/formulacion-matematica.md` | Formulación matemática de las reglas implementadas |
| `piloto-abm-residuos.md` | Notas del piloto |
| `plan-mejoras-tlr2.md` | Plan del sprint TRL~2 |
| `LICENSE` | MIT |

## Licencia

MIT. Ver `LICENSE`.
