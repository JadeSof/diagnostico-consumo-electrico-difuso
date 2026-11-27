"""Ejecuta todas las pruebas de la sección 6 y genera evidencia en resultados/.

  python pruebas.py
"""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import datos, diagnostico, difuso, recomendaciones

sys.stdout.reconfigure(encoding="utf-8")
OUT = Path(__file__).resolve().parent / "resultados"
OUT.mkdir(exist_ok=True)

CORTES_H = [
    ("H1 · Mañana", "2016-02-15 06:50"),
    ("H2 · Mediodía", "2016-03-15 13:50"),
    ("H3 · Tarde", "2016-04-15 18:40"),
]

# Hechos del aparato para C2 (permiten evaluar recomendaciones respaldadas por la CFE)
HECHOS_C2 = {"aire_acondicionado": {"estado": "encendido", "ocupada": False, "temperatura_ajuste": 22}}
# C4: mismos valores numéricos; se retira (desconocido) la ocupación, necesaria para CFE-AC-02
HECHOS_C4 = {"aire_acondicionado": {"estado": "encendido", "ocupada": "desconocido", "temperatura_ajuste": 22}}

CASOS_C = [
    # id, p10, p50, p90, ref, hechos, prioridad esperada (a mano), nivel esperado
    ("C1 · Consumo habitual", 56, 80, 104, 80, {}, 20.0, "baja"),
    ("C2 · Exceso", 96, 120, 144, 80, HECHOS_C2, 55.0, "media"),
    ("C3 · Exceso y banda amplia", 96, 144, 176, 80, {}, 59.25 / 0.65, "alta"),
    ("C4 · Dato desconocido", 96, 120, 144, 80, HECHOS_C4, 55.0, "media"),
    ("C5 · Sin referencia", 96, 120, 144, None, {}, None, None),
    # Caso agregado en el traslape: exceso 20 %, amplitud 45 % (4 reglas activas)
    ("C6 · Traslape", 96, 96, 132, 80, {}, 45.8333333 / 1.5416667, "baja"),
]


def log(nombre: str, texto: str):
    (OUT / f"{nombre}.txt").write_text(texto, encoding="utf-8")


def graficar_pertenencia():
    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    for eje, conj, xmax, titulo in [(ax[0], difuso.EXCESO, 120, "Exceso pronosticado (%)"),
                                    (ax[1], difuso.AMPLITUD, 180, "Amplitud relativa de la banda (%)")]:
        x = np.linspace(0, xmax, 1201)
        for nombre, (f, p) in conj.items():
            eje.plot(x, [f(v, *p) for v in x], label=nombre, lw=2)
        eje.set_title(titulo); eje.set_xlabel("%"); eje.set_ylabel("μ"); eje.set_ylim(-0.05, 1.05)
        eje.grid(alpha=.3); eje.legend()
    fig.tight_layout(); fig.savefig(OUT / "funciones_pertenencia.png", dpi=150); plt.close(fig)

    # Salida: constantes de Sugeno sobre la escala de prioridad
    fig, ax = plt.subplots(figsize=(10, 2.6))
    for ini, fin, nom, col in [(0, 35, "baja", "#cde8cd"), (35, 70, "media", "#fbe7b5"), (70, 100, "alta", "#f6c3c3")]:
        ax.axvspan(ini, fin, color=col); ax.text((ini + fin) / 2, 0.85, nom, ha="center")
    for (e, a), z in difuso.REGLAS.items():
        ax.vlines(z, 0, 0.6, lw=2); ax.text(z, 0.63, f"{e[:3]}/{a[:3]}", rotation=90, ha="center", va="bottom", fontsize=7)
    ax.set_xlim(0, 100); ax.set_ylim(0, 1.3); ax.set_yticks([]); ax.set_xlabel("Prioridad (constantes de las 9 reglas)")
    fig.tight_layout(); fig.savefig(OUT / "salida_prioridad.png", dpi=150); plt.close(fig)

    # Superficie de control
    ex = np.linspace(0, 120, 121); am = np.linspace(0, 180, 181)
    Z = np.array([[difuso.inferir(e, a).prioridad for e in ex] for a in am])
    fig, axx = plt.subplots(figsize=(7, 5))
    cs = axx.contourf(ex, am, Z, levels=20, cmap="RdYlGn_r"); fig.colorbar(cs, label="Prioridad")
    axx.contour(ex, am, Z, levels=[35, 70], colors="k", linewidths=1)
    axx.set_xlabel("Exceso (%)"); axx.set_ylabel("Amplitud (%)"); axx.set_title("Superficie de control Sugeno")
    fig.tight_layout(); fig.savefig(OUT / "superficie_control.png", dpi=150); plt.close(fig)


