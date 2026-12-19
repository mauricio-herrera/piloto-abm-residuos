; Piloto ABM — Red de captación GIRO (Ley REP)
; Basado en Ideas FONDEF GIRO (borrador dic. 2026).
; Abrir en NetLogo 6.x o 7.x: File → Open → este archivo → setup → go

breed [hogares hogar]
breed [gestores gestor]
breed [recicladores reciclador]
breed [bateas batea]
breed [puntos-limpios punto-limpio]
breed [pretratamientos pretratamiento]
breed [valorizadoras valorizadora]

hogares-own [kg-pendiente]
gestores-own [ruta-patches carga-kg destino]
recicladores-own [kg-stock]
bateas-own [nivel-pct capacidad-kg tasa-llenado]
puntos-limpios-own [stock-kg]
pretratamientos-own [stock-patio-kg capacidad-dia]
valorizadoras-own [cola-pendiente recibidos-kg]

globals [
  tick-dia
  kg-recolectados
  kg-despachados-R
  kg-tickets-V
  kg-conciliados
  kg-meta
  kg-merma
  desbordes-bateas
  retiros-bateas
  compras-recicladores
  retardo-conciliacion
  pipeline-R   ; lista de [tick-despacho kg]
]

to setup
  clear-all
  set tick-dia 0
  set kg-recolectados 0
  set kg-despachados-R 0
  set kg-tickets-V 0
  set kg-conciliados 0
  set kg-merma 0
  set desbordes-bateas 0
  set retiros-bateas 0
  set compras-recicladores 0
  set kg-meta meta-anual-kg
  set retardo-conciliacion retardo-dias
  set pipeline-R []

  ask patches [
    set pcolor 58 + random 3
    if pxcor > 8 [ set pcolor 95 ] ; zona industrial / valorización
  ]

  ; Territorio comunal: hogares en manzanas (izq-centro)
  create-hogares n-hogares [
    set shape "house"
    set color 35
    set size 0.9
    setxy (random-float 14 - 8) (random-float 14 - 7)
    set kg-pendiente 0
  ]

  create-gestores n-gestores [
    set shape "truck"
    set color 15
    set size 1.4
    setxy (random-float 8 - 6) (random-float 8 - 4)
    set carga-kg 0
    set ruta-patches []
    set destino nobody
  ]

  create-recicladores n-recicladores [
    set shape "person"
    set color 25
    set size 1.1
    setxy (random-float 6 - 7) (random-float 6 - 2)
    set kg-stock random-float 40 + 10
  ]

  create-bateas n-bateas [
    set shape "box"
    set color 45
    set size 1.3
    setxy (random-float 12 - 7) (random-float 12 - 6)
    set capacidad-kg capacidad-batea
    set nivel-pct random-float 40
    set tasa-llenado 3 + random-float 6
  ]

  create-puntos-limpios 1 [
    set shape "building store"
    set color 65
    set size 2.2
    setxy -2 6
    set stock-kg 0
    ask patch-here [ set pcolor 67 ]
  ]

  create-pretratamientos 1 [
    set shape "factory"
    set color 85
    set size 2.4
    setxy 4 2
    set stock-patio-kg 0
    set capacidad-dia capacidad-pretratamiento
    ask patch-here [ set pcolor 87 ]
  ]

  create-valorizadoras n-valorizadoras [
    set shape "circle"
    set color 125
    set size 2
    setxy (10 + random-float 3) (random-float 8 - 4)
    set cola-pendiente []
    set recibidos-kg 0
    ask patch-here [ set pcolor 115 ]
  ]

  reset-ticks
end

to go
  if ticks >= horizonte-dias [ stop ]
  set tick-dia ticks

  generar-residuos
  gestores-recolectan
  vecinos-entregan
  recicladores-venden
  bateas-se-llenan
  retirar-bateas
  punto-limpio-despacha
  pretratamiento-procesa
  valorizadoras-emiten-tickets
  conciliar-meta

  tick
end

; --- Hogares generan residuos (sin registro fino por hogar) ---
to generar-residuos
  ask hogares [
    let gen generacion-hogar-dia * (0.7 + random-float 0.6)
    set kg-pendiente kg-pendiente + gen
  ]
end

