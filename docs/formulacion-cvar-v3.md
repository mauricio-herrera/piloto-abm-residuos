# Formulación del CVaR para la versión 3 del piloto ABM de residuos

Este texto formula el riesgo de cola de incumplimiento de la meta ilustrativa y describe lo que la **versión 3** implementa. La **v1** sigue siendo el default. La **v2** conserva las reglas, los interruptores y las salidas actuales.

El CVaR aquí mide la cola de una pérdida ya calculable con las series del piloto. El aprendizaje por refuerzo queda para más adelante (sección 6).

Los números son ilustrativos: no son datos de la plataforma GIRO ni cifras del DS N.º 12/2020, y no declaran cumplimiento legal.

Fuentes: `docs/formulacion-matematica.md` y el código de `mauricio-herrera/piloto-abm-residuos` (`giro_abm_piloto.py`, `giro_abm_v2.py`, `giro_abm_v3.py`, `giro_abm_app.py`).

---

## 1. Qué mide el CVaR

### 1.1 Cola de incumplimiento

Una corrida del piloto, con una semilla, entrega una trayectoria. La aleatoriedad de generación, entrega, tickets, merma y, en v2, destinos de valorizadora, produce una distribución de resultados entre réplicas.

La **media** de los kg conciliados resume el resultado típico. El **CVaR** (valor en riesgo condicional, o *expected shortfall*) resume el resultado de las réplicas peores: la pérdida media dentro de la cola de incumplimiento. Sirve para comparar políticas cuando el interés es esa cola, además del promedio.

En el piloto, el incumplimiento ilustrativo es que los kg conciliados \(C\) queden por debajo de la meta ilustrativa \(M\), o por debajo de la trayectoria lineal de esa meta mientras corre el horizonte.

### 1.2 Por qué la pérdida principal es la brecha de meta conciliada

Solo los kilos conciliados avanzan la meta. El piloto ya registra, al cierre de cada día \(t\),

\[
\Delta^{\mathrm{meta}}(t) = M^{\mathrm{tray}}(t) - C(t),
\]

con

\[
M^{\mathrm{tray}}(t) = M \cdot \min\Bigl(1, \frac{t+1}{\max(1,T)}\Bigr).
\]

Esa serie es `brecha_meta`. El resumen informa `brecha_meta_kg` con el último valor de la serie. Al terminar \(T\) días, el último día registrado es \(t = T-1\) y

\[
M^{\mathrm{tray}}(T-1) = M,
\]

de modo que la brecha de cierre coincide con \(M - C\):

\[
\Delta^{\mathrm{meta}}(T-1) = M - C.
\]

La pérdida principal de una réplica es el déficit de cierre, recortado en cero porque un adelanto no es incumplimiento:

\[
L^{\Delta} = \max\bigl(0,\ \Delta^{\mathrm{meta}}(T-1)\bigr) = \max\bigl(0,\ M - C\bigr).
\]

\(C\) es `kg_conciliados` al terminar la corrida. En v1, \(M\) es `meta_anual_kg`. En v2, si la suma de las metas en kg de las materialidades es positiva, el código fija `meta_anual_kg` a esa suma; \(L^{\Delta}\) usa esa misma \(M\).

La brecha con signo se conserva como diagnóstico. El CVaR se aplica a \(L^{\Delta}\), que es la cola de incumplimiento ilustrativo de la meta conciliada.

Una pérdida de trayectoria, útil si se quiere el peor atraso durante el horizonte y no solo el cierre, es

\[
L^{\mathrm{tray}} = \max\bigl(0,\ \max_{t=0,\ldots,T-1} \Delta^{\mathrm{meta}}(t)\bigr).
\]

La comparación principal de v3 usa \(L^{\Delta}\). \(L^{\mathrm{tray}}\) es un informe complementario, también leído de `brecha_meta`. v3 implementa ambos.

### 1.3 Rechazo de valorizadora, solo en v2

v1 no calcula rechazo de valorizadora. v2 sí: cada envío a una valorizadora pierde una fracción ilustrativa por materialidad, el rechazo se acumula en `kg_rechazo_valorizadora` y no entra al ticket ni a la conciliación.

La merma de pretratamiento es otra magnitud (`kg_merma`) y no entra en esta pérdida.

Si la política es v2, una pérdida opcional de cola es el rechazo acumulado al cierre:

\[
L^{\rho} = \texttt{kg\_rechazo\_valorizadora}.
\]