def prueba_cobertura():
    """Comprueba que toda entrada válida (incluidos extremos) active al menos una regla."""
    peor = 1.0
    for e in np.linspace(0, 500, 1001):
        for a in np.linspace(0, 1000, 1001):
            mu_e = max(f(e, *p) for f, p in difuso.EXCESO.values())
            mu_a = max(f(a, *p) for f, p in difuso.AMPLITUD.values())
            peor = min(peor, min(mu_e, mu_a))
    return peor


def pruebas_historicas():
    from src import pronostico
    serie = datos.cargar_historico()
    filas, textos = [], []
    for caso, corte_txt in CORTES_H:
        corte_pedido = pd.Timestamp(corte_txt)
        corte, descartes = datos.corte_valido(serie, corte_pedido)
        objetivo = corte + datos.PASO
        ctx = datos.contexto(serie, corte)
        p10, p50, p90 = pronostico.pronosticar(ctx.values)
        ref, lecturas_ref = datos.referencia(serie, objetivo)
        real = float(serie[objetivo])  # se revela después de calcular pronóstico y prioridad
        res = diagnostico.diagnosticar(p10, p50, p90, ref, {}, lectura_real=real,
                                       ultima_lectura=float(ctx.iloc[-1]))
        cambio = "sin cambio" if corte == corte_pedido else f"{corte_pedido:%d/%m/%Y %H:%M} → {corte:%d/%m/%Y %H:%M}"
        t = [f"===== {caso} =====",
             f"Corte solicitado: {corte_pedido}  |  corte usado: {corte}  ({cambio})"]
        for c, motivos in descartes:
            t.append(f"  descartado {c}: " + "; ".join(motivos))
        t.append(f"Contexto: {len(ctx)} lecturas consecutivas de {ctx.index[0]} a {ctx.index[-1]}")
        t.append("Lecturas de la franja objetivo en los 14 días previos: "
                 + ", ".join(f"{f:%d/%m} {v:.0f}" for f, v in lecturas_ref))
        t.append(res["mensaje"])
        t.append("\nTraza:\n" + res["difuso"].traza())
        texto = "\n".join(t)
        textos.append(texto)
        filas.append({
            "Caso": caso, "Corte": f"{corte:%d/%m/%Y %H:%M}", "Cambio de corte": cambio,
            "Hora objetivo": f"{objetivo:%d/%m/%Y %H:%M}",
            "P10": round(p10, 2), "P50": round(p50, 2), "P90": round(p90, 2),
            "Consumo habitual": ref, "Lectura real": real,
            "Exceso %": round(res["exceso"], 2), "Amplitud %": round(res["amplitud"], 2),
            "Prioridad": round(res["prioridad"], 2), "Nivel": res["nivel"],
            "Reglas activadas": "; ".join(f"{e}/{a} (w={w:.2f}→{z})" for e, a, w, z in res["difuso"].reglas_activadas),
            "Última lectura": float(ctx.iloc[-1]),
            "Error Chronos (Wh)": round(res["error_chronos"], 2),
            "Error última lectura (Wh)": round(res["error_ultima"], 2),
        })
        # gráfica
        fig, ax = plt.subplots(figsize=(10, 3.5))
        ax.plot(ctx.index, ctx.values, label="Contexto (144 lecturas)", color="#555")
        ax.errorbar([objetivo], [p50], yerr=[[p50 - p10], [p90 - p50]], fmt="o", color="C0",
                    capsize=5, label="Chronos P50 (P10–P90)")
        ax.scatter([objetivo], [real], color="C3", marker="x", s=80, zorder=5, label="Lectura real")
        ax.axhline(ref, color="C2", ls="--", lw=1, label=f"Consumo habitual ({ref:.0f} Wh)")
        ax.set_title(f"{caso}: pronóstico para {objetivo:%d/%m/%Y %H:%M}"); ax.set_ylabel("Wh / 10 min")
        ax.legend(fontsize=8, loc="upper left"); ax.grid(alpha=.3)
        fig.tight_layout(); fig.savefig(OUT / f"{caso.split(' ')[0]}_pronostico.png", dpi=150); plt.close(fig)
    log("pruebas_historicas", "\n\n".join(textos))
    pd.DataFrame(filas).to_csv(OUT / "pruebas_historicas.csv", index=False, encoding="utf-8-sig")
    return filas, textos


