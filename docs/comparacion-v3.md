# Comparación v3: media, VaR y CVaR de la brecha de meta

Pérdida principal de cada réplica: LΔ = max(0, M − C) al cierre.
Los kg conciliados son contexto. Un CVaR más bajo no declara cumplimiento legal.

- Escenario: `penalolen_manzanas` (Peñalolén (manzanas censales))
- Horizonte: 120 días
- N: 40 (la formulación propone 200; 200 queda como opción `--replicas 200`)
- α: 0.90
- Semillas: 7 … 46 (`s_i = s_0 + i - 1`)
- IRA nueva: no
- Comando: `python3 giro_abm_piloto.py --modelo v3 --scenario penalolen_manzanas --seed 7 --steps 120 --replicas 40 --alpha 0.90 --workers 4`

N = 40 porque 200 réplicas de manzanas con VRP no caben en un tiempo razonable: una réplica VRP de 120 días tarda del orden de 30 s, y el lote compara cinco políticas.

## Verificación previa de v1 y v2

Antes y después del cambio, v1 seed 7, 120 días, ruteo heurístico:

| Escenario | kg conciliados |
| --- | ---: |
| abstracto | 9819.2 |
| penalolen_demo | 12984.4 |
| penalolen_manzanas | 14811.6 |

Los CSV y resúmenes de esas tres corridas coinciden byte a byte con la medición previa. v2 seed 7, 120 días, también coincide: abstracto 9353.3 kg, `penalolen_demo` 12337.7 kg, `penalolen_manzanas` heurístico 13908.8 kg.

En este lote, la réplica heurística de semilla 7 repite 14811.6 kg (v1) y 13908.8 kg (v2).

## LΔ de incumplimiento ilustrativo de la meta conciliada

| Política | Media LΔ (kg) | VaR α (kg) | CVaR α (kg) | Media C (kg) | Media brecha con signo (kg) | Fracción LΔ = 0 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 heurístico | 0.0 | 0.0 | 0.0 | 14820.3 | -2820.3 | 1.00 |
| v2 heurístico | 0.0 | 0.0 | 0.0 | 13980.0 | -1980.0 | 1.00 |
| v1 VRP optimizado | 2160.6 | 4683.3 | 4709.9 | 10457.2 | 1542.8 | 0.40 |
| v2 VRP optimizado | 2466.3 | 5080.5 | 5112.2 | 9872.2 | 2127.8 | 0.28 |
| v2 VRP, prioridad de meta siempre activa | 2497.8 | 5076.9 | 5087.9 | 9864.4 | 2135.6 | 0.25 |

Con N = 40 y α = 0,90, el VaR es la pérdida número 36 al ordenar de menor a mayor, y el CVaR es la media de las 4 réplicas peores.

## L trayectoria (informe complementario)

| Política | Media L tray (kg) | VaR α (kg) | CVaR α (kg) |
| --- | ---: | ---: | ---: |
| v1 heurístico | 887.3 | 966.8 | 985.3 |
| v2 heurístico | 918.9 | 957.1 | 994.4 |
| v1 VRP optimizado | 2567.1 | 4683.3 | 4709.9 |
| v2 VRP optimizado | 2780.6 | 5080.5 | 5112.2 |
| v2 VRP, prioridad de meta siempre activa | 2787.1 | 5076.9 | 5087.9 |

En las políticas heurísticas, LΔ de cierre es 0 en las 40 réplicas, pero L tray sigue siendo positiva: hubo atraso respecto de la trayectoria lineal durante el horizonte, y el cierre quedó por encima de la meta ilustrativa.

## Lρ rechazo de valorizadora (solo políticas v2)

| Política | Media rechazo (kg) | VaR α (kg) | CVaR α (kg) |
| --- | ---: | ---: | ---: |
| v1 heurístico | — | — | — |
| v2 heurístico | 818.2 | 822.9 | 823.6 |
| v1 VRP optimizado | — | — | — |
| v2 VRP optimizado | 576.1 | 832.3 | 834.7 |
| v2 VRP, prioridad de meta siempre activa | 576.2 | 832.0 | 835.4 |

El rechazo medio es menor en las políticas VRP, coherente con menos kg despachados. No se combina con LΔ: faltan costos.

## Lectura

- En este lote ilustrativo, las políticas heurísticas cierran las 40 réplicas con LΔ = 0. Las políticas VRP tienen CVaR de LΔ del orden de 4 700–5 100 kg. El VRP no retira bateas “de patio”; las no servidas quedan para el día siguiente. Esa diferencia de regla ya existía.
- La variante «prioridad de meta siempre activa» casi no cambia el CVaR respecto del VRP v2 con prioridad `auto` (5087.9 frente a 5112.2 kg). No es una política que minimice el CVaR.
- La política de referencia del VRP sigue minimizando distancia. El heurístico es una referencia adicional.
- El VRP con límite corto de tiempo (`vrp_time_limit_ms`) no es bit-reproducible: la misma semilla puede devolver conciliados distintos entre corridas. El heurístico sí reproduce la trayectoria.
- Estas cifras comparan políticas bajo los supuestos del piloto. No son un resultado de GIRO ni una declaración de cumplimiento.

## Qué falta para una política que minimice el CVaR

- Un menú explícito de reglas de ruteo orientadas a kg que aún pueden conciliarse antes del cierre, distinto de minimizar distancia.
- Costos por metro, por hora o por kg rechazado. Sin ellos, minimizar solo el CVaR de la brecha puede alargar rutas o saturar un destino.
- Una regla de destino entre valorizadoras permitidas distinta del barajado actual, si esa elección cambiara espera, rechazo y tickets.
- La forma lineal de Rockafellar–Uryasev sobre un menú ya simulado, una vez exista ese menú de políticas CVaR.
- Aprendizaje por refuerzo: estado, acción, recompensa y validación con semillas distintas de las de entrenamiento.