\(L^{\rho}\) ya es no negativa. El CVaR de \(L^{\rho}\) describe la cola de kilos rechazados entre réplicas. Es un indicador separado de \(L^{\Delta}\): el rechazo reduce los tickets y, con retardo, los conciliados, pero el piloto no pondera ambos kilos con un costo. v3 informa las dos colas por separado. No se arma un CVaR combinado mientras falten costos.

En v2 también existen \(C_m\) y la meta ilustrativa de cada materialidad \(m\). Un CVaR por materialidad, con pérdida \(\max(0,\ M_m - C_m)\), no se informa en esta implementación. La pérdida de comparación de políticas sigue siendo \(L^{\Delta}\) sobre la meta agregada que el resumen ya usa.

---

## 2. Definición

### 2.1 Réplicas, política y pérdida

Una **réplica** es una corrida completa del ABM, determinada por escenario, versión del modelo, modo de ruteo, parámetros, horizonte y semilla. El generador `random.Random(s)` consume la aleatoriedad en el orden del código. En ruteo heurístico, la misma semilla, con los mismos interruptores, reproduce la misma trayectoria. El VRP con límite corto de tiempo no es bit-reproducible (sección 4.2).

Sea \(\pi\) una política de operación (sección 3). Sea \(s_i\) la semilla de la réplica \(i\), con \(i = 1,\ldots,N\). La pérdida de esa réplica es

\[
L_i(\pi) = L\bigl(\pi,\ s_i\bigr),
\]

donde \(L\) es \(L^{\Delta}\), o \(L^{\rho}\) en el informe opcional de v2.

\(N\) es un supuesto de muestreo, no un tamaño muestral de la plataforma GIRO. La formulación propone

\[
N = 200.
\]

Ese \(N\) queda disponible con `--replicas 200`. El default operativo de v3 es \(N = 200\) en abstracto y \(N = 40\) en los escenarios geo, porque 200 réplicas de manzanas, sobre todo con VRP, no caben en un tiempo razonable en el entorno de esta implementación. Con \(N = 40\) y \(\alpha = 0{,}90\), la cola superior contiene \(\lceil 0{,}10 \cdot 40 \rceil = 4\) réplicas. Un \(N\) menor deja el CVaR más inestable; un \(N\) mayor solo reduce el error de Monte Carlo bajo los mismos supuestos del ABM.

### 2.2 Nivel \(\alpha\)

Se usa, como supuesto ilustrativo y no legal,

\[
\alpha = 0{,}90.
\]

\(\alpha\) es el nivel de la cola: el VaR y el CVaR miran el \(10\,\%\) de réplicas con mayor pérdida. Ese \(0{,}90\) no es un porcentaje del DS N.º 12/2020, ni una cobertura de padrón, ni un umbral de cumplimiento. El CLI admite `--alpha`.

### 2.3 VaR

La pérdida \(L(\pi)\) es una variable aleatoria inducida por la semilla. El valor en riesgo al nivel \(\alpha\) es el cuantil

\[
\mathrm{VaR}_{\alpha}\bigl(L(\pi)\bigr)
= \inf\bigl\{ z \in \mathbb{R} : \mathbb{P}\bigl(L(\pi) \le z\bigr) \ge \alpha \bigr\}.
\]

Con \(\alpha = 0{,}90\), \(\mathrm{VaR}_{0{,}90}\) es el umbral de pérdida que no supera el \(90\,\%\) de las réplicas. El VaR no describe cuán grande es la pérdida cuando se cruza ese umbral.

Estimador con las pérdidas ordenadas \(L_{(1)} \le \cdots \le L_{(N)}\):

\[
\widehat{\mathrm{VaR}}_{\alpha}
= L_{\bigl(\lceil \alpha N \rceil\bigr)}.
\]

Para \(N = 200\) y \(\alpha = 0{,}90\), \(\lceil \alpha N \rceil = 180\), así que el VaR empírico es la pérdida de la réplica número 180 al ordenar de menor a mayor. Para el default geo \(N = 40\), \(\lceil \alpha N \rceil = 36\).

### 2.4 CVaR

El CVaR al nivel \(\alpha\) es la pérdida media en la cola que queda por encima del VaR. Si la distribución es continua,

\[
\mathrm{CVaR}_{\alpha}\bigl(L(\pi)\bigr)
= \mathbb{E}\bigl[ L(\pi) \mid L(\pi) \ge \mathrm{VaR}_{\alpha}\bigl(L(\pi)\bigr) \bigr].
\]

