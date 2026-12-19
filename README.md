# Piloto ABM — Red de captación de residuos (GIRO / Ley REP)

![Demo Streamlit del escenario Peñalolén](docs/piloto-penalolen.png)

*Captura ilustrativa de Streamlit: escenario Peñalolén con mapa Folium, IDs de agentes y rutas de gestores sobre calles OSM.*

![Mapa Folium de Peñalolén con manzanas censales](docs/piloto-penalolen-manzanas.png)

*Captura del escenario Peñalolén (manzanas censales): contornos de manzanas INE 2024, IDs de agentes y rutas OSM.*

Demo conceptual TRL~2 de simulación basada en agentes para la red municipal/territorial de captación de reciclables. El material entra por rutas de gestores, compras a recicladores y entrega voluntaria a bateas o puntos limpios; se acopia y pretrata; se despacha a valorizadoras. Solo los kilos conciliados (despacho R y ticket V) avanzan la meta REP, con retardo de información.

No es el entregable FONDEF completo (L1–L8). Los números del escenario Peñalolén son supuestos documentados, no datos auditados de la plataforma GIRO.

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

Abre `http://localhost:8501`. Elige el escenario, revisa los supuestos en la barra lateral, ajusta los controles y pulsa **Correr**. En Peñalolén verás el mapa Folium con IDs, rutas de gestores sobre calles, series Plotly, tabla de agentes y descargas CSV/PNG. En **Peñalolén (manzanas censales)** el mapa suma el contorno tenue de las manzanas INE.

## CLI

```bash
source .venv/bin/activate
python3 giro_abm_piloto.py --scenario penalolen_demo --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario penalolen_manzanas --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario abstracto --seed 7 --steps 120 --out ./salida
```

Opciones: `--scenario` (`abstracto` | `penalolen_demo` | `penalolen_manzanas`), `--seed`, `--steps`, `--umbral`, `--out`. Genera mapa PNG, series PNG, `piloto-resumen.txt` y `piloto-series.csv`.

## NetLogo

1. Instalar [NetLogo](https://ccl.northwestern.edu/netlogo/) 6.x o 7.x.
2. Abrir `giro-red-captacion.nlogo`.
3. **setup** → **go**.

El modelo NetLogo cubre el escenario abstracto. El escenario georreferenciado de Peñalolén está en la vía Python/Streamlit.

## Escenarios

- **abstracto** — rectángulo ilustrativo 32×32, sin georreferencia. Es el default del CLI.
- **penalolen_demo** — comuna Peñalolén (RM) con polígono OSM, sitios ilustrativos, IDs de agentes y supuestos en YAML. Es el default de Streamlit.
- **penalolen_manzanas** — mismo territorio y ruteo OSM, con hogares, bateas y gestores colocados sobre manzanas censales del Censo 2024 (INE). La generación de cada hogar de la muestra se escala con `n_hog` de su manzana.

## Datos

| Archivo | Contenido |
| --- | --- |
| `data/penalolen_demo.yaml` | Parámetros, sitios ilustrativos y supuestos del escenario demo |
| `data/penalolen_manzanas.yaml` | Parámetros y supuestos del escenario con manzanas |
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

El ruteo es un camino más corto diario sobre la red (`length` en metros), no un tour VRP. En el escenario abstracto el movimiento es en línea recta.

## Limitaciones

- Una categoría de material; sin precios ni contratos (L7).
- Sin L1/L2/L3; los retardos son reglas piloto, no calibradas con la plataforma GIRO.
- Sitios PL/PT/V de Peñalolén ilustrativos, no oficiales.
- En `penalolen_manzanas` los hogares son una muestra; no se simulan los 74 510 hogares censales. La escala usa `n_hog` relativo a la mediana de manzanas ocupadas.
- El ruteo sigue siendo un camino más corto diario, no un tour VRP por manzana.
- NetLogo no replica aún el escenario geo.

## Archivos

| Archivo | Rol |
| --- | --- |
| `giro_abm_app.py` | Interfaz Streamlit |
| `giro_abm_piloto.py` | Modelo, CLI y helpers |
| `giro-red-captacion.nlogo` | Modelo NetLogo (abstracto) |
| `requirements-abm.txt` | Dependencias pip |
| `data/` | YAML, GeoJSON comunal, manzanas censales y GraphML de Peñalolén |
| `docs/piloto-penalolen.png` | Captura ilustrativa de la demo en Peñalolén |
| `docs/piloto-penalolen-manzanas.png` | Captura del mapa Folium con manzanas censales |
| `piloto-abm-residuos.md` | Notas del piloto |
| `plan-mejoras-tlr2.md` | Plan del sprint TRL~2 |
| `LICENSE` | MIT |

## Licencia

MIT. Ver `LICENSE`.
