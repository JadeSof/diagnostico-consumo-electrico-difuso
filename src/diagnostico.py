"""Integra pronóstico, sistema difuso y reglas de la CFE en un mensaje claro."""
from __future__ import annotations

from . import difuso, recomendaciones


def diagnosticar(p10, p50, p90, referencia, hechos=None, lectura_real=None,
                 ultima_lectura=None) -> dict:
    res = {"p10": p10, "p50": p50, "p90": p90, "referencia": referencia,
           "exceso": None, "amplitud": None, "prioridad": None, "nivel": None,
           "difuso": None, "lectura_real": lectura_real}
    entradas = difuso.calcular_entradas(p10, p50, p90, referencia)
    if entradas is not None:
        r = difuso.inferir(*entradas)
        res.update(exceso=r.exceso, amplitud=r.amplitud, prioridad=r.prioridad,
                   nivel=r.nivel, difuso=r)
    res["recs"] = recomendaciones.evaluar(hechos or {})
    if lectura_real is not None:
        res["error_chronos"] = abs(p50 - lectura_real)
        if ultima_lectura is not None:
            res["ultima_lectura"] = ultima_lectura
            res["error_ultima"] = abs(ultima_lectura - lectura_real)
    res["mensaje"] = mensaje(res)
    return res


def mensaje(res: dict) -> str:
    L = []
    L.append(f"Consumo esperado en los próximos 10 min: {res['p50']:.1f} Wh "
             f"(banda probable {res['p10']:.1f}–{res['p90']:.1f} Wh).")
    ref = res["referencia"]
    if ref is None or ref == 0:
        L.append("Consumo habitual: SIN DATO. Falta la referencia (mediana de la misma franja en "
                 "los 14 días previos), por lo que la prioridad queda SIN CALCULAR.")
    else:
        dif = (res["p50"] - ref) / ref * 100
        if abs(dif) < 0.05:
            comp = "en el mismo nivel que lo habitual"
        else:
            comp = f"{abs(dif):.1f} % {'por encima' if dif > 0 else 'por debajo'} de lo habitual"
        L.append(f"Consumo habitual en esta franja: {ref:.1f} Wh. El pronóstico está {comp}.")
        L.append(f"Entradas difusas: exceso = {res['exceso']:.1f} %, amplitud de banda = {res['amplitud']:.1f} %.")
        L.append(f"Prioridad de verificación: {res['prioridad']:.1f}/100 ({res['nivel'].upper()}).")
        L.append("Reglas difusas activadas:")
        for e, a, w, z in res["difuso"].reglas_activadas:
            L.append(f"  - SI exceso es {e} Y banda es {a} ENTONCES {z}  (fuerza {w:.3f})")
    recs = res["recs"]
    if recs["activas"]:
        L.append("Acciones de ahorro sugeridas (CFE):")
        for i, ev in enumerate(recs["activas"], 1):
            r = ev.regla
            L.append(f"  {i}. [{r.id}] {r.aparato} — {r.accion} (activación {ev.grado:.2f}). Fuente: {r.fuente}.")
    if recs["pendientes"]:
        L.append("Recomendaciones que requieren confirmación del usuario:")
        for ev in recs["pendientes"]:
            L.append(f"  - [{ev.regla.id}] {ev.regla.aparato}: " + " ".join(ev.faltantes))
    if not recs["activas"] and not recs["pendientes"]:
        L.append("No se reportaron hechos de aparatos que activen recomendaciones de la CFE. "
                 "Para atribuir consumo a un aparato se necesitan mediciones por equipo.")
    if res.get("lectura_real") is not None:
        L.append(f"Lectura real revelada: {res['lectura_real']:.1f} Wh. "
                 f"Error absoluto Chronos |P50 − real| = {res['error_chronos']:.1f} Wh.")
        if "error_ultima" in res:
            L.append(f"Pronóstico ingenuo (última lectura = {res['ultima_lectura']:.1f} Wh): "
                     f"error absoluto = {res['error_ultima']:.1f} Wh.")
    return "\n".join(L)