def pruebas_controladas():
    filas, textos = [], []
    for caso, p10, p50, p90, ref, hechos, esperado, nivel_esp in CASOS_C:
        res = diagnostico.diagnosticar(p10, p50, p90, ref, hechos)
        if esperado is None:
            ok = res["prioridad"] is None
        else:
            ok = res["prioridad"] is not None and abs(res["prioridad"] - esperado) < 0.01 and res["nivel"] == nivel_esp
        t = [f"===== {caso} =====",
             f"Entradas: P10/P50/P90 = {p10}/{p50}/{p90} Wh, referencia = {ref if ref is not None else 'sin dato'}",
             f"Hechos del aparato: {json.dumps(hechos, ensure_ascii=False)}",
             res["mensaje"]]
        if res["difuso"]:
            t.append("\nTraza:\n" + res["difuso"].traza())
        t.append(f"\nEsperado: {'sin calcular' if esperado is None else f'{esperado:.2f} ({nivel_esp})'}  |  "
                 f"Obtenido: {'sin calcular' if res['prioridad'] is None else f'{res['prioridad']:.2f} ({res['nivel']})'}"
                 f"  ->  {'OK' if ok else 'FALLA'}")
        textos.append("\n".join(t))
        recs = res["recs"]
        filas.append({
            "Caso": caso, "P10/P50/P90": f"{p10}/{p50}/{p90}", "Referencia": ref if ref is not None else "sin dato",
            "Exceso %": None if res["exceso"] is None else round(res["exceso"], 2),
            "Amplitud %": None if res["amplitud"] is None else round(res["amplitud"], 2),
            "Esperado": "sin calcular" if esperado is None else f"{esperado:.2f} ({nivel_esp})",
            "Obtenido": "sin calcular" if res["prioridad"] is None else f"{res['prioridad']:.2f} ({res['nivel']})",
            "Recomendaciones activas": "; ".join(f"{e.regla.id} ({e.grado:.2f})" for e in recs["activas"]) or "—",
            "Pendientes": "; ".join(f"{e.regla.id}: {' '.join(e.faltantes)}" for e in recs["pendientes"]) or "—",
            "Resultado": "OK" if ok else "FALLA",
        })
    log("pruebas_controladas", "\n\n".join(textos))
    pd.DataFrame(filas).to_csv(OUT / "pruebas_controladas.csv", index=False, encoding="utf-8-sig")
    return filas, textos


def registro_reglas_cfe():
    filas = [{"ID": r.id, "Equipo/hábito": r.aparato, "Entradas": ", ".join(r.entradas),
              "Antecedente": r.antecedente, "Acción": r.accion, "Fuente": r.fuente,
              "Umbrales": r.umbrales} for r in recomendaciones.REGLAS_CFE]
    pd.DataFrame(filas).to_csv(OUT / "registro_reglas_cfe.csv", index=False, encoding="utf-8-sig")
    return filas


def main():
    graficar_pertenencia()
    cob = prueba_cobertura()
    print(f"Cobertura: el menor grado máximo de pertenencia en la malla es {cob:.3f} "
          f"(> 0 => toda entrada activa al menos una regla)")
    registro_reglas_cfe()
    _, th = pruebas_historicas()
    _, tc = pruebas_controladas()
    print("\n\n".join(th)); print("\n"); print("\n\n".join(tc))
    print("\nEvidencia guardada en resultados/")


if __name__ == "__main__":
    buf = io.StringIO()
    with redirect_stdout(buf):
        main()
    salida = buf.getvalue()
    (OUT / "ejecucion_completa.txt").write_text(salida, encoding="utf-8")
    print(salida)
