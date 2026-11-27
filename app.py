"""Diagnóstico del consumo eléctrico con Chronos-Bolt Tiny y lógica difusa.

Uso:
  python app.py historico --corte "2016-04-15 18:40" [--hechos hechos.json] [--preguntar]
  python app.py manual --p10 96 --p50 120 --p90 144 [--referencia 80] [--hechos hechos.json]
"""
from __future__ import annotations

import argparse
import json
import sys

import pandas as pd

from src import datos, diagnostico, recomendaciones

sys.stdout.reconfigure(encoding="utf-8")


def preguntar_hechos() -> dict:
    """Solicita al usuario los datos de cada aparato por separado. Enter = desconocido."""
    print("\nDatos de los aparatos (deje vacío si no sabe; escriba 'n' para omitir un aparato).")
    hechos = {}
    vistos = set()
    for regla in recomendaciones.REGLAS_CFE:
        for c in regla.condiciones:
            clave = (c.aparato, c.hecho)
            if clave in vistos:
                continue
            vistos.add(clave)
            if hechos.get(c.aparato) == "omitido":
                continue
            r = input(f"  [{c.aparato}] {c.pregunta} ").strip().lower()
            if r == "n":
                hechos[c.aparato] = "omitido"
                continue
            hechos.setdefault(c.aparato, {})
            if r in ("si", "sí", "s", "true"):
                v = True
            elif r in ("no", "false"):
                v = False
            elif r == "":
                v = None
            else:
                try:
                    v = float(r)
                except ValueError:
                    v = r
            hechos[c.aparato][c.hecho] = v
    return {k: v for k, v in hechos.items() if v != "omitido"}


def cargar_hechos(args) -> dict:
    if args.preguntar:
        return preguntar_hechos()
    if args.hechos:
        with open(args.hechos, encoding="utf-8") as f:
            return json.load(f)
    return {}


def modo_historico(args):
    from src import pronostico
    serie = datos.cargar_historico()
    corte = pd.Timestamp(args.corte)
    ctx = datos.contexto(serie, corte)
    if ctx is None:
        print(f"Historial insuficiente: no hay 144 lecturas consecutivas hasta {corte}.")
        if not args.siguiente_valido:
            return
        corte, motivos = datos.corte_valido(serie, corte)
        print(f"Se usa el siguiente corte válido: {corte} ({len(motivos)} cortes descartados).")
        ctx = datos.contexto(serie, corte)
    objetivo = corte + datos.PASO
    p10, p50, p90 = pronostico.pronosticar(ctx.values)
    ref, _ = datos.referencia(serie, objetivo)
    real = serie.get(objetivo)
    print(f"Corte: {corte}  ->  intervalo pronosticado: {objetivo}")
    res = diagnostico.diagnosticar(p10, p50, p90, ref, cargar_hechos(args),
                                   lectura_real=None if real is None else float(real),
                                   ultima_lectura=float(ctx.iloc[-1]))
    print(res["mensaje"])
    if args.traza and res["difuso"]:
        print("\nTraza del sistema difuso:\n" + res["difuso"].traza())


def modo_manual(args):
    res = diagnostico.diagnosticar(args.p10, args.p50, args.p90, args.referencia, cargar_hechos(args))
    print(res["mensaje"])
    if args.traza and res["difuso"]:
        print("\nTraza del sistema difuso:\n" + res["difuso"].traza())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="modo", required=True)
    h = sub.add_parser("historico", help="Pronosticar con Chronos a partir de un corte del histórico")
    h.add_argument("--corte", required=True, help="Última lectura disponible, p. ej. '2016-04-15 18:40'")
    h.add_argument("--siguiente-valido", action="store_true",
                   help="Si el corte no es válido, usar el siguiente corte válido")
    m = sub.add_parser("manual", help="Evaluar el sistema difuso con valores dados")
    m.add_argument("--p10", type=float, required=True)
    m.add_argument("--p50", type=float, required=True)
    m.add_argument("--p90", type=float, required=True)
    m.add_argument("--referencia", type=float, default=None)
    for p in (h, m):
        p.add_argument("--hechos", help="JSON con los datos reportados de cada aparato")
        p.add_argument("--preguntar", action="store_true", help="Pedir interactivamente los datos de aparatos")
        p.add_argument("--traza", action="store_true", help="Mostrar grados de pertenencia y fuerzas")
    args = ap.parse_args()
    modo_historico(args) if args.modo == "historico" else modo_manual(args)


if __name__ == "__main__":
    main()