En forma de Rockafellar–Uryasev, válida también con átomos,

\[
\mathrm{CVaR}_{\alpha}\bigl(L(\pi)\bigr)
= \inf_{\zeta \in \mathbb{R}}
\Biggl(
\zeta + \frac{1}{1-\alpha}\,
\mathbb{E}\bigl[\bigl(L(\pi) - \zeta\bigr)_{+}\bigr]
\Biggr),
\]

donde \((x)_{+} = \max(x, 0)\). El mínimo en \(\zeta\) se alcanza en \(\mathrm{VaR}_{\alpha}\).

Estimador práctico: media de las \(\lceil (1-\alpha)N \rceil\) pérdidas más altas.

\[
\widehat{\mathrm{CVaR}}_{\alpha}
= \frac{1}{n_{\mathrm{cola}}}
\sum_{i = N - n_{\mathrm{cola}} + 1}^{N} L_{(i)},
\qquad
n_{\mathrm{cola}} = \lceil (1-\alpha)N \rceil.
\]

Siempre se cumple \(\widehat{\mathrm{CVaR}}_{\alpha} \ge \widehat{\mathrm{VaR}}_{\alpha}\). Si más del \(90\,\%\) de las réplicas cierran con \(L^{\Delta} = 0\), el VaR puede ser cero y el CVaR seguir siendo positivo: esa es la información de cola que la media sola no entrega.

Unidades: kilos. \(\widehat{\mathrm{CVaR}}_{0{,}90}(L^{\Delta})\) se lee como «déficit medio de meta conciliada en el \(10\,\%\) de réplicas con mayor incumplimiento ilustrativo».

### 2.5 Forma lineal, si se optimiza

Si se elige una política \(\pi\) dentro de un conjunto \(\Pi\) para minimizar el CVaR de la muestra, la forma de Rockafellar–Uryasev se escribe, con holguras \(u_i \ge 0\),

\[
\begin{aligned}
\min_{\pi \in \Pi,\ \zeta,\ u}
&\quad
\zeta + \frac{1}{(1-\alpha)N} \sum_{i=1}^{N} u_i \\
\text{s.a.}
&\quad
u_i \ge L_i(\pi) - \zeta,
\qquad
u_i \ge 0,
\qquad
i = 1,\ldots,N.
\end{aligned}
\]

Cada \(L_i(\pi)\) sale de una corrida del ABM. El programa es lineal en \((\zeta, u)\) cuando \(\pi\) está fija o cuando \(\Pi\) es un conjunto finito de políticas ya simuladas. El VRP diario actual no se convierte, por esta fórmula, en un programa lineal de horizonte completo: el ABM sigue siendo el simulador, y cada candidato de política se evalúa con las mismas \(N\) semillas.

v3 compara políticas fijas con el CVaR empírico de la sección 2.4. No resuelve todavía el programa lineal para elegir \(\pi\): el menú actual no es una búsqueda de la política de menor CVaR.

---

## 3. Políticas comparadas

### 3.1 Política de referencia: el VRP actual

La comparación principal, cuando el escenario lo admite, es en `penalolen_manzanas` con ruteo optimizado.

Esa política, \(\pi_{\mathrm{VRP}}\), es el VRP diario ya implementado:

- un vehículo por gestor;
- capacidad, jornada, tope de paradas y tiempos de servicio del YAML;
- paradas opcionales con penalización de no servicio;
- costo de arco igual a la distancia en metros;
- atraso de meta solo como prioridad suave: si \(\Delta^{\mathrm{meta}}(t) > 0{,}02 \cdot \max(1, M^{\mathrm{tray}}(t))\), suben las prioridades de bateas más llenas y de hogares en manzanas con más \(n_{\mathrm{hog}}\);
- el solver usa un límite corto de tiempo y no certifica el óptimo global.

El heurístico de camino más corto sigue siendo el modo por defecto de v1 y v2. Se informa como referencia adicional, con las mismas semillas. No sustituye al VRP como política de referencia de esta comparación.

En v2, heurístico y OR-Tools siguen minimizando distancia. El rechazo y los destinos por materialidad ya existen; la política de ruteo no los usa como objetivo.

### 3.2 Lo que se evalúa, y la política alternativa que no se implementó

La política alternativa de la formulación, \(\pi_{\mathrm{CVaR}}\), sería una regla de operación cuyo criterio de elección es

