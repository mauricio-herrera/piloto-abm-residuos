# Piloto ABM — Red de captación de residuos (GIRO / Ley REP)

Concept pilot / demo TRL~2 de simulación basada en agentes para la red municipal/territorial del borrador FONDEF *Ideas científicas y de ingeniería… plataforma de operación de GIRO* (dic. 2026).

## Qué representa el modelo

Material reciclable entra por **rutas de gestores**, **compras a recicladores** y **entrega voluntaria** a bateas/puntos limpios; se acopia y pretrata; se despacha a **valorizadoras**; solo los kilos **conciliados** (despacho R ↔ ticket V) avanzan la **meta REP**, con retardo de información.

Escenarios:

- **abstracto** — rectángulo ilustrativo (piloto original).
- **penalolen_demo** — comuna Peñalolén (RM) con polígono OSM, sitios ilustrativos, IDs de agentes, ruteo de gestores sobre la red vial OSM y supuestos documentados en YAML.
- **penalolen_manzanas** — Peñalolén con hogares y captación sobre manzanas censales INE 2024; generación de la muestra escalada por `n_hog`. Ruteo heurístico por defecto, o modo **optimizado** OR-Tools.

No es el entregable FONDEF completo (L1–L8).

## Actores y reglas (PDF)

| Actor | ID | En el piloto |
| --- | --- | --- |
| Hogares | H### | Generan kg/día; entregan a gestores, bateas o PL |
| Gestores de base | G## | En Peñalolén recorren calles OSM hacia hogares, bateas, PL o PT; en abstracto, línea recta |
| Recicladores | R## | Venden a pretratamiento |
| Bateas | B## | Nivel a ojo ruidoso; retiro por umbral |
| Punto limpio | PL1 | Acopio → despacho a PT |
| Pretratamiento | PT1 | Capacidad diaria, merma, despacho R |
| Valorizadoras | V## | Ticket V con retardo |
| Meta REP | — | Solo kg conciliados |

## Cómo correrlo

### Opción A — Streamlit (recomendada)

```bash
cd /ruta/a/docs
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -U pip
pip install -r requirements-abm.txt
streamlit run giro_abm_app.py
```

Abre `http://localhost:8501`. Elige **Peñalolén (demo)**, revisa supuestos en la sidebar, ajusta sliders y pulsa **Correr**. Verás mapa Folium con IDs, **rutas de gestores sobre calles**, series Plotly, tabla de agentes y botones de descarga CSV/PNG. En **Peñalolén (manzanas censales)** elige **Heurístico** u **Optimizado (OR-Tools VRP)** y pulsa **Correr**.

**Importante:** en este repo la carpeta `data/` queda junto a los `.py`. Sin `data/penalolen_demo.yaml` y `data/penalolen_limite.geojson` el menú sigue mostrando Peñalolén, pero la app avisa con error en español y no corre ese escenario. `penalolen_manzanas` requiere además `data/penalolen_manzanas.yaml` y `data/penalolen_manzanas.geojson`. El grafo `data/penalolen_drive.graphml` permite ruteo sin descargar OSM; si falta, el piloto intenta bajarlo (requiere red y osmnx) o vuelve a línea recta.

### Opción B — NetLogo

1. Instalar [NetLogo](https://ccl.northwestern.edu/netlogo/) 6.x o 7.x.
2. Abrir `giro-red-captacion.nlogo`.
3. **setup** → **go**. (El escenario Peñalolén geo está en la vía Python/Streamlit.)

### Opción C — CLI Python

```bash
cd /ruta/a/docs
source .venv/bin/activate
python3 giro_abm_piloto.py --scenario penalolen_demo --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario penalolen_manzanas --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario penalolen_manzanas --ruteo optimizado --seed 7 --steps 120
python3 giro_abm_piloto.py --scenario abstracto --seed 7 --steps 120 --out ./salida
```

Genera mapa PNG, series PNG, `piloto-resumen.txt` y `piloto-series.csv`. `--ruteo optimizado` solo aplica a `penalolen_manzanas`.

## Ruteo optimizado (OR-Tools)

En el escenario de manzanas, el modo optimizado resuelve cada día un VRP:

- Paradas diarias: bateas sobre el umbral de retiro, una muestra de hogares con material pendiente, y depósito en PL1 o PT1. Se omiten bateas bajo umbral.
- Un vehículo por gestor, con capacidad del camión, tope de paradas o jornada, y tiempo de servicio por parada.
- La matriz de distancia y tiempo sale de la red vial OSM (`length` y `maxspeed` cuando existe).
- Se minimiza distancia; las paradas pueden quedar sin servir si no caben en las restricciones.
- Meta REP suave: si los kg conciliados van atrasados respecto de una trayectoria lineal, se prefieren bateas más llenas y manzanas con más hogares.
- Lo no servido rueda al día siguiente.

Sigue siendo un piloto, no un plan GIRO calibrado. El modo heurístico (camino más corto diario) se mantiene, igual que `abstracto` y `penalolen_demo`.

## Qué demuestra

- Cadena **recolectado → R → V → conciliado** con brecha de información hacia la meta.
- Retiros/desbordes de bateas con umbral visual ruidoso.
- Capacidad y merma de pretratamiento.
- En Peñalolén: agentes y sitios **dentro del polígono comunal**, con IDs visibles.
- Gestores se desplazan por la red vial OSM; el mapa Folium destaca 2–3 rutas de ejemplo con color, inicio/fin y leyenda (p. ej. `G01: hogar H064 → PL1`).
- En modo optimizado el mapa muestra el tour diario OR-Tools y las series incluyen desbordes y brecha respecto de la trayectoria de meta.

## Limitaciones

- Una categoría de material; sin precios/contratos (L7).
- Sin L1/L2/L3; retardos son reglas piloto.
- Sitios PL/PT/V de Peñalolén son **ilustrativos**, no oficiales GIRO.
- En `penalolen_manzanas` la muestra ABM no replica el padrón completo de hogares; la generación se escala con `n_hog` de cada manzana.
- El ruteo heurístico es un camino más corto diario. El VRP OR-Tools es un piloto con supuestos de jornada y servicio, no un plan GIRO calibrado.
- NetLogo no replica aún el escenario geo ni el VRP.

## Archivos

| Archivo | Rol |
| --- | --- |
| `giro_abm_app.py` | Streamlit (escenario, Folium, Plotly, export) |
| `giro_abm_piloto.py` | Modelo + CLI + helpers |
| `data/penalolen_demo.yaml` | Escenario demo + supuestos |
| `data/penalolen_manzanas.yaml` | Escenario con manzanas + supuestos |
| `data/penalolen_limite.geojson` | Límite comunal OSM/Nominatim |
| `data/penalolen_manzanas.geojson` | Manzanas Censo 2024 INE (compactas) |
| `data/penalolen_drive.graphml` | Red vial drive OSM cacheada |
| `requirements-abm.txt` | Dependencias pip (`ortools` para el modo optimizado) |
| `docs/piloto-penalolen-ortools.png` | Captura Streamlit del modo optimizado |
| `plan-mejoras-tlr2.md` | Plan del sprint |
| `giro-red-captacion.nlogo` | Modelo NetLogo (abstracto) |
| `../media/` | Capturas de verificación |
