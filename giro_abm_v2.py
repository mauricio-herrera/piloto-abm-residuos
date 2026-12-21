#!/usr/bin/env python3
"""Extensión v2 del piloto ABM. Corre si --modelo v2, y también como reglas diarias de v3.

Los supuestos viven en data/modelo_v2.yaml. No son datos GIRO ni cifras
del DS N.º 12/2020. La versión 1 no importa este módulo en su camino por defecto
salvo que el interruptor pida v2.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from giro_abm_piloto import (
    DATA_DIR,
    GiroRedCaptacion,
    Gestor,
    Hogar,
    Params,
    PuntoLimpio,
    Reciclador,
    Valorizadora,
)

CATS = ("domiciliaria", "no_domiciliaria")
CANALES_MANZANAS = ("puerta_a_puerta", "ira_punto_limpio", "reciclador")


def _empty_mix(mats: List[str]) -> Dict[str, Dict[str, float]]:
    return {c: {m: 0.0 for m in mats} for c in CATS}


def _mix_total(mix: Dict[str, Dict[str, float]]) -> float:
    return sum(v for cat in mix.values() for v in cat.values())


def _mix_add(dst: Dict[str, Dict[str, float]], src: Dict[str, Dict[str, float]]) -> None:
    for c in CATS:
        for m, kg in src.get(c, {}).items():
            dst[c][m] = dst[c].get(m, 0.0) + float(kg)


def _mix_scale_take(
    src: Dict[str, Dict[str, float]], kg: float, mats: List[str]
) -> Dict[str, Dict[str, float]]:
    taken = _empty_mix(mats)
    total = _mix_total(src)
    if kg <= 0 or total <= 1e-12:
        return taken
    frac = min(1.0, float(kg) / total)
    for c in CATS:
        for m in mats:
            piece = src[c].get(m, 0.0) * frac
            taken[c][m] = piece
            src[c][m] = max(0.0, src[c].get(m, 0.0) - piece)
    return taken


def load_modelo_v2() -> Dict[str, Any]:
    path = DATA_DIR / "modelo_v2.yaml"
    if not path.exists():
        raise FileNotFoundError(
            "Falta data/modelo_v2.yaml. Copia la carpeta data/ junto a los .py."
        )
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw["_yaml_path"] = str(path)
    return raw


def preparar_params_v2(params: Params) -> Params:
    """Carga supuestos v2 sin reinterpretar el YAML del escenario."""
    if params.v2 is None:
        params.v2 = load_modelo_v2()
    params.modelo = "v2"
    mats = params.v2.get("materialidades") or []
    meta = sum(float(m.get("meta_kg") or 0.0) for m in mats)
    if meta > 0:
        params.meta_anual_kg = meta
    return params


class GiroRedCaptacionV2(GiroRedCaptacion):
    """Misma cadena que v1, con materialidades, categorías y, en manzanas, canales."""

    def __init__(self, p: Params, scenario_meta: Optional[Dict[str, Any]] = None):
        preparar_params_v2(p)
        super().__init__(p, scenario_meta=scenario_meta)
        self.cfg = p.v2 or {}
        self.mats_cfg = list(self.cfg.get("materialidades") or [])
        self.mat_ids = [str(m["id"]) for m in self.mats_cfg] or ["A", "B", "C"]
        self.manzanas_v2 = p.scenario_id == "penalolen_manzanas"
        self.punto_limpio_2: Optional[PuntoLimpio] = None
        self._init_mixes()
        self._init_series_v2()
        if self.manzanas_v2 and self._ira_activa():
            self._colocar_ira_nueva()
        meta = dict(self.scenario_meta or {})
        supuestos = list(meta.get("supuestos") or [])
        supuestos.extend(self.cfg.get("supuestos") or [])
        meta["supuestos"] = supuestos
        meta["modelo"] = "v2"
        self.scenario_meta = meta

    def _init_mixes(self) -> None:
        shares = self._shares()
        for h in self.hogares:
            h.mix = _empty_mix(self.mat_ids)  # type: ignore[attr-defined]
        for g in self.gestores:
            g.mix = _empty_mix(self.mat_ids)  # type: ignore[attr-defined]
        for b in self.bateas:
            kg = (b.nivel_pct / 100.0) * b.capacidad_kg
            b.mix = self._mix_from_shares(kg, "domiciliaria", shares)  # type: ignore[attr-defined]
        for rec in self.recicladores:
            rec.mix = self._mix_from_shares(rec.kg_stock, "domiciliaria", shares)  # type: ignore[attr-defined]
        self.punto_limpio.mix = _empty_mix(self.mat_ids)  # type: ignore[attr-defined]
        self.pretratamiento.mix = _empty_mix(self.mat_ids)  # type: ignore[attr-defined]
        self.pretratamiento.espera = _empty_mix(self.mat_ids)  # type: ignore[attr-defined]
        for v in self.valorizadoras:
            v.mix_cola = []  # type: ignore[attr-defined]
            v.recibido_hoy = 0.0  # type: ignore[attr-defined]
            v.capacidad_dia = float(
                (self.cfg.get("valorizadora") or {}).get("capacidad_kg_dia") or 90.0
            )

    def _init_series_v2(self) -> None:
        self.kg_canal = {c: 0.0 for c in CANALES_MANZANAS}
        self.kg_canal_ira_nueva = 0.0
        self.hogares_cubiertos = set()
        self.kg_rechazo_val = 0.0
        self.kg_espera_val = 0.0
        self.kg_conc_mat = {m: 0.0 for m in self.mat_ids}
        self.kg_conc_cat = {c: 0.0 for c in CATS}
        self.kg_ticket_mat = {m: 0.0 for m in self.mat_ids}
        self.kg_ticket_cat = {c: 0.0 for c in CATS}
        self.contrafactual_ira: Optional[Dict[str, Any]] = None
        for key in (
            "cobertura_muestra",
            "rechazo_val",
            "espera_val",
            "canal_puerta_a_puerta",
            "canal_ira_punto_limpio",
            "canal_reciclador",
            "conciliados_domiciliaria",
            "conciliados_no_domiciliaria",
        ):
            self.hist[key] = []
        for m in self.mat_ids:
            self.hist[f"conciliados_{m}"] = []
            self.hist[f"meta_{m}"] = []

    def _shares(self) -> Dict[str, float]:
        raw = {
            str(m["id"]): max(0.0, float(m.get("fraccion_generacion") or 0.0))
            for m in self.mats_cfg
        }
        total = sum(raw.values()) or 1.0
        return {k: v / total for k, v in raw.items()}

    def _mat(self, mid: str) -> Dict[str, Any]:
        for m in self.mats_cfg:
            if str(m["id"]) == mid:
                return m
        return {"id": mid, "fraccion_merma": self.p.fraccion_merma, "fraccion_rechazo": 0.0, "meta_kg": 0.0, "destinos": []}

    def _mix_from_shares(
        self, kg: float, cat: str, shares: Dict[str, float]
    ) -> Dict[str, Dict[str, float]]:
        mix = _empty_mix(self.mat_ids)
        for m, sh in shares.items():
            if m in mix[cat]:
                mix[cat][m] = float(kg) * sh
        return mix

    def _ira_activa(self) -> bool:
        ira = self.cfg.get("ira_nueva") or {}
        return bool(ira.get("activa"))

    def _frecuencia(self) -> int:
        if not self.manzanas_v2:
            return 1
        return max(1, int(self.cfg.get("frecuencia_recoleccion_dias") or 1))

    def _colocar_ira_nueva(self) -> None:
        ira = self.cfg.get("ira_nueva") or {}
        lon = float(ira.get("lon") or -70.560)
        lat = float(ira.get("lat") or -33.470)
        if self.manzanas:
            lon, lat = self._snap_to_manzana(lon, lat)
        elif self.polygon is not None:
            # No consume el RNG de agentes: el snap a manzana sí puede hacerlo,
            # igual que PL1/PT1 en este escenario.
            pass
        self.punto_limpio_2 = PuntoLimpio(agent_id=str(ira.get("id") or "PL2"), x=lon, y=lat)
        self.punto_limpio_2.mix = _empty_mix(self.mat_ids)  # type: ignore[attr-defined]

    def _puntos_limpios(self) -> List[PuntoLimpio]:
        pts = [self.punto_limpio]
        if self.punto_limpio_2 is not None:
            pts.append(self.punto_limpio_2)
        return pts

    def _mas_cercano_pl(self, x: float, y: float) -> PuntoLimpio:
        pts = self._puntos_limpios()
        if len(pts) == 1:
            return pts[0]
        if self.router is not None:
            return min(pts, key=lambda pl: self.router.shortest_length_m(x, y, pl.x, pl.y))
        return min(pts, key=lambda pl: (pl.x - x) ** 2 + (pl.y - y) ** 2)

    def _v2_destino_entrega_pl(self, h: Hogar) -> PuntoLimpio:
        return self._mas_cercano_pl(h.x, h.y)

    def _v2_punto_descarga(self, g: Gestor) -> PuntoLimpio:
        return self._mas_cercano_pl(g.x, g.y)

    def _add_canal(self, canal: str, kg: float, pl: Optional[PuntoLimpio] = None) -> None:
        if not self.manzanas_v2 or kg <= 0:
            return
        if canal in self.kg_canal:
            self.kg_canal[canal] += kg
        if pl is not None and self.punto_limpio_2 is not None and pl.agent_id == self.punto_limpio_2.agent_id:
            self.kg_canal_ira_nueva += kg

    def _marcar_cobertura(self, h: Hogar) -> None:
        if self.manzanas_v2:
            self.hogares_cubiertos.add(h.agent_id)

    def cobertura_muestra(self) -> float:
        n = max(1, len(self.hogares))
        return len(self.hogares_cubiertos) / float(n)

    def step(self) -> None:
        for v in self.valorizadoras:
            v.recibido_hoy = 0.0  # type: ignore[attr-defined]
        self._generar_residuos()
        self._inyectar_no_domiciliaria()
        if self.t % self._frecuencia() == 0:
            self._gestores_recolectan()
        self._vecinos_entregan()
        self._participacion_ira_supuesto()
        self._recicladores_venden()
        self._bateas_se_llenan()
        if self.t % self._frecuencia() == 0:
            self._retirar_bateas()
        self._punto_limpio_despacha()
        self._pretratamiento_procesa()
        self._valorizadoras_emiten_tickets()
        self._conciliar_meta()
        self._record()
        self.t += 1

    def _generar_residuos(self) -> None:
        base = float(self.p.generacion_hogar_dia)
        shares = self._shares()
        for h in self.hogares:
            ruido = 0.7 + self.rng.random() * 0.6
            total = base * h.gen_factor * ruido
            mix = getattr(h, "mix")
            for m, sh in shares.items():
                mix["domiciliaria"][m] += total * sh
            h.kg_pendiente = _mix_total(mix)

    def _inyectar_no_domiciliaria(self) -> None:
        flujo = float((self.cfg.get("categorias") or {}).get("no_domiciliaria", {}).get("flujo_kg_dia") or 0.0)
        if flujo <= 0:
            return
        mix = self._mix_from_shares(flujo, "no_domiciliaria", self._shares())
        _mix_add(self.pretratamiento.mix, mix)  # type: ignore[attr-defined]
        self.pretratamiento.stock_patio_kg += flujo
        self.kg_recolectados += flujo

    def _participacion_ira_supuesto(self) -> None:
        """Participación extra ante la IRA nueva: supuesto, apagado por defecto."""
        if not self.manzanas_v2 or self.punto_limpio_2 is None:
            return
        extra = float((self.cfg.get("ira_nueva") or {}).get("participacion_extra") or 0.0)
        if extra <= 0:
            return
        for h in self.hogares:
            if h.kg_pendiente > 5 and self.rng.random() < extra:
                entrega = min(h.kg_pendiente, 8.0)
                taken = _mix_scale_take(h.mix, entrega, self.mat_ids)  # type: ignore[attr-defined]
                h.kg_pendiente -= entrega
                _mix_add(self.punto_limpio_2.mix, taken)  # type: ignore[attr-defined]
                self.punto_limpio_2.stock_kg += entrega
                self._marcar_cobertura(h)
                self._add_canal("ira_punto_limpio", entrega, self.punto_limpio_2)

    def _v2_after_pickup_hogar(self, g: Gestor, h: Hogar, toma: float) -> None:
        if toma <= 0:
            return
        taken = _mix_scale_take(h.mix, toma, self.mat_ids)  # type: ignore[attr-defined]
        _mix_add(g.mix, taken)  # type: ignore[attr-defined]
        h.kg_pendiente = _mix_total(h.mix)  # type: ignore[attr-defined]
        self._marcar_cobertura(h)
        self._add_canal("puerta_a_puerta", toma)

    def _v2_after_pickup_batea(self, g: Gestor, b: Batea, toma: float) -> None:
        if toma <= 0:
            return
        taken = _mix_scale_take(b.mix, toma, self.mat_ids)  # type: ignore[attr-defined]
        _mix_add(g.mix, taken)  # type: ignore[attr-defined]

    def _v2_after_unload(self, g: Gestor, dest: str) -> None:
        kg = float(g.carga_kg)
        if kg <= 0:
            return
        taken = _mix_scale_take(g.mix, kg, self.mat_ids)  # type: ignore[attr-defined]
        if dest == "pl":
            pl = self._v2_punto_descarga(g)
            _mix_add(pl.mix, taken)  # type: ignore[attr-defined]
        else:
            _mix_add(self.pretratamiento.mix, taken)  # type: ignore[attr-defined]

    def _v2_after_entrega(self, h: Hogar, entrega: float, dest: str, site: Any) -> None:
        taken = _mix_scale_take(h.mix, entrega, self.mat_ids)  # type: ignore[attr-defined]
        h.kg_pendiente = _mix_total(h.mix)  # type: ignore[attr-defined]
        _mix_add(site.mix, taken)
        self._marcar_cobertura(h)
        if dest == "pl":
            self._add_canal("ira_punto_limpio", entrega, site)
        elif dest == "batea":
            self._add_canal("ira_punto_limpio", entrega)

    def _recicladores_venden(self) -> None:
        shares = self._shares()
        for rec in self.recicladores:
            extra = self.rng.uniform(0, 8)
            rec.kg_stock += extra
            _mix_add(rec.mix, self._mix_from_shares(extra, "domiciliaria", shares))  # type: ignore[attr-defined]
            if rec.kg_stock > 15 and self.rng.random() < 0.4:
                venta = min(rec.kg_stock, 10 + self.rng.uniform(0, 20))
                rec.kg_stock -= venta
                taken = _mix_scale_take(rec.mix, venta, self.mat_ids)  # type: ignore[attr-defined]
                self.compras += venta
                _mix_add(self.pretratamiento.mix, taken)  # type: ignore[attr-defined]
                self.pretratamiento.stock_patio_kg += venta
                self.kg_recolectados += venta
                self._add_canal("reciclador", venta)

    def _v2_after_venta_reciclador(self, rec: Reciclador, venta: float) -> None:
        # La venta v2 se resuelve en _recicladores_venden para no duplicar el mix.
        return

    def _v2_after_llenado_batea(self, b: Batea, nivel_antes: float) -> None:
        delta_pct = max(0.0, min(b.nivel_pct, 100.0) - min(nivel_antes, 100.0))
        kg = delta_pct / 100.0 * b.capacidad_kg
        if kg <= 0:
            return
        _mix_add(b.mix, self._mix_from_shares(kg, "domiciliaria", self._shares()))  # type: ignore[attr-defined]

    def _v2_after_retiro_patio(self, b: Batea, kg: float) -> None:
        taken = _mix_scale_take(b.mix, kg, self.mat_ids)  # type: ignore[attr-defined]
        _mix_add(self.pretratamiento.mix, taken)  # type: ignore[attr-defined]
        b.mix = _empty_mix(self.mat_ids)  # type: ignore[attr-defined]

    def _punto_limpio_despacha(self) -> None:
        for pl in self._puntos_limpios():
            if pl.stock_kg > 40:
                lote = min(pl.stock_kg, 60.0)
                taken = _mix_scale_take(pl.mix, lote, self.mat_ids)  # type: ignore[attr-defined]
                pl.stock_kg -= lote
                _mix_add(self.pretratamiento.mix, taken)  # type: ignore[attr-defined]
                self.pretratamiento.stock_patio_kg += lote

    def _pretratamiento_procesa(self) -> None:
        pt = self.pretratamiento
        self._intentar_despacho_espera()
        procesable = min(pt.stock_patio_kg, pt.capacidad_dia)
        if procesable <= 0:
            self.kg_espera_val = _mix_total(pt.espera)  # type: ignore[attr-defined]
            return
        taken = _mix_scale_take(pt.mix, procesable, self.mat_ids)  # type: ignore[attr-defined]
        pt.stock_patio_kg -= procesable
        merma_total = 0.0
        neto = _empty_mix(self.mat_ids)
        for c in CATS:
            for m in self.mat_ids:
                kg = taken[c][m]
                if kg <= 0:
                    continue
                frac = float(self._mat(m).get("fraccion_merma") or self.p.fraccion_merma)
                merma = kg * (frac * (0.7 + self.rng.random() * 0.6))
                merma_total += merma
                neto[c][m] = max(0.0, kg - merma)
        self.kg_merma += merma_total
        _mix_add(pt.espera, neto)  # type: ignore[attr-defined]
        self._intentar_despacho_espera()
        self.kg_espera_val = _mix_total(pt.espera)  # type: ignore[attr-defined]

    def _destinos_mat(self, mid: str) -> List[Valorizadora]:
        wanted = [str(x) for x in (self._mat(mid).get("destinos") or [])]
        if not wanted:
            return list(self.valorizadoras)
        elegidas = [v for v in self.valorizadoras if v.agent_id in wanted]
        return elegidas or list(self.valorizadoras)

    def _intentar_despacho_espera(self) -> None:
        pt = self.pretratamiento
        espera = pt.espera  # type: ignore[attr-defined]
        for c in CATS:
            for m in self.mat_ids:
                kg = espera[c][m]
                if kg <= 1e-9:
                    continue
                destinos = self._destinos_mat(m)
                self.rng.shuffle(destinos)
                enviado = 0.0
                for val in destinos:
                    libre = max(0.0, float(val.capacidad_dia) - float(val.recibido_hoy))  # type: ignore[attr-defined]
                    if libre <= 1e-9:
                        continue
                    sale = min(kg - enviado, libre)
                    if sale <= 0:
                        continue
                    rechazo = sale * float(self._mat(m).get("fraccion_rechazo") or 0.0)
                    aceptado = max(0.0, sale - rechazo)
                    val.recibido_hoy += sale  # type: ignore[attr-defined]
                    self.kg_rechazo_val += rechazo
                    self.kg_despachados_r += aceptado
                    val.cola.append((self.t + self.p.retardo_ticket_v, aceptado))
                    val.mix_cola.append(  # type: ignore[attr-defined]
                        (self.t + self.p.retardo_ticket_v, aceptado, m, c)
                    )
                    enviado += sale
                    if enviado >= kg - 1e-9:
                        break
                espera[c][m] = max(0.0, kg - enviado)

    def _valorizadoras_emiten_tickets(self) -> None:
        for v in self.valorizadoras:
            restantes_mix = []
            for t_listo, kg, mat, cat in getattr(v, "mix_cola", []):
                if self.t >= t_listo:
                    ticket = kg * (0.95 + self.rng.random() * 0.08)
                    v.recibidos_kg += ticket
                    self.kg_tickets_v += ticket
                    self.kg_ticket_mat[mat] = self.kg_ticket_mat.get(mat, 0.0) + ticket
                    self.kg_ticket_cat[cat] = self.kg_ticket_cat.get(cat, 0.0) + ticket
                else:
                    restantes_mix.append((t_listo, kg, mat, cat))
            v.mix_cola = restantes_mix  # type: ignore[attr-defined]
            v.cola = [(t, kg) for t, kg, _m, _c in restantes_mix]

    def _conciliar_meta(self) -> None:
        if self.t > self.p.retardo_dias:
            delta = max(0.0, self.kg_tickets_v - self.kg_conciliados)
            paso = delta * 0.15
            self.kg_conciliados += paso
            for m in self.mat_ids:
                d_m = max(0.0, self.kg_ticket_mat.get(m, 0.0) - self.kg_conc_mat.get(m, 0.0))
                self.kg_conc_mat[m] = self.kg_conc_mat.get(m, 0.0) + d_m * 0.15
            for c in CATS:
                d_c = max(0.0, self.kg_ticket_cat.get(c, 0.0) - self.kg_conc_cat.get(c, 0.0))
                self.kg_conc_cat[c] = self.kg_conc_cat.get(c, 0.0) + d_c * 0.15

    def _record(self) -> None:
        super()._record()
        self.hist["cobertura_muestra"].append(
            self.cobertura_muestra() if self.manzanas_v2 else 0.0
        )
        self.hist["rechazo_val"].append(self.kg_rechazo_val)
        self.hist["espera_val"].append(self.kg_espera_val)
        self.hist["canal_puerta_a_puerta"].append(self.kg_canal["puerta_a_puerta"])
        self.hist["canal_ira_punto_limpio"].append(self.kg_canal["ira_punto_limpio"])
        self.hist["canal_reciclador"].append(self.kg_canal["reciclador"])
        self.hist["conciliados_domiciliaria"].append(self.kg_conc_cat["domiciliaria"])
        self.hist["conciliados_no_domiciliaria"].append(self.kg_conc_cat["no_domiciliaria"])
        for m in self.mat_ids:
            self.hist[f"conciliados_{m}"].append(self.kg_conc_mat.get(m, 0.0))
            self.hist[f"meta_{m}"].append(float(self._mat(m).get("meta_kg") or 0.0))

    def resumen_v2(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "nota_v2": (
                "Supuestos ilustrativos. No son datos GIRO ni cifras del DS 12/2020. "
                "No declara cumplimiento legal."
            ),
            "kg_conciliados_domiciliaria": round(self.kg_conc_cat["domiciliaria"], 1),
            "kg_conciliados_no_domiciliaria": round(self.kg_conc_cat["no_domiciliaria"], 1),
            "kg_rechazo_valorizadora": round(self.kg_rechazo_val, 1),
            "kg_espera_valorizadora": round(self.kg_espera_val, 1),
            "frecuencia_recoleccion_dias": self._frecuencia(),
            "punto_verde": False,
        }
        for m in self.mat_ids:
            meta = float(self._mat(m).get("meta_kg") or 0.0)
            conc = self.kg_conc_mat.get(m, 0.0)
            out[f"conciliados_{m}"] = round(conc, 1)
            out[f"meta_{m}_kg"] = meta
            out[f"avance_meta_{m}_ilustrativa_pct"] = round(
                100.0 * conc / meta, 2
            ) if meta > 0 else 0.0
        if self.manzanas_v2:
            out["cobertura_muestra"] = round(self.cobertura_muestra(), 4)
            out["hogares_muestra_cubiertos"] = len(self.hogares_cubiertos)
            out["hogares_muestra"] = len(self.hogares)
            out["etiqueta_cobertura"] = "cobertura de la muestra"
            for canal, kg in self.kg_canal.items():
                out[f"canal_{canal}_kg"] = round(kg, 1)
            out["ira_nueva"] = bool(self.punto_limpio_2 is not None)
            out["kg_captados_ira_nueva"] = round(self.kg_canal_ira_nueva, 1)
        if self.contrafactual_ira:
            out["ira_contrafactual"] = self.contrafactual_ira
        return out


def completar_contrafactual_ira(model: GiroRedCaptacion, steps: Optional[int] = None) -> None:
    """Con la misma semilla, separa captación de la IRA nueva y cambio en otros canales."""
    if not isinstance(model, GiroRedCaptacionV2):
        return
    if not model.manzanas_v2 or model.punto_limpio_2 is None:
        return
    if model.contrafactual_ira is not None:
        return
    params = copy.deepcopy(model.p)
    if params.v2 is None:
        return
    params.v2 = copy.deepcopy(params.v2)
    params.v2.setdefault("ira_nueva", {})["activa"] = False
    base = GiroRedCaptacionV2(params, scenario_meta=model.scenario_meta)
    base.run(steps=steps if steps is not None else model.p.horizonte_dias)
    canales_con = dict(model.kg_canal)
    canales_sin = dict(base.kg_canal)
    sitio = float(model.kg_canal_ira_nueva)
    # El canal IRA incluye el sitio nuevo; el cambio de los otros flujos se lee aparte.
    ira_previa_con = canales_con.get("ira_punto_limpio", 0.0) - sitio
    cambio = {
        "puerta_a_puerta": round(
            canales_con.get("puerta_a_puerta", 0.0) - canales_sin.get("puerta_a_puerta", 0.0),
            1,
        ),
        "ira_punto_limpio_sin_sitio_nuevo": round(
            ira_previa_con - canales_sin.get("ira_punto_limpio", 0.0), 1
        ),
        "reciclador": round(
            canales_con.get("reciclador", 0.0) - canales_sin.get("reciclador", 0.0), 1
        ),
    }
    model.contrafactual_ira = {
        "misma_semilla": model.p.seed,
        "participacion_sigue_siendo_supuesto": True,
        "kg_captacion_sitio_nuevo": round(sitio, 1),
        "canales_sin_ira": {k: round(v, 1) for k, v in canales_sin.items()},
        "canales_con_ira": {k: round(v, 1) for k, v in canales_con.items()},
        "cambio_otros_canales_kg": cambio,
        "nota": (
            "Captación del sitio nuevo y cambio en los otros canales, misma semilla. "
            "La participación es un supuesto; no es una tasa observada."
        ),
    }
