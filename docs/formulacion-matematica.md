# Formulación matemática del piloto ABM de residuos

Este texto formaliza las reglas que ejecuta el código del piloto. Cada ecuación, umbral, sorteo o supuesto corresponde a una regla implementada en `giro_abm_piloto.py`, `giro_abm_v2.py`, `giro_abm_v3.py`, `giro_abm_app.py`, los YAML de `data/` y el README. Si una regla es un sorteo, un umbral o un supuesto, se escribe así.

La versión por defecto es **v1**. La **v2** es opcional. La **v3** es opcional y evalúa réplicas; no reemplaza las reglas diarias de v2. Los números son ilustrativos: no son datos de la plataforma GIRO ni cifras del DS N.º 12/2020, y no declaran cumplimiento legal.

Fuentes leídas: commit de referencia `2ea1025` o posterior en `main` del repositorio `mauricio-herrera/piloto-abm-residuos`, y la implementación v3 de la comparación de réplicas.

---

## 1. Propósito y alcance

El piloto es una demo conceptual de simulación basada en agentes (TRL~2) de una red de captación de reciclables. El material entra por rutas de gestores, compras a recicladores y entrega voluntaria a bateas o puntos limpios; se acopia y pretrata; se despacha a valorizadoras. Solo los kilos conciliados, con un retardo de información, avanzan una meta ilustrativa en kg.

Alcance de esta formulación:

- Escenarios del código: `abstracto`, `penalolen_demo` y `penalolen_manzanas`.
- Modelo **v1** por defecto (`--modelo v1`, o sin `--modelo`). Una categoría agregada de material.
- Modelo **v2** opcional (`--modelo v2`). Suma materialidades genéricas A/B/C y categorías domiciliaria y no domiciliaria; en `penalolen_manzanas` suma además canales como etiqueta del kilo, cobertura de la muestra, frecuencia de salida del gestor e IRA nueva ilustrativa.
- Modelo **v3** opcional (`--modelo v3`). Conserva las reglas diarias de v2 y compara réplicas con media, VaR y CVaR de la pérdida de cierre \(L^{\Delta} = \max(0, M - C)\).
- Ruteo heurístico (camino más corto diario) y, solo en `penalolen_manzanas`, un VRP diario OR-Tools.

Fuera de alcance: el entregable FONDEF completo, la plataforma CIRCULAR, el modelo NetLogo (cubre el escenario abstracto y no replica el geo, el VRP ni la v2) y cualquier cifra oficial de metas, coberturas o sanciones.

Los parámetros de `data/penalolen_demo.yaml`, `data/penalolen_manzanas.yaml` y `data/modelo_v2.yaml` son supuestos documentados. v1 no lee `data/modelo_v2.yaml`. v2 lo lee solo si el interruptor `--modelo v2` está activo, y no reinterpreta el YAML del escenario. v3 reutiliza esas mismas lecturas cuando corre una política v2.

Valores ilustrativos de los YAML de escenario Peñalolén (no calibrados):

| Parámetro | `penalolen_demo` / `penalolen_manzanas` | Abstracto (defaults de `Params`) |
| --- | --- | --- |
| Semilla | 7 | 42 |
| Horizonte (días) | 120 | 120 |
| Hogares de la muestra | 100 | 80 |
| Gestores | 5 | 4 |
| Recicladores | 3 | 3 |
| Bateas | 6 | 5 |
| Valorizadoras | 2 (sitios del YAML) | 2 |
| Umbral de retiro (%) | 75 | 75 |
| Capacidad de batea (kg) | 200 | 150 |
| Capacidad de camión (kg) | 100 | 80 |
| Capacidad de pretratamiento (kg/día) | 150 | 100 |
| Generación base (kg/hogar·día) | 0,6 | 0,8 |
| Fracción de merma | 0,08 | 0,08 |
| Meta ilustrativa (kg) | 12 000 | 8 000 |
| Retardo de conciliación (días) | 7 | 7 |
| Retardo de ticket V (días) | 3 | 3 |

En Streamlit, el CLI y los controles de la interfaz pueden sustituir semilla, horizonte, umbral, meta, capacidades, merma, retardos y tamaños de muestra. Esas sustituciones cambian parámetros; no cambian las reglas de esta formulación.

---

## 2. Definiciones

### 2.1 Tiempo, horizonte y semilla

El reloj es discreto. El índice de día es \(t \in \{0,1,\ldots,T-1\}\), donde \(T\) es el horizonte en días (`horizonte_dias`, o `--steps` en el CLI). Al iniciar la corrida, \(t = 0\). Cada paso ejecuta las reglas del día y luego incrementa \(t\).

La semilla \(s\) (`seed`) inicializa un generador `random.Random(s)`. Toda la aleatoriedad del modelo usa ese generador, en el orden en que el código la consume. Con la misma semilla, los mismos parámetros y el mismo escenario, la corrida es reproducible.

La trayectoria lineal de referencia de la meta, usada en las series y en la prioridad suave del VRP, es

\[
M^{\mathrm{tray}}(t) = M \cdot \min\Bigl(1, \frac{t+1}{\max(1,T)}\Bigr),
\]

donde \(M\) es `meta_anual_kg`. La brecha es

\[
\Delta^{\mathrm{meta}}(t) = M^{\mathrm{tray}}(t) - C(t),
\]

con \(C(t)\) los kg conciliados acumulados al registrar el día \(t\).

### 2.2 Conjuntos e índices

| Símbolo | Conjunto | Identificadores del código |
| --- | --- | --- |
| \(\mathcal{H}\) | Hogares de la muestra | `H001`, `H002`, … |
| \(\mathcal{G}\) | Gestores | `G01`, `G02`, … |
| \(\mathcal{R}\) | Recicladores | `R01`, `R02`, … |
| \(\mathcal{B}\) | Bateas | `B01`, `B02`, … |
| \(\mathcal{V}\) | Valorizadoras | `V01`, `V02`, … |
| \(\mathrm{PL1}\) | Punto limpio | un sitio |
| \(\mathrm{PT1}\) | Pretratamiento | un sitio |
| \(\mathcal{Z}\) | Manzanas censales, solo en `penalolen_manzanas` | `MANZENT` |