; --- Gestores de base: rutas comunales → punto limpio / pretratamiento ---
to gestores-recolectan
  ask gestores [
    let objetivo one-of hogares with [kg-pendiente > 2]
    if objetivo != nobody [
      face objetivo
      fd 1
      if distance objetivo < 1.5 [
        let toma min (list [kg-pendiente] of objetivo capacidad-camion)
        ask objetivo [ set kg-pendiente kg-pendiente - toma ]
        set carga-kg carga-kg + toma
        set kg-recolectados kg-recolectados + toma
      ]
    ]
    if carga-kg >= capacidad-camion * 0.6 [
      let dest one-of (turtle-set puntos-limpios pretratamientos)
      face dest
      fd 1.2
      if distance dest < 1.8 [
        ask dest [
          if is-punto-limpio? self [ set stock-kg stock-kg + [carga-kg] of myself ]
          if is-pretratamiento? self [ set stock-patio-kg stock-patio-kg + [carga-kg] of myself ]
        ]
        set carga-kg 0
      ]
    ]
  ]
end

; --- Entrega voluntaria a bateas / puntos limpios ---
to vecinos-entregan
  ask hogares with [kg-pendiente > 5] [
    if random-float 1 < 0.25 [
      let dest one-of (turtle-set bateas puntos-limpios)
      if dest != nobody [
        let entrega min (list kg-pendiente 8)
        set kg-pendiente kg-pendiente - entrega
        ask dest [
          if is-batea? self [
            set nivel-pct min (list 100 (nivel-pct + 100 * entrega / capacidad-kg))
          ]
          if is-punto-limpio? self [
            set stock-kg stock-kg + entrega
          ]
        ]
      ]
    ]
  ]
end

; --- Compras a recicladores (guía + pesaje) ---
to recicladores-venden
  ask recicladores [
    set kg-stock kg-stock + random-float 8
    if kg-stock > 15 and random-float 1 < 0.4 [
      let venta min (list kg-stock (10 + random-float 20))
      set kg-stock kg-stock - venta
      set compras-recicladores compras-recicladores + venta
      ask one-of pretratamientos [
        set stock-patio-kg stock-patio-kg + venta
      ]
      set kg-recolectados kg-recolectados + venta
    ]
  ]
end

; --- Bateas: llenado + lectura a ojo ruidosa ---
to bateas-se-llenan
  ask bateas [
    set nivel-pct min (list 110 (nivel-pct + tasa-llenado * (0.8 + random-float 0.4)))
    if nivel-pct > 100 [
      set desbordes-bateas desbordes-bateas + 1
      set nivel-pct 100
    ]
  ]
end

to-report nivel-a-ojo [b]
  ; sensor humano ordinal/ruidoso (±15 puntos)
  let real [nivel-pct] of b
  report max (list 0 (min (list 100 (real + random-float 30 - 15))))
end

; --- Política simple de retiro: umbral visual ---
to retirar-bateas
  ask bateas [
    let visto nivel-a-ojo self
    if visto >= umbral-retiro [
      let kg (nivel-pct / 100) * capacidad-kg
      set nivel-pct 0
      set retiros-bateas retiros-bateas + 1
      ask one-of pretratamientos [
        set stock-patio-kg stock-patio-kg + kg
      ]
      set kg-recolectados kg-recolectados + kg
    ]
  ]
end

; --- Punto limpio despacha a pretratamiento ---
to punto-limpio-despacha
  ask puntos-limpios [
    if stock-kg > 40 [
      let lote min (list stock-kg 60)
      set stock-kg stock-kg - lote
      ask one-of pretratamientos [
        set stock-patio-kg stock-patio-kg + lote
      ]
    ]
  ]
end

; --- Pretratamiento: capacidad diaria, merma, despacho R ---
to pretratamiento-procesa
  ask pretratamientos [
    let procesable min (list stock-patio-kg capacidad-dia)
    if procesable > 0 [
      let merma procesable * (fraccion-merma * (0.7 + random-float 0.6))
      let despacho procesable - merma
      set stock-patio-kg stock-patio-kg - procesable
      set kg-merma kg-merma + merma
      set kg-despachados-R kg-despachados-R + despacho
      ; pipeline hacia valorizadora con retardo de ticket
      set pipeline-R lput (list ticks despacho) pipeline-R
      ask one-of valorizadoras [
        set cola-pendiente lput (list (ticks + retardo-ticket-V) despacho) cola-pendiente
      ]
    ]
  ]
end

