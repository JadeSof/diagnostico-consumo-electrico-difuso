"""Pronóstico con Chronos-Bolt Tiny (ejecución local en CPU)."""
from __future__ import annotations

import numpy as np
import torch

MODELO = "amazon/chronos-bolt-tiny"
_pipeline = None


def pipeline():
    global _pipeline
    if _pipeline is None:
        from chronos import BaseChronosPipeline
        _pipeline = BaseChronosPipeline.from_pretrained(
            MODELO, device_map="cpu", torch_dtype=torch.float32)
    return _pipeline


def pronosticar(lecturas) -> tuple[float, float, float]:
    """Recibe las 144 lecturas y devuelve (P10, P50, P90) del siguiente intervalo de 10 min."""
    ctx = torch.tensor(np.asarray(lecturas, dtype=np.float32))
    cuantiles, _media = pipeline().predict_quantiles(
        ctx, prediction_length=1, quantile_levels=[0.1, 0.5, 0.9])
    p10, p50, p90 = cuantiles[0, 0, :].tolist()
    return float(p10), float(p50), float(p90)