Índices: \(h \in \mathcal{H}\), \(g \in \mathcal{G}\), \(r \in \mathcal{R}\), \(b \in \mathcal{B}\), \(v \in \mathcal{V}\).

En v2 se agregan:

- materialidades \(\mathcal{M} = \{A,B,C\}\) (o los `id` leídos de `data/modelo_v2.yaml`);
- categorías \(\mathcal{C} = \{\text{domiciliaria},\ \text{no domiciliaria}\}\);
- un segundo punto de recepción \(\mathrm{PL2}\), solo si la IRA nueva está activa en `penalolen_manzanas`.

### 2.3 Estados

Estado de un hogar \(h\) en el día \(t\):

- posición \((x_h, y_h)\);
- kg pendientes \(q_h(t) \ge 0\) (`kg_pendiente`);
- en manzanas: identificador de manzana, \(n_{\mathrm{hog}}\), \(n_{\mathrm{per}}\) y factor de generación \(\phi_h\).

Estado de un gestor \(g\):

- posición \((x_g, y_g)\);
- carga \(L_g(t) \ge 0\) (`carga_kg`);
- ruta del día (geometría y destino).

Estado de un reciclador \(r\): stock \(S_r(t) \ge 0\).

Estado de una batea \(b\):

- nivel porcentual \(n_b(t)\), que el código acota en \([0, 110]\) antes de contar desborde y luego recorta a \(100\) si hubo desborde;
- capacidad \(K_b\) (`capacidad_kg`, igual a `capacidad_batea`);
- tasa de llenado propia \(\tau_b\), sorteada al inicio.

Estado del punto limpio: stock \(P(t)\). En v2 con IRA nueva hay también \(P_2(t)\) en \(\mathrm{PL2}\).

Estado del pretratamiento: stock de patio \(W(t)\) y capacidad diaria \(K_{\mathrm{PT}}\).

Estado de una valorizadora \(v\): cola de lotes pendientes de ticket y kg recibidos acumulados.

Contadores acumulados del sistema (v1):

- \(R^{\mathrm{col}}(t)\): kg recolectados;
- \(R^{\mathrm{desp}}(t)\): kg de despacho R;
- \(R^{V}(t)\): kg de tickets V;
- \(C(t)\): kg conciliados;
- merma, desbordes, retiros de batea y compras a recicladores.

En v2 cada uno de esos acopios lleva, además, un mix por categoría y materialidad (sección 5).

### 2.4 Parámetros

Parámetros de `Params` usados por la dinámica:

| Símbolo | Campo | Rol |
| --- | --- | --- |
| \(N_H, N_G, N_R, N_B\) | `n_hogares`, `n_gestores`, `n_recicladores`, `n_bateas` | Tamaños |
| \(\bar q\) | `generacion_hogar_dia` | Tasa base de generación |
| \(\theta\) | `umbral_retiro` | Umbral de retiro de bateas, en % |
| \(K_b\) | `capacidad_batea` | Capacidad de cada batea |
| \(K_G\) | `capacidad_camion` | Capacidad del gestor |
| \(K_{\mathrm{PT}}\) | `capacidad_pretratamiento` | Tope diario de pretratamiento |
| \(\mu\) | `fraccion_merma` | Fracción de merma de pretratamiento (v1) |
| \(M\) | `meta_anual_kg` | Meta ilustrativa en kg |
| \(d_C\) | `retardo_dias` | Días hasta que empieza la conciliación |
| \(d_V\) | `retardo_ticket_v` | Días entre despacho R y ticket V |
| \(T\) | `horizonte_dias` | Horizonte |
| \(s\) | `seed` | Semilla |

Parámetros de ruteo geo, solo si hay red vial:

- presupuesto diario de recolección `gestor_m_dia_collect` (1 800 m en los YAML de Peñalolén);
- presupuesto diario de descarga `gestor_m_dia_unload` (2 500 m);
- proximidad `proximity_m` \(= 90\) m.

Parámetros del VRP, leídos del YAML de manzanas: `vrp_max_paradas`, `vrp_jornada_min`, `vrp_servicio_hogar_min`, `vrp_servicio_batea_min`, `vrp_velocidad_kmh`, `vrp_max_hogares`, `vrp_time_limit_ms`.

### 2.5 Colocación inicial

El generador con semilla \(s\) coloca agentes en este orden: hogares, gestores, recicladores, bateas, y luego los sitios.

- Abstracto: cada agente cae en un rectángulo, con \(x\) uniforme en \([2, 0{,}55 \cdot 32]\) e \(y\) uniforme en \([2, 0{,}9 \cdot 32]\), salvo sitios fijos \((10, 26)\), \((20, 16)\) y valorizadoras en \((28, 8+8i)\).
- `penalolen_demo`: punto uniforme en la caja del polígono comunal, aceptado si cae dentro del polígono (hasta 500 intentos; si no, un punto interior).
- `penalolen_manzanas`: se sortea una manzana ocupada con peso \(n_{\mathrm{hog}}\) (si \(n_{\mathrm{hog}}=0\) se usa \(n_{\mathrm{per}}\)) y luego un punto interior de esa manzana. Los sitios ilustrativos del YAML se anclan al interior de la manzana que los contiene o, si no, de la más cercana.

Factores iniciales, todos sorteos:

- stock del reciclador \(S_r(0) \sim U(10, 50)\);
- nivel de batea \(n_b(0) \sim U(0, 40)\);
- tasa de llenado \(\tau_b = 3 + U(0, 6)\).

En manzanas, el factor de generación del hogar es un supuesto de escala, no una calibración:

\[
\phi_h =
\begin{cases}
\max\bigl(0{,}25,\ n_{\mathrm{hog}}(z_h) / \tilde n_{\mathrm{hog}}\bigr) & \text{si } n_{\mathrm{hog}}(z_h) > 0 \text{ y la mediana }\tilde n_{\mathrm{hog}} > 0,\\
\max\bigl(0{,}25,\ n_{\mathrm{per}}(z_h) / \tilde n_{\mathrm{per}}\bigr) & \text{si no, y } n_{\mathrm{per}}(z_h) > 0,\\
1 & \text{en otro caso.}
\end{cases}
\]

\(\tilde n_{\mathrm{hog}}\) es la mediana de \(n_{\mathrm{hog}}\) de las manzanas con \(n_{\mathrm{hog}} > 0\). Fuera de manzanas, \(\phi_h = 1\).

Si hay red vial, cada gestor se proyecta al nodo OSM más cercano.

---

## 3. Dinámica de v1

v1 es la clase `GiroRedCaptacion`. Una categoría agregada. El orden diario está fijado en `step` (sección 6).

### 3.1 Generación

Para cada hogar, en el orden de la lista:

\[
q_h(t^{+}) = q_h(t) + \bar q \cdot \phi_h \cdot \bigl(0{,}7 + U_h(t)\cdot 0{,}6\bigr),
\]

donde \(U_h(t)\) es un uniforme independiente en \([0,1)\) (`rng.random()`). El factor \(0{,}7 + 0{,}6\,U\) es un supuesto de ruido diario, no una distribución calibrada. Tras este paso, \(q_h\) queda en \([0{,}7\,\bar q\,\phi_h,\ 1{,}3\,\bar q\,\phi_h]\) por encima del pendiente previo.

### 3.2 Recolección de gestores

Hay tres rutinas, elegidas así:

1. modo optimizado, solo si el escenario es `penalolen_manzanas`, hay red, hay OR-Tools y `routing_mode` pide VRP (sección 4.2);
2. si no hay red: línea recta (`_gestores_recolectan_recto`);
3. si hay red y el modo no es optimizado: heurístico sobre la red (`_gestores_recolectan_red`).

Si se pidió el modo optimizado y falta OR-Tools, el código vuelve al heurístico.

#### 3.2.1 Línea recta (abstracto, o geo sin red)

Para cada gestor, en orden:

1. Candidatos: hogares con \(q_h > 2\). Si hay alguno, el objetivo es el de menor distancia euclídea al cuadrado. El gestor avanza hacia él un paso de longitud `move_speed_collect` (1 en abstracto; \(0{,}0025\) grados si el escenario geo no tiene red).
2. Si queda a menos de `proximity_collect` (1,5 en abstracto; \(0{,}004\) grados en geo sin red), toma

\[
a = \min(q_h, K_G).
\]

Esta toma no descuenta la carga ya llevada: el código usa `capacidad_camion` completa, no el espacio restante. Luego \(q_h \leftarrow q_h - a\), \(L_g \leftarrow L_g + a\), y \(R^{\mathrm{col}}\) suma \(a\).

3. Si \(L_g \ge 0{,}6\, K_G\), se sortea el destino: con probabilidad \(0{,}5\) el punto limpio; si no, el pretratamiento. El gestor avanza `move_speed_unload`. Si queda cerca, descarga toda la carga en ese sitio y \(L_g \leftarrow 0\).

En esta rutina el gestor no visita bateas. El vaciado de bateas ocurre después, por la regla de patio (sección 3.5).

#### 3.2.2 Heurístico en red (Peñalolén)

Para cada gestor, en orden:

1. Si \(L_g \ge 0{,}6\, K_G\), el destino se sortea igual: probabilidad \(0{,}5\) punto limpio, si no pretratamiento. El gestor recorre el camino más corto hacia ese sitio, con presupuesto `gestor_m_dia_unload`. Si la distancia haversine al sitio es \(\le 90\) m, descarga toda la carga. Ese día el gestor no recolecta más (`continue`).
2. Si no descarga, busca bateas no reclamadas ese día, con \(n_b \ge \theta\) y espacio restante \(K_G - L_g > 1\). Elige la de menor distancia euclídea al cuadrado en coordenadas (no la de menor largo de red) y la reclama para que otro gestor no la tome el mismo día. Avanza con presupuesto `gestor_m_dia_collect`. Si llega a \(\le 90\) m:

\[
k_b = \frac{n_b}{100}\, K_b, \qquad
a = \min\bigl(k_b,\ K_G - L_g\bigr).
\]

Si \(a > 0\), el nivel baja en proporción: \(n_b \leftarrow n_b \cdot (1 - a/k_b)\). Suman carga, recolectados y un retiro.

3. Si no hubo batea elegible, elige el hogar con \(q_h > 2\) más cercano en distancia euclídea al cuadrado, avanza, y si llega toma \(\min(q_h,\ K_G - L_g)\).

El movimiento sobre la red sigue el camino de menor `length` en metros (sección 4.1). La elección del objetivo, en cambio, usa distancia euclídea en las coordenadas del escenario.

### 3.3 Entrega voluntaria de hogares

Después de la recolección, cada hogar, en orden:

- **Umbral:** si \(q_h > 5\) y \(U < 0{,}25\), entrega \(e = \min(q_h, 8)\) kg y \(q_h \leftarrow q_h - e\).
- **Destino, sorteo:** si hay bateas y \(U < 0{,}6\), la entrega va a una batea elegida al azar entre todas. El nivel sube

\[
n_b \leftarrow \min\bigl(100,\ n_b + 100 \cdot e / K_b\bigr).
\]

- Si no, la entrega suma \(e\) al stock del punto limpio. En v1 el destino es siempre \(\mathrm{PL1}\).

Esta regla es un supuesto de conducta, no una tasa observada.

### 3.4 Recicladores

Para cada reciclador, en orden:

\[
S_r \leftarrow S_r + U(0, 8).
\]

**Umbral y sorteo:** si \(S_r > 15\) y \(U < 0{,}4\), vende

\[
v = \min\bigl(S_r,\ 10 + U(0, 20)\bigr).
\]

Entonces \(S_r \leftarrow S_r - v\), el patio del pretratamiento suma \(v\), las compras suman \(v\) y \(R^{\mathrm{col}}\) suma \(v\). El reciclador no tiene ruta ni capacidad.

