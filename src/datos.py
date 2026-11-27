"""Carga del histórico (partición train) y cálculo del consumo habitual."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

URL_TRAIN = ("https://huggingface.co/datasets/hoangbang/smart-home-energy-prediction/"
             "resolve/main/data/train.parquet")
RUTA_LOCAL = Path(__file__).resolve().parent.parent / "datos" / "train.parquet"

PASO = pd.Timedelta(minutes=10)
N_CONTEXTO = 144   # 24 h de lecturas de 10 min
DIAS_REF = 14


def cargar_historico(ruta: Path = RUTA_LOCAL) -> pd.Series:
    """Devuelve la serie Appliances (Wh por intervalo de 10 min) indexada por fecha y ordenada."""
    if not ruta.exists():
        ruta.parent.mkdir(parents=True, exist_ok=True)
        import urllib.request
        print(f"Descargando {URL_TRAIN} ...")
        urllib.request.urlretrieve(URL_TRAIN, ruta)
    df = pd.read_parquet(ruta, columns=["date", "Appliances"])
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").drop_duplicates("date")
    return df.set_index("date")["Appliances"].astype(float)


def contexto(serie: pd.Series, corte: pd.Timestamp) -> pd.Series | None:
    """Las 144 lecturas consecutivas que terminan en `corte`, o None si hay huecos."""
    esperadas = pd.date_range(end=corte, periods=N_CONTEXTO, freq=PASO)
    if not esperadas.isin(serie.index).all():
        return None
    return serie.loc[esperadas]


def referencia(serie: pd.Series, objetivo: pd.Timestamp) -> tuple[float | None, list]:
    """Mediana de la misma franja del objetivo en los 14 días anteriores.
    Devuelve (mediana o None si falta alguna lectura, lista de lecturas usadas)."""
    fechas = [objetivo - pd.Timedelta(days=k) for k in range(1, DIAS_REF + 1)]
    lecturas = [(f, serie.get(f)) for f in fechas]
    if any(v is None or pd.isna(v) for _, v in lecturas):
        return None, lecturas
    return float(pd.Series([v for _, v in lecturas]).median()), lecturas


def faltantes_referencia(serie: pd.Series, objetivo: pd.Timestamp) -> list:
    return [objetivo - pd.Timedelta(days=k) for k in range(1, DIAS_REF + 1)
            if (objetivo - pd.Timedelta(days=k)) not in serie.index]


def corte_valido(serie: pd.Series, corte: pd.Timestamp, max_pasos: int = 2000):
    """Busca desde `corte` el primer corte que cumpla: 144 lecturas consecutivas,
    lectura de la franja objetivo en cada uno de los 14 días previos y lectura real
    del objetivo disponible. Devuelve (corte_usado, motivos_de_descarte)."""
    motivos = []
    c = pd.Timestamp(corte)
    for _ in range(max_pasos):
        objetivo = c + PASO
        problemas = []
        if contexto(serie, c) is None:
            problemas.append("historial insuficiente (no hay 144 lecturas consecutivas)")
        falt = faltantes_referencia(serie, objetivo)
        if falt:
            problemas.append(f"faltan {len(falt)} lecturas de la franja {objetivo:%H:%M} en los 14 días previos")
        if objetivo not in serie.index:
            problemas.append("no existe la lectura real del intervalo objetivo")
        if not problemas:
            return c, motivos
        motivos.append((c, problemas))
        c += PASO
    raise RuntimeError("No se encontró un corte válido")