; --- Valorizadoras emiten ticket V tras retardo ---
to valorizadoras-emiten-tickets
  ask valorizadoras [
    let restantes []
    foreach cola-pendiente [ item-cola ->
      let t-listo item 0 item-cola
      let kg item 1 item-cola
      ifelse ticks >= t-listo [
        ; ruido leve en ticket V vs despacho R
        let ticket kg * (0.95 + random-float 0.08)
        set recibidos-kg recibidos-kg + ticket
        set kg-tickets-V kg-tickets-V + ticket
        set pipeline-R lput (list ticks ticket) pipeline-R
      ] [
        set restantes lput item-cola restantes
      ]
    ]
    set cola-pendiente restantes
  ]
end

; --- Conciliación R vs V: solo entonces cuenta en la meta ---
to conciliar-meta
  ; simplificación piloto: cada tick se concilia una fracción de tickets V
  ; con retardo adicional (cierre / casos)
  if ticks > retardo-conciliacion [
    let delta max 0 (kg-tickets-V - kg-conciliados)
    let conciliable delta * 0.15
    if conciliable > 0 [
      set kg-conciliados kg-conciliados + conciliable
    ]
  ]
end

; --- Monitores auxiliares ---
to-report avance-meta
  ifelse kg-meta > 0
  [ report 100 * kg-conciliados / kg-meta ]
  [ report 0 ]
end

to-report kg-en-transito-info
  ; kilos ya despachados/ticketeados que la meta aún no ve
  report max 0 (kg-tickets-V - kg-conciliados)
end
@#$#@#$#@
GRAPHICS-WINDOW
210
10
746
547
-1
-1
16.0
1
10
1
1
1
0
0
0
1
-16
16
-16
16
1
1
1
ticks
30.0

BUTTON
20
20
96
53
NIL
setup
NIL
1
T
OBSERVER
NIL
NIL
NIL
NIL
1

BUTTON
105
20
168
53
NIL
go
T
1
T
OBSERVER
NIL
NIL
NIL
NIL
1

BUTTON
20
60
96
93
un paso
go
NIL
1
T
OBSERVER
NIL
NIL
NIL
NIL
1

SLIDER
20
110
192
143
n-hogares
n-hogares
20
200
80.0
5
1
NIL
HORIZONTAL

SLIDER
20
150
192
183
n-gestores
n-gestores
1
12
4.0
1
1
NIL
HORIZONTAL

SLIDER
20
190
192
223
n-recicladores
n-recicladores
0
10
3.0
1
1
NIL
HORIZONTAL

SLIDER
20
230
192
263
n-bateas
n-bateas
1
12
5.0
1
1
NIL
HORIZONTAL

SLIDER
20
270
192
303
n-valorizadoras
n-valorizadoras
1
4
2.0
1
1
NIL
HORIZONTAL

SLIDER
20
310
192
343
umbral-retiro
umbral-retiro
40
100
75.0
5
1
%
HORIZONTAL

SLIDER
20
350
192
383
capacidad-batea
capacidad-batea
50
400
150.0
10
1
kg
HORIZONTAL

SLIDER
20
390
192
423
capacidad-camion
capacidad-camion
20
200
80.0
5
1
kg
HORIZONTAL

SLIDER
20
430
192
463
capacidad-pretratamiento
capacidad-pretratamiento
20
300
100.0
10
1
kg/día
HORIZONTAL

SLIDER
20
470
192
503
generacion-hogar-dia
generacion-hogar-dia
0.1
5
0.8
0.1
1
kg
HORIZONTAL

SLIDER
20
510
192
543
fraccion-merma
fraccion-merma
0
0.3
0.08
0.01
1
NIL
HORIZONTAL

SLIDER
760
20
960
53
meta-anual-kg
meta-anual-kg
1000
50000
8000.0
500
1
kg
HORIZONTAL

SLIDER
760
60
960
93
retardo-dias
retardo-dias
0
30
7.0
1
1
días
HORIZONTAL

SLIDER
760
100
960
133
retardo-ticket-V
retardo-ticket-V
0
21
3.0
1
1
días
HORIZONTAL

SLIDER
760
140
960
173
horizonte-dias
horizonte-dias
30
365
120.0
10
1
NIL
HORIZONTAL

MONITOR
760
190
960
235
kg recolectados
kg-recolectados
1
1
11

MONITOR
760
240
960
285
kg despachados R
kg-despachados-R
1
1
11