### 3.5 Llenado y retiro de bateas

Llenado, para cada batea:

\[
n_b \leftarrow \min\bigl(110,\ n_b + \tau_b \cdot (0{,}8 + U\cdot 0{,}4)\bigr).
\]

Si \(n_b > 100\), se cuenta un desborde y \(n_b \leftarrow 100\). El llenado propio de la batea es un flujo supuesto, distinto de las entregas de hogares.

Retiro de patio, salvo en modo optimizado:

- se observa un nivel ruidoso \(n_b^{\mathrm{ojo}} = \mathrm{clip}\bigl(n_b + U(-15, 15),\ 0,\ 100\bigr)\);
- **umbral:** si \(n_b^{\mathrm{ojo}} \ge \theta\), la batea se vacía: \(k = (n_b/100)\,K_b\), \(n_b \leftarrow 0\), el patio suma \(k\), \(R^{\mathrm{col}}\) suma \(k\) y se cuenta un retiro.

En el escenario abstracto esta es la única regla que vacía bateas. En Peñalolén heurístico es un respaldo: si un gestor no alcanzó una batea sobre umbral, el retiro de patio igual puede vaciarla. En modo optimizado esta regla no corre: las bateas no servidas quedan para el día siguiente.

### 3.6 Punto limpio

**Umbral:** si el stock de \(\mathrm{PL1}\) es \(> 40\) kg, se despacha un lote

\[
\ell = \min(P, 60)
\]

al patio del pretratamiento. El umbral 40 y el tope 60 son constantes del código, no parámetros del YAML.

### 3.7 Pretratamiento, merma y despacho R

\[
w = \min(W, K_{\mathrm{PT}}).
\]

Si \(w \le 0\), no hay proceso ese día. Si no:

\[
m = w \cdot \mu \cdot \bigl(0{,}7 + U\cdot 0{,}6\bigr), \qquad
d = w - m.
\]

El patio baja en \(w\), la merma acumulada suma \(m\) y \(R^{\mathrm{desp}}\) suma \(d\). El lote \(d\) se asigna a una valorizadora elegida al azar entre todas, con fecha de ticket \(t + d_V\).

### 3.8 Ticket V

Para cada valorizadora y cada lote \((t^{\mathrm{listo}}, k)\) de su cola: si \(t \ge t^{\mathrm{listo}}\), el ticket es

\[
k^{V} = k \cdot \bigl(0{,}95 + U\cdot 0{,}08\bigr).
\]

El factor está en \([0{,}95,\ 1{,}03)\). Es un supuesto de ruido del ticket, no una medición. \(R^{V}\) suma \(k^{V}\). Si \(t < t^{\mathrm{listo}}\), el lote sigue en cola.

### 3.9 Conciliación de la meta

**Umbral de tiempo:** la conciliación empieza solo si \(t > d_C\). Mientras \(t \le d_C\), \(C\) no cambia.

Si ya empezó:

\[
\delta = \max\bigl(0,\ R^{V} - C\bigr), \qquad
C \leftarrow C + 0{,}15 \cdot \delta.
\]

El factor \(0{,}15\) es una regla piloto de información: cada día se concilia el 15 % de la brecha entre tickets y conciliados. No es un triángulo de desarrollo calibrado. El avance informado es \(100 \cdot C / M\) si \(M > 0\).

Los kg de ticket aún no conciliados, \(\max(0, R^{V} - C)\), se registran como kilos todavía no vistos por la meta.

---

## 4. Ruteo

### 4.1 Heurístico: camino más corto

En `penalolen_demo` y en el modo por defecto de `penalolen_manzanas`, si el grafo `drive` de OSM está cargado, el gestor no elige un tour óptimo. Cada día elige un objetivo con las reglas de la sección 3.2.2 y recorre el camino más corto sobre la red, con peso `length` en metros.

Detalle implementado del camino:

- el origen y el destino se anclan al nodo más cercano en coordenadas;
- se busca Dijkstra dirigido por `length`; si no hay camino, se reintenta en el grafo no dirigido;
- la polilínea de movimiento usa ese camino de nodos; si no hay camino, une los dos nodos;
- el largo numérico (VRP y elección de depósito) usa haversine si ambos puntos caen en el mismo nodo, y haversine \(\times 1{,}35\) si no hay camino de red;
- ese largo numérico suma además el haversine desde el punto real hasta su nodo y desde el nodo destino hasta el punto real. El tiempo numérico de red no suma esos tramos de acceso.

El gestor avanza sobre esa polilínea hasta agotar el presupuesto diario en metros. No hay optimización conjunta de la flota. La cercanía de servicio es haversine \(\le 90\) m.

Si el grafo no está disponible, el movimiento es en línea recta (sección 3.2.1), con velocidades en grados en el escenario geo.

En abstracto no hay red: el movimiento es en línea recta, en unidades del rectángulo.

### 4.2 OR-Tools VRP, solo `penalolen_manzanas`

El modo optimizado arma cada día un VRP y lo resuelve con OR-Tools. El README y el código lo presentan como piloto: sitios, tiempos de servicio, jornada y meta son supuestos. El solver usa un límite corto de tiempo (`vrp_time_limit_ms`, 80 ms en el YAML; el código impone al menos 20 ms) y **no certifica el óptimo global**. La solución es una heurística de esa corrida: primera solución `PATH_CHEAPEST_ARC` y búsqueda local `GUIDED_LOCAL_SEARCH` hasta el límite de tiempo.

Si OR-Tools no devuelve solución, el código usa un respaldo voraz: para cada gestor, mientras quepan paradas, elige la parada factible de menor distancia dividida por prioridad, respetando capacidad, jornada y tope de paradas. Ese respaldo tampoco es un óptimo certificado.

#### 4.2.1 Paradas del día

Entran al problema:

- toda batea con \(n_b \ge \theta\); las bateas bajo umbral no entran;
- hogares con \(q_h > 2\), hasta `vrp_max_hogares` (28 en el YAML). Primero entran los hogares que ya rodaron de días anteriores; el resto se ordena por \(q_h\) descendente, o, si hay atraso de meta, por \(n_{\mathrm{hog}}\) de la manzana y luego por \(q_h\).

