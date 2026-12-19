# Piloto ABM — Red de captación de residuos (GIRO / Ley REP)

![Demo Streamlit del escenario Peñalolén](docs/piloto-penalolen.png)

*Captura ilustrativa de Streamlit: escenario Peñalolén con mapa Folium, IDs de agentes y rutas de gestores sobre calles OSM.*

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

La carpeta `data/` debe quedar junto a los `.py`. Sin `data/penalolen_demo.yaml` y `data/penalolen_limite.geojson` el escenario Peñalolén no corre.

## Streamlit

```bash
source .venv/bin/activate
streamlit run giro_abm_app.py
```

Abre `http://localhost:8501`. Elige el escenario, revisa los supuestos en la barra lateral, ajusta los controles y pulsa **Correr**. En Peñalolén verás el mapa Folium con IDs, rutas de gestores sobre calles, series Plotly, tabla de agentes y descargas CSV/PNG.

## CLI

```bash
source .venv/bin/activate
python3 giro_abm_piloto.py --scenario penalolen_demo --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario abstracto --seed 7 --steps 120 --out ./salida
```

Opciones: `--scenario` (`abstracto` | `penalolen_demo`), `--seed`, `--steps`, `--umbral`, `--out`. Genera mapa PNG, series PNG, `piloto-resumen.txt` y `piloto-series.csv`.

## NetLogo

1. Instalar [NetLogo](https://ccl.northwestern.edu/netlogo/) 6.x o 7.x.
2. Abrir `giro-red-captacion.nlogo`.
3. **setup** → **go**.

El modelo NetLogo cubre el escenario abstracto. El escenario georreferenciado de Peñalolén está en la vía Python/Streamlit.

## Escenarios

- **abstracto** — rectángulo ilustrativo 32×32, sin georreferencia. Es el default del CLI.
- **penalolen_demo** — comuna Peñalolén (RM) con polígono OSM, sitios ilustrativos, IDs de agentes y supuestos en YAML. Es el default de Streamlit.

## Datos

| Archivo | Contenido |
| --- | --- |
| `data/penalolen_demo.yaml` | Parámetros, sitios ilustrativos y supuestos del escenario |
| `data/penalolen_limite.geojson` | Límite comunal (OpenStreetMap / Nominatim) |
| `data/penalolen_drive.graphml` | Red vial *drive* de OSM, cacheada |

Los sitios PL1, PT1, V01 y V02 son ubicaciones ilustrativas dentro del polígono, no instalaciones oficiales GIRO. El número de hogares del ABM es una muestra espacial, no el censo.

## Ruteo

En Peñalolén los gestores recorren la red vial OSM hacia hogares, bateas sobre umbral, punto limpio o pretratamiento. El grafo se carga desde `data/penalolen_drive.graphml`. Si falta, el piloto intenta descargarlo (requiere red y `osmnx`) y lo cachea. Si la red no está disponible, los gestores se mueven en línea recta.

El ruteo es un camino más corto diario sobre la red (`length` en metros), no un tour VRP. En el escenario abstracto el movimiento es en línea recta.

## Limitaciones

- Una categoría de material; sin precios ni contratos (L7).
- Sin L1/L2/L3; los retardos son reglas piloto, no calibradas con la plataforma GIRO.
- Sitios PL/PT/V de Peñalolén ilustrativos, no oficiales.
- Sin manzanas censales.
- NetLogo no replica aún el escenario geo.

## Archivos

| Archivo | Rol |
| --- | --- |
| `giro_abm_app.py` | Interfaz Streamlit |
| `giro_abm_piloto.py` | Modelo, CLI y helpers |
| `giro-red-captacion.nlogo` | Modelo NetLogo (abstracto) |
| `requirements-abm.txt` | Dependencias pip |
| `data/` | YAML, GeoJSON y GraphML de Peñalolén |
| `docs/piloto-penalolen.png` | Captura ilustrativa de la demo en Peñalolén |
| `piloto-abm-residuos.md` | Notas del piloto |
| `plan-mejoras-tlr2.md` | Plan del sprint TRL~2 |
| `LICENSE` | MIT |

## Licencia

MIT. Ver `LICENSE`.