MONITOR
760
290
960
335
kg tickets V
kg-tickets-V
1
1
11

MONITOR
760
340
960
385
kg conciliados (meta)
kg-conciliados
1
1
11

MONITOR
760
390
960
435
% avance meta
avance-meta
1
1
11

MONITOR
760
440
960
485
kg no vistos por meta
kg-en-transito-info
1
1
11

MONITOR
760
490
860
535
desbordes
desbordes-bateas
0
1
11

MONITOR
870
490
960
535
retiros
retiros-bateas
0
1
11

PLOT
210
555
560
725
Flujo y meta REP
día
kg acumulados
0.0
120.0
0.0
8000.0
true
true
"" ""
PENS
"recolectado" 1.0 0 -13791810 true "" "plot kg-recolectados"
"despacho R" 1.0 0 -955883 true "" "plot kg-despachados-R"
"ticket V" 1.0 0 -5825686 true "" "plot kg-tickets-V"
"conciliado" 1.0 0 -10899396 true "" "plot kg-conciliados"
"meta" 1.0 0 -2674135 true "" "plot kg-meta"

PLOT
570
555
960
725
Bateas y merma
día
valor
0.0
120.0
0.0
100.0
true
true
"" ""
PENS
"nivel medio %" 1.0 0 -955883 true "" "plot mean [nivel-pct] of bateas"
"merma acum." 1.0 0 -7500403 true "" "plot kg-merma"

@#$#@#$#@
;; NetLogo model info
@#$#@#$#@
@#$#@#$#@
default
true
0
Polygon -7500403 true true 150 5 40 250 150 205 260 250

box
false
0
Polygon -7500403 true true 150 285 285 225 285 75 150 135
Polygon -7500403 true true 150 135 15 75 150 15 285 75
Polygon -7500403 true true 15 75 15 225 150 285 150 135
Line -16777216 false 150 285 150 135
Line -16777216 false 150 135 15 75
Line -16777216 false 150 135 285 75

building store
false
0
Rectangle -7500403 true true 30 45 270 270
Rectangle -16777216 true false 60 75 105 210
Rectangle -16777216 true false 165 75 210 210
Rectangle -16777216 true false 60 240 255 255
Rectangle -16777216 false false 30 45 270 270

circle
false
0
Circle -7500403 true true 0 0 300

factory
false
0
Rectangle -7500403 true true 76 26 244 270
Rectangle -7500403 true true 195 65 259 120
Rectangle -7500403 true true 196 126 260 181
Line -16777216 false 75 210 90 195
Line -16777216 false 90 195 105 210
Line -16777216 false 105 210 120 195
Line -16777216 false 120 195 135 210
Line -16777216 false 135 210 150 195
Line -16777216 false 150 195 165 210
Line -16777216 false 165 210 180 195
Line -16777216 false 180 195 195 210
Rectangle -16777216 true false 90 75 120 105
Rectangle -16777216 true false 135 75 165 105
Rectangle -16777216 true false 180 75 210 105
Rectangle -7500403 true true 45 210 75 270
Rectangle -7500403 true true 225 210 255 270

house
false
0
Rectangle -7500403 true true 45 120 255 285
Rectangle -16777216 true false 120 210 180 285
Polygon -7500403 true true 15 120 150 15 285 120
Line -16777216 false 30 120 270 120

person
false
0
Circle -7500403 true true 110 5 80
Polygon -7500403 true true 105 90 120 195 90 285 105 300 135 300 150 225 165 300 195 300 210 285 180 195 195 90
Rectangle -7500403 true true 127 79 172 94
Polygon -7500403 true true 195 90 240 150 225 180 165 105
Polygon -7500403 true true 105 90 60 150 75 180 135 105

truck
false
0
Rectangle -7500403 true true 4 45 195 187
Polygon -7500403 true true 296 193 296 150 259 134 244 104 208 104 207 194
Rectangle -1 true false 195 60 195 105
Polygon -16777216 true false 238 112 252 141 219 141 218 112
Circle -16777216 true false 234 174 42
Rectangle -7500403 true true 181 185 214 194
Circle -16777216 true false 144 174 42
Circle -16777216 true false 24 174 42
Circle -7500403 false true 24 174 42
Circle -7500403 false true 144 174 42
Circle -7500403 false true 234 174 42
@#$#@#$#@
NetLogo 6.4.0
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
@#$#@#$#@