Cada gestor es un vehículo. El depósito de término es \(\mathrm{PL1}\) o \(\mathrm{PT1}\), el más cercano al gestor por largo de red (o por distancia euclídea al cuadrado si no hubiera red). En v2, el punto limpio candidato es el más cercano entre \(\mathrm{PL1}\) y \(\mathrm{PL2}\).

La demanda entera de una parada es

\[
d_i = \max\bigl(1,\ \mathrm{round}(\min(k_i, K_G))\bigr),
\]

donde \(k_i\) es el kg de la batea o el pendiente del hogar. El tiempo de servicio es \(\max(30,\ \mathrm{round}(60 \cdot \text{minutos de servicio}))\) segundos: 6 min por hogar y 12 min por batea en el YAML.

La capacidad del vehículo \(g\) ese día es el espacio restante, \(\max(1,\ \mathrm{round}(K_G - L_g))\).

#### 4.2.2 Matrices

Para cada par de puntos se calcula largo de red en metros y tiempo en segundos, y se redondea a entero con piso 1 si el par es distinto. El tiempo de un arco usa, en cada arista, `length / (v/3.6)`, con \(v =\) `maxspeed` de OSM si se puede leer, y si no `vrp_velocidad_kmh` (22 km/h). La velocidad leída se pisa por abajo en 8 km/h. Si `maxspeed` viene en mph, se convierte.

#### 4.2.3 Variables y restricciones

Nodos: un inicio por gestor (su posición), un nodo por parada candidata, y nodos de término \(\mathrm{PL1}\), \(\mathrm{PT1}\) (y \(\mathrm{PL2}\) si está activa).

Para cada vehículo \(g\) y cada par de nodos, la decisión del solver es el sucesor en la ruta. Las restricciones implementadas son:

- **Capacidad:** la suma de demandas de las paradas de la ruta no supera la capacidad del vehículo. Holgura 0; el acumulado parte en cero.
- **Jornada:** el tiempo acumulado, viaje más tiempo de servicio del nodo de origen del arco, no supera \(\max(60,\ \mathrm{round}(60 \cdot \texttt{vrp\_jornada\_min}))\) segundos. En el YAML, 420 min.
- **Tope de paradas:** el número de nodos de parada en la ruta no supera `vrp_max_paradas` (8 en el YAML).
- **Paradas opcionales:** cada parada tiene una disyunción unitaria. Omitirla cuesta una penalización
  \[
  \pi_i = \max\bigl(50,\ \mathrm{round}(800 \cdot p_i)\bigr),
  \]
  donde \(p_i\) es la prioridad de la sección 4.2.4. El solver puede dejar una parada fuera si no cabe en capacidad, jornada o tope de paradas.

No hay ventanas de tiempo por parada, ni recarga intermedia, ni más de un viaje por gestor y día. Tras servir las paradas asignadas, si hubo carga o paradas, el gestor queda en el depósito y descarga toda la carga ahí. La posición se proyecta otra vez al nodo más cercano. La geometría dibujada concatena caminos más cortos entre origen, paradas y depósito; esa geometría es de visualización, posterior a la asignación.

#### 4.2.4 Objetivo y prioridad suave de la meta

El costo de arco que OR-Tools minimiza es la distancia en metros. La meta no entra como restricción dura ni como término del costo de arco.

La prioridad \(p_i\) sí modifica la penalización de no servicio, y por esa vía la preferencia de servir una parada. Con \(r_i\) días ya rodados:

- batea: \(p = 40 + 0{,}9\, n_b + 8\, r_i\);
- hogar: \(p = 12 + 1{,}4\, q_h + 0{,}15\, n_{\mathrm{hog}} + 6\, r_i\).

**Atraso de meta, umbral:** hay atraso si

\[
\Delta^{\mathrm{meta}}(t) > 0{,}02 \cdot \max\bigl(1,\ M^{\mathrm{tray}}(t)\bigr).
\]

Si hay atraso:

- la prioridad de la batea se multiplica por \(1 + n_b/100\);
- la del hogar se multiplica por \(1 + \min\bigl(2{,}5,\ n_{\mathrm{hog}} / \max(1, \tilde n_{\mathrm{hog}})\bigr)\).

Eso sube la prioridad de bateas más llenas y de hogares en manzanas con más \(n_{\mathrm{hog}}\). No es un nowcast ni una restricción de cumplimiento.

El interruptor `prioridad_meta_vrp` vale `auto` en v1 y v2, y entonces se usa exactamente el umbral anterior. v3 puede pedir `siempre`: en ese caso se aplican los mismos multiplicadores todos los días, sin umbral de atraso. Esa variante no introduce costos nuevos ni cambia el objetivo de distancia.

#### 4.2.5 Rezago

Las paradas candidatas no servidas pasan al día siguiente y su contador de rezago sube en 1. Los hogares con \(q_h > 2\) que ni siquiera entraron a la muestra del día también ruedan. En este modo no hay retiro de patio de bateas.

En v2, heurístico y OR-Tools siguen minimizando distancia. El VRP puede incluir las mismas paradas de hogares y bateas. La frecuencia de la sección 5.4 puede hacer que algunos días no haya salida de gestores.

---

## 5. Extensión v2

v2 es `GiroRedCaptacionV2`. Conserva la cadena de v1 y el ruteo. Los supuestos viven en `data/modelo_v2.yaml`. La meta agregada \(M\) pasa a ser la suma de las metas en kg de las materialidades, si esa suma es positiva. En Streamlit, la meta de la corrida v2 también se fija a esa suma.

### 5.1 Materialidades A/B/C

Cada materialidad \(m \in \mathcal{M}\) tiene, en el YAML, fracción de generación, fracción de merma, fracción de rechazo, meta en kg y un subconjunto de destinos. Valores por defecto ilustrativos:

| Materialidad | Fracción de generación | Merma | Rechazo | Meta (kg) | Destinos |
| --- | --- | --- | --- | --- | --- |
| A | 0,40 | 0,08 | 0,05 | 4 800 | V01, V02 |
| B | 0,35 | 0,10 | 0,06 | 4 200 | V01 |
| C | 0,25 | 0,07 | 0,04 | 3 000 | V02 |

Las fracciones de generación se renormalizan para sumar 1:

\[
\sigma_m = \frac{\max(0, f_m)}{\sum_{m'} \max(0, f_{m'})}.
\]

A/B/C son etiquetas genéricas, no nombres oficiales ni la lista de un decreto.

Un mix es un arreglo \(x_{c,m}\) de kg por categoría y materialidad. Al retirar \(k\) kg de un mix con total \(X > 0\), el código toma la misma fracción de cada celda:

\[
\alpha = \min(1, k/X), \qquad
\text{se retira } \alpha\, x_{c,m} \text{ de cada celda}.
\]

Así se parte un kilo ya mezclado. No hay una decisión nueva de los hogares sobre materialidades.

### 5.2 Categorías

La generación de hogares es íntegramente domiciliaria. Con el mismo ruido de v1,

\[
q_h^{\mathrm{tot}} = \bar q \cdot \phi_h \cdot (0{,}7 + U\cdot 0{,}6),
\]

se suma \(q_h^{\mathrm{tot}} \cdot \sigma_m\) a la celda domiciliaria de cada materialidad, y \(q_h\) queda igual al total del mix.

La categoría no domiciliaria parte en cero (`flujo_kg_dia: 0`). Si el flujo supuesto \(F > 0\), cada día se inyectan \(F\) kg en el patio del pretratamiento, repartidos con \(\sigma_m\), y se suman a recolectados. Ese flujo no pasa por hogares, gestores ni bateas. No se modelan HORECA, comercio ni industria. Un \(F > 0\) es un supuesto declarado.

Al inicio, el kg ya presente en bateas y en recicladores se etiqueta como domiciliario y se reparte con \(\sigma_m\).

### 5.3 Qué no cambia la conducta de los hogares

La frecuencia de recolección no cambia la generación ni la entrega voluntaria de los hogares. Esas dos reglas siguen iguales todos los días.

Los canales de `penalolen_manzanas` son una etiqueta del kilo ya movido: puerta a puerta, IRA/punto limpio y reciclador. No abren una conducta nueva. La entrega a batea se etiqueta en el canal IRA/punto limpio. El punto verde está apagado y el resumen informa `punto_verde: false`.

Por defecto, la participación extra ante la IRA nueva es 0, y la entrega voluntaria no cambia. Un valor mayor es un supuesto, no una tasa observada.

En `abstracto` y `penalolen_demo`, v2 se limita a materialidades y a las dos categorías: no hay canales, cobertura de la muestra, frecuencia distinta de 1 ni IRA nueva.

### 5.4 Frecuencia

Solo en v2 y `penalolen_manzanas`:

\[
f = \max\bigl(1,\ \texttt{frecuencia\_recoleccion\_dias}\bigr).
\]

El valor por defecto es 1 (salida diaria, como en v1). Los gestores recolectan, y corre el retiro de bateas, solo si \(t \bmod f = 0\). Los demás días esas dos fases se omiten. Generación, entrega voluntaria, recicladores, llenado de bateas, punto limpio, pretratamiento, tickets y conciliación siguen diarios.

### 5.5 Canales y cobertura de la muestra

Solo en v2 y manzanas, y solo si el kg movido es positivo:

- recolección de un hogar: canal puerta a puerta;
- entrega voluntaria a batea o a punto limpio, y la participación extra en \(\mathrm{PL2}\): canal IRA/punto limpio;
- venta del reciclador: canal reciclador.

La captación del sitio nuevo suma aparte los kg que entran a \(\mathrm{PL2}\).

Cobertura de la muestra: un hogar queda cubierto si, en el horizonte, tuvo al menos una recolección, una entrega voluntaria o una entrega por participación extra. Con \(N_H\) hogares,

\[
\mathrm{cobertura} = \frac{\lvert \mathcal{H}^{\mathrm{cubiertos}} \rvert}{\max(1, N_H)}.
\]

Es cobertura de la muestra del ABM. No es cobertura del padrón ni una obligación de un plan de gestión.

### 5.6 IRA nueva y contrafactual

Si `ira_nueva.activa` es verdadero y el escenario es manzanas, se agrega \(\mathrm{PL2}\) en las coordenadas ilustrativas del YAML, ancladas a manzana. Hogares y gestores eligen el punto limpio más cercano: por largo de red si hay router, si no por distancia euclídea al cuadrado.

Participación extra, supuesto apagado por defecto. Si \(\pi^{\mathrm{IRA}} > 0\), después de la entrega voluntaria, cada hogar con \(q_h > 5\) y \(U < \pi^{\mathrm{IRA}}\) entrega \(\min(q_h, 8)\) kg a \(\mathrm{PL2}\).

Contrafactual: si la corrida terminó con \(\mathrm{PL2}\) activa, el código vuelve a correr el mismo horizonte con la misma semilla y `ira_nueva.activa = false`. Informa:

- kg captados en el sitio nuevo;
- canales de la corrida con IRA y de la corrida sin IRA;
- cambio en puerta a puerta, en IRA/punto limpio sin el sitio nuevo, y en reciclador.

La participación sigue siendo un supuesto. La comparación separa captación del sitio nuevo y cambio en los otros canales; no estima una tasa observada.

### 5.7 Pretratamiento, merma por materialidad y espera

El despacho del punto limpio recorre \(\mathrm{PL1}\) y, si existe, \(\mathrm{PL2}\). Cada uno usa el mismo umbral de v1: si el stock es \(> 40\), sale un lote de a lo más 60 kg, tomado en proporción del mix.

El pretratamiento, cada día:

1. intenta despachar lo que ya estaba en espera;
2. procesa \(w = \min(W, K_{\mathrm{PT}})\) kg del patio, tomados en proporción del mix;
3. para cada celda con kg \(> 0\), la merma es
   \[
   m_{c,m} = x_{c,m} \cdot \mu_m \cdot (0{,}7 + U\cdot 0{,}6),
   \]
   con un uniforme nuevo por celda, y el neto \(\max(0, x_{c,m} - m_{c,m})\) pasa a la espera;
4. intenta otra vez el despacho de la espera.

La merma de pretratamiento se conserva y es distinta del rechazo de valorizadora. Lo que no sale hacia una valorizadora permanece en espera.

### 5.8 Tope, rechazo y destino por materialidad

Para cada categoría y materialidad con kg en espera, los destinos son las valorizadoras cuyo id está en `destinos` de esa materialidad. Si la lista queda vacía, se usan todas. El orden de esos destinos se baraja con el generador de la corrida.

Para cada destino, el espacio libre del día es

\[
\max\bigl(0,\ K_V - \text{recibido hoy}\bigr),
\]

con \(K_V =\) `capacidad_kg_dia` (90 kg/día en el YAML), un tope ilustrativo por valorizadora y día. Sale

\[
s = \min(\text{kg aún no enviados},\ \text{espacio libre}).
\]

El rechazo es determinista, sin ruido:

\[
\rho = s \cdot \rho_m, \qquad
a = \max(0, s - \rho).
\]

El tope del día se carga con \(s\) (incluye lo que después se rechaza). El rechazo se acumula y no entra al ticket. El despacho R suma solo \(a\). El lote aceptado entra a la cola con fecha \(t + d_V\), etiquetado por materialidad y categoría. Si ningún destino tiene espacio, el kg espera.

El ticket V usa el mismo ruido de v1 sobre el kg aceptado, y acumula tickets por materialidad y por categoría.

### 5.9 Conciliación v2

Igual que v1, solo si \(t > d_C\):

\[
C \leftarrow C + 0{,}15 \cdot \max(0, R^{V} - C).
\]

Además, cada materialidad y cada categoría concilian su propia brecha de tickets con el mismo factor \(0{,}15\):

\[
C_m \leftarrow C_m + 0{,}15 \cdot \max(0, R^{V}_m - C_m),
\]

y análogo para cada categoría. Las series muestran \(C_m\) frente a la meta ilustrativa de esa materialidad. Ese cociente no es una declaración de cumplimiento legal.

### 5.10 Orden diario de v2

El paso de v2 fija este orden, distinto del de v1 en los puntos marcados:

1. poner en cero el recibido del día de cada valorizadora;
2. generación de hogares, ya desagregada;
3. inyección del flujo no domiciliario, si \(F > 0\);
4. recolección de gestores, solo si \(t \bmod f = 0\);
5. entrega voluntaria de hogares;
6. participación extra ante la IRA nueva, si el supuesto está activo;
7. venta de recicladores (misma regla de stock y de venta que v1, más la etiqueta de mix y de canal);
8. llenado de bateas; el kg que sube el nivel, ya recortado a 100 para el mix, se suma como domiciliario con \(\sigma_m\);
9. retiro de bateas, solo si \(t \bmod f = 0\), y nunca en modo optimizado;
10. despacho de cada punto limpio;
11. pretratamiento, merma, espera, tope y rechazo;
12. tickets V;
13. conciliación;
14. registro de series;
15. \(t \leftarrow t + 1\).

---

## 6. Metodología de resolución

### 6.1 Simulación de eventos discretos diarios

La resolución es una simulación de eventos discretos con paso de un día. No hay un solver de equilibrio ni una optimización del horizonte completo. El único problema de optimización es el VRP diario de la sección 4.2, y solo en el modo optimizado de manzanas.

Orden de actualización de v1, fijado en `GiroRedCaptacion.step`:

1. generación;
2. recolección de gestores;
3. entrega voluntaria;
4. venta de recicladores;
5. llenado de bateas;
6. retiro de bateas;
7. despacho del punto limpio;
8. pretratamiento y despacho R;
9. tickets V;
10. conciliación;
11. registro;
12. avance del día.

Dentro de cada fase, hogares, gestores, recicladores, bateas y valorizadoras se recorren en el orden de sus listas. Ese orden forma parte de la réplica, porque consume el generador aleatorio.

### 6.2 Réplica por semilla

Una corrida queda determinada por escenario, versión del modelo, modo de ruteo, parámetros, horizonte y semilla. El CLI y Streamlit informan o usan esa semilla. Repetir la misma semilla repite la misma trayectoria, salvo que cambie un interruptor que consuma aleatoriedad adicional (por ejemplo, colocar \(\mathrm{PL2}\) consume sorteos de anclaje a manzana, y el contrafactual vuelve a sembrar un modelo nuevo con la IRA apagada).

En v1 y v2 no hay un conjunto de réplicas Monte Carlo automático: cada ejecución es una réplica. Para comparar escenarios hay que fijar la semilla y cambiar un solo interruptor. v3 sí corre un lote de réplicas (sección 8).

### 6.3 Salidas

Al terminar, el CLI escribe `piloto-resumen.txt`, `piloto-series.csv`, un mapa PNG y series PNG. Streamlit muestra las mismas magnitudes y permite descargar CSV y PNG.

Series de v1: día, recolectados, despacho R, ticket V, conciliados, meta, nivel medio de bateas, merma, desbordes, kg aún no vistos por la meta, trayectoria lineal, brecha y paradas no servidas.

Series que v2 agrega: cobertura de la muestra, rechazo y espera de valorizadora, kg por canal, conciliados domiciliarios y no domiciliarios, y conciliados y meta de cada materialidad.

El resumen incluye avance de la meta, brecha, compras, retiros, desbordes y, si corresponde, el último día del VRP (solver, paradas servidas y no servidas, atraso de meta).

### 6.4 Comparación v1 / v2