\[
\min_{\pi \in \Pi} \mathrm{CVaR}_{\alpha}\bigl(L^{\Delta}(\pi)\bigr).
\]

Esa política **no está implementada**. Exigiría un menú de ruteo distinto de minimizar distancia, y costos o conducta que el piloto no tiene. No se inventaron costos por metro, por hora o por kg rechazado, ni una conducta nueva de hogares, ni una regla de destino distinta del barajado actual.

v3 evalúa, con las mismas semillas, las políticas que el código ya puede correr:

- v1 heurístico;
- v2 heurístico;
- en manzanas: v1 VRP optimizado y v2 VRP optimizado (prioridad de meta `auto`, la regla ya existente);
- en manzanas: v2 VRP con prioridad de meta **siempre activa**. Esa variante reutiliza los mismos multiplicadores de la prioridad suave; no introduce costos nuevos.

Cualquier ranking de CVaR entre esas políticas es ilustrativo. No elige \(\pi_{\mathrm{CVaR}}\).

### 3.3 Qué decisión podría cambiar más adelante

Hoy el VRP cambia, cada día, qué paradas entran a la ruta y en qué orden, bajo capacidad, jornada y tope de paradas. La meta solo repondera la penalización de omitir una parada.

Si más adelante se minimizara el CVaR de \(L^{\Delta}\), podrían cambiar:

- el conjunto de paradas servidas un día con atraso de cola, aunque el recorrido en metros sea mayor;
- el orden de visita, si adelantar un kg cambia la fecha en que ese kg puede conciliarse;
- el depósito de término, solo si esa elección altera los kg que llegan a pretratamiento a tiempo;
- en v2, el destino de un lote entre valorizadoras permitidas, si el tope diario y el rechazo cambian los tickets.

La generación de hogares, la entrega voluntaria, los retardos piloto y el factor de conciliación \(0{,}15\) siguen siendo las reglas de v1 y v2. v3 no las cambia.

Sin un costo por metro, por hora o por kg rechazado, minimizar solo el CVaR de la brecha puede alargar rutas o saturar un destino. El VRP actual conserva capacidad, jornada y tope de paradas como restricciones duras. Esas restricciones seguirían acotando \(\Pi\) mientras no haya costos.

### 3.4 Datos que faltan

El piloto no tiene, y esta formulación no introduce:

- costos de recolección, tarifas, ingresos por venta ni penalización monetaria de la brecha;
- conducta de hogares calibrada con datos observados (generación, entrega voluntaria y participación ante la IRA son supuestos o sorteos);
- rechazos, capacidades y retardos calibrados con la plataforma GIRO;
- metas oficiales ni porcentajes del DS N.º 12/2020;
- un plan de ruteo GIRO ni un óptimo certificado del VRP.

Mientras esos datos falten, \(\widehat{\mathrm{CVaR}}_{0{,}90}\) compara políticas **bajo los supuestos ya documentados del piloto**. Un ranking de CVaR ilustrativo no es una recomendación operativa ni una declaración de cumplimiento.

Para implementar \(\pi_{\mathrm{CVaR}}\) faltaría, como mínimo:

- un menú explícito de reglas de ruteo orientadas a kg que aún pueden conciliarse antes del cierre;
- costos por metro, por hora o por kg rechazado;
- una regla de destino entre valorizadoras permitidas distinta del barajado actual, si esa elección cambiara espera, rechazo y tickets;
- la forma lineal de Rockafellar–Uryasev sobre ese menú ya simulado.

---

## 4. Metodología de comparación

### 4.1 Qué se mantiene fijo

Cada comparación fija:

- escenario, horizonte y parámetros del YAML, salvo `--seed`, `--steps` y `--umbral`;
- nivel \(\alpha = 0{,}90\) por defecto;
- N: 40 por defecto en escenarios geo, 200 en abstracto, o el valor de `--replicas`.

Se cambia solo la política. En v2, la IRA nueva y la frecuencia se dejan iguales en ambas políticas, salvo que el experimento declare lo contrario (`--ira-nueva`, `--frecuencia`).

v1 y v2 no se reescriben para este cálculo. El CVaR se obtiene de las salidas que esas versiones ya producen: `brecha_meta`, `kg_conciliados`, `meta_anual_kg` y, en v2, `kg_rechazo_valorizadora`.

### 4.2 Mismas semillas

Se usa la misma lista de semillas para cada política:

\[
s_i = s_0 + i - 1, \qquad i = 1,\ldots,N,
\]

con \(s_0\) igual a la semilla del escenario (7 en los YAML de Peñalolén, 42 en abstracto), salvo que se declare otra semilla inicial.

La réplica \(i\) de una política y la réplica \(i\) de otra comparten \(s_i\). Así la diferencia de pérdidas de esa semilla aísla el cambio de política, dentro de lo que el generador permite. Si una política consume sorteos adicionales, las trayectorias dejan de estar acopladas día a día; la comparación sigue usando la misma lista de semillas y se declara ese desacople. v1 y v2 no consumen el generador igual, porque v2 etiqueta materialidades y baraja destinos.

El VRP con `vrp_time_limit_ms` puede devolver conciliados distintos al repetir la misma semilla. El heurístico sí reproduce la trayectoria. La comparación VRP usa igual la lista de semillas, y declara esa no reproducción.

`--modelo v3` corre el lote. v1 y v2 siguen siendo una réplica por ejecución.

### 4.3 Qué se informa

Para cada política, y para la pérdida principal \(L^{\Delta}\):

| Magnitud | Qué es |
| --- | --- |
| Media | \(\frac{1}{N}\sum_i L_i\) |
| VaR | \(\widehat{\mathrm{VaR}}_{0{,}90}\) |
| CVaR | \(\widehat{\mathrm{CVaR}}_{0{,}90}\) |
| Media de conciliados | \(\frac{1}{N}\sum_i C_i\) |

Se informa también, como contexto y no como sustituto del CVaR:

- media de \(\Delta^{\mathrm{meta}}(T-1)\) con signo;
- fracción de réplicas con \(L^{\Delta} = 0\);
- \(N\), \(\alpha\), lista o rango de semillas, escenario, modelo, ruteo y horizonte;
- la misma tabla para \(L^{\mathrm{tray}}\);
- en políticas v2, la misma tabla para \(L^{\rho}\).

La lectura es comparativa: una política tiene menor riesgo de cola si su CVaR de \(L^{\Delta}\) es menor, con la media y el VaR a la vista. Un CVaR más bajo no autoriza a decir que la meta ilustrativa se cumple, ni que se cumple una meta legal.

La tabla de la corrida documentada está en `docs/comparacion-v3.md`.

### 4.4 Qué no se declara

El informe de v3 no declara:

- cumplimiento legal ni incumplimiento legal;
- porcentajes, metas o sanciones del DS N.º 12/2020;
- resultados de la plataforma GIRO;
- que el VRP actual o una política de CVaR sea un plan de ruteo calibrado.

Los YAML y las metas en kg siguen siendo supuestos ilustrativos. \(\alpha = 0{,}90\) y el N usado también lo son.

---

## 5. Relación con v1 y v2

- v1 sigue siendo la versión por defecto. Una categoría agregada. Sin rechazo de valorizadora. El CVaR de \(L^{\Delta}\) se calcula sobre sus salidas actuales; v1 no cambia.
- v2 sigue apagada por defecto. Conserva materialidades, categorías, y en manzanas canales, cobertura, frecuencia e IRA ilustrativa. El CVaR de \(L^{\Delta}\) usa la misma meta agregada que v2 ya fija. El CVaR de \(L^{\rho}\) usa el rechazo que v2 ya acumula. Una corrida v2 no cambia de resultado.
- v3 añade `--modelo v3` y el selector de Streamlit. Evalúa la cola y compara el menú de la sección 3.2. No implementa \(\pi_{\mathrm{CVaR}}\).

La formulación matemática de las reglas implementadas sigue en `formulacion-matematica.md`. Este texto no la reemplaza.

---

## 6. Qué queda para más adelante: aprendizaje por refuerzo

El CVaR de esta nota es una medida de la distribución de pérdidas de una política fija, estimada con réplicas del ABM.

El aprendizaje por refuerzo —un agente que elija rutas, destinos o frecuencias a partir de recompensas observadas en el simulador, y que pueda optimizar un CVaR o un costo medio— queda fuera de v3. Requiere, entre otras cosas, una definición de estado, acción y recompensa, un presupuesto de entrenamiento y una validación con semillas distintas de las de entrenamiento. Esos elementos no están en el piloto actual.

Hasta que exista esa etapa, y hasta que exista un menú de políticas CVaR con costos, la comparación es entre políticas ya existentes, evaluadas con media, VaR y CVaR bajo los supuestos del ABM.