- Sin `--modelo`, o con `--modelo v1`, corre v1 y no se importa la dinámica de v2.
- v2 no cambia los escenarios ni el significado de los YAML de escenario.
- La comparación limpia es misma semilla, mismo escenario, mismo horizonte y mismo modo de ruteo, cambiando solo v1 frente a v2.
- Dentro de v2 en manzanas, la comparación de IRA nueva usa el contrafactual de la misma semilla descrito en la sección 5.6.
- La frecuencia, la IRA nueva y `--ruteo optimizado` no aplican fuera de su escenario: la frecuencia y la IRA solo en v2 y manzanas; el VRP solo en `penalolen_manzanas`.

Las cifras de una corrida ilustran la regla, no un resultado de GIRO.

---

## 7. Lo que el modelo no formula

El código no implementa, y esta formulación no introduce:

- precios, tarifas, costos de recolección ni ingresos por venta;
- contratos entre municipio, gestores, recicladores o valorizadoras;
- sanciones, multas ni mecanismos de fiscalización;
- conducta de hogares calibrada con datos observados (la entrega voluntaria, el ruido de generación y la participación ante la IRA son supuestos o sorteos);
- cumplimiento legal, porcentajes del DS N.º 12/2020, metas oficiales por materialidad ni cobertura del padrón;
- nombres oficiales de materialidad, HORECA, comercio, industria ni punto verde operativo;
- retardos calibrados con la plataforma GIRO (los retardos \(d_C\) y \(d_V\) y el factor \(0{,}15\) son reglas piloto);
- un plan de ruteo GIRO ni un óptimo certificado del VRP;
- una política de operación que minimice el CVaR, costos de recolección, ni aprendizaje por refuerzo;
- la plataforma CIRCULAR completa ni los módulos L1–L8 del diseño FONDEF.

Los sitios \(\mathrm{PL1}\), \(\mathrm{PT1}\), \(\mathrm{V01}\), \(\mathrm{V02}\) y, si se activa, \(\mathrm{PL2}\) son ubicaciones ilustrativas. Los hogares del ABM son una muestra espacial, no las viviendas del censo.

---

## 8. Evaluación v3: réplicas, VaR y CVaR

v3 se activa con `--modelo v3` o con el selector de Streamlit. v1 sigue siendo el default. Una corrida v2 con los mismos interruptores reproduce el mismo resultado que antes de v3.

### 8.1 Qué no cambia

Las reglas diarias de una política v2 siguen siendo las de la sección 5. Las de una política v1 siguen siendo las de la sección 3. v3 no añade generación, entrega, merma, rechazo ni conciliación nuevas.

La única variante de política que v3 introduce es `prioridad_meta_vrp = siempre` sobre el VRP ya implementado: los mismos multiplicadores de prioridad de la sección 4.2.4, aplicados todos los días. El VRP de referencia sigue minimizando distancia y usa `prioridad_meta_vrp = auto`.

### 8.2 Pérdida, réplicas y estimadores

La pérdida principal de una réplica es el déficit de cierre

\[
L^{\Delta} = \max\bigl(0,\ M - C\bigr),
\]

con \(C\) = `kg_conciliados` y \(M\) = `meta_anual_kg` al terminar. En v2, si la suma de metas de materialidades es positiva, \(M\) es esa suma. El informe complementario usa

\[
L^{\mathrm{tray}} = \max\bigl(0,\ \max_t \Delta^{\mathrm{meta}}(t)\bigr)
\]

leído de `brecha_meta`. En políticas v2 se informa también \(L^{\rho} =\) `kg_rechazo_valorizadora`. No se arma un CVaR combinado: faltan costos.

Las semillas son \(s_i = s_0 + i - 1\), \(i = 1,\ldots,N\), con \(s_0\) igual a la semilla del escenario salvo `--seed`. Cada política usa la misma lista.

Con las pérdidas ordenadas \(L_{(1)} \le \cdots \le L_{(N)}\) y \(\alpha = 0{,}90\):

\[
\widehat{\mathrm{VaR}}_{\alpha} = L_{\bigl(\lceil \alpha N \rceil\bigr)},
\qquad
\widehat{\mathrm{CVaR}}_{\alpha}
= \frac{1}{n_{\mathrm{cola}}}
\sum_{i = N - n_{\mathrm{cola}} + 1}^{N} L_{(i)},
\qquad
n_{\mathrm{cola}} = \lceil (1-\alpha)N \rceil.
\]

Se informa también la media de \(L^{\Delta}\), la media de \(C\), la media de la brecha con signo y la fracción de réplicas con \(L^{\Delta} = 0\).

### 8.3 N usado

La formulación propone \(N = 200\). El código deja `--replicas 200` disponible. El default operativo es \(N = 200\) en abstracto y \(N = 40\) en `penalolen_demo` y `penalolen_manzanas`, porque 200 réplicas de manzanas, sobre todo con VRP, no caben en un tiempo razonable en el entorno de esta implementación. \(\alpha\) y \(N\) siguen siendo supuestos de muestreo, no tamaños de GIRO.

### 8.4 Políticas comparadas

El menú implementado, con las mismas semillas, es:

- v1 heurístico;
- v2 heurístico;
- en `penalolen_manzanas`: v1 VRP optimizado, v2 VRP optimizado, y v2 VRP con prioridad de meta siempre activa.

Fuera de manzanas no hay VRP: la comparación se limita a v1 y v2 heurísticos.

### 8.5 Lo que v3 no implementa

No hay una política \(\pi_{\mathrm{CVaR}}\) que minimice \(\mathrm{CVaR}_{\alpha}(L^{\Delta})\). Esa política exigiría un menú de ruteo distinto de minimizar distancia, y costos o conducta que el piloto no tiene. No se inventaron. Tampoco se implementó la elección de destino entre valorizadoras distinta del barajado actual, ni la forma lineal de Rockafellar–Uryasev sobre un menú CVaR, ni el aprendizaje por refuerzo.

El VRP con `vrp_time_limit_ms` no certifica un óptimo y no es bit-reproducible: repetir la misma semilla puede cambiar los kg conciliados. El ruteo heurístico sí reproduce la trayectoria.

La definición extendida de VaR y CVaR sigue en `docs/formulacion-cvar-v3.md`.
