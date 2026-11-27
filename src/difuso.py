"""Sistema difuso Sugeno de orden cero para la prioridad de verificación del consumo.

Entradas:
    exceso    (%) = max(0, (P50 - referencia) / referencia * 100)
    amplitud  (%) = (P90 - P10) / referencia * 100
Salida:
    prioridad de verificación en [0, 100]

Inferencia: fuerza de activación = mínimo de los grados de pertenencia;
salida = promedio ponderado de las constantes de las reglas activadas.
"""
from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Funciones de pertenencia
# ---------------------------------------------------------------------------
def trapecio(x: float, a: float, b: float, c: float, d: float) -> float:
    """Trapecio (a, b, c, d). Use a == b o c == d para hombros abiertos.
    d = float('inf') representa un hombro derecho que nunca baja."""
    if x < a or x > d:
        return 0.0
    if b <= x <= c:
        return 1.0
    if a <= x < b:
        return 1.0 if b == a else (x - a) / (b - a)
    # c < x <= d
    return 1.0 if d == c else (d - x) / (d - c)


def triangulo(x: float, a: float, b: float, c: float) -> float:
    return trapecio(x, a, b, b, c)


INF = float("inf")

# Exceso de consumo pronosticado (%), dominio [0, +inf)
#   bajo : hasta 10 % se considera variación normal del hogar; deja de serlo en 30 %.
#   medio: pico en 40 % (consumo claramente por encima del habitual).
#   alto : desde 80 % (casi el doble de lo habitual) la pertenencia es total.
EXCESO = {
    "bajo": (trapecio, (0, 0, 10, 30)),
    "medio": (triangulo, (10, 40, 70)),
    "alto": (trapecio, (50, 80, INF, INF)),
}

# Amplitud relativa de la banda P10-P90 (%), dominio [0, +inf)
#   estrecha: hasta 30 % el modelo está seguro; deja de serlo en 60 %.
#   media   : pico en 70 % (incertidumbre del mismo orden que la referencia).
#   amplia  : desde 130 % la banda supera ampliamente la referencia.
AMPLITUD = {
    "estrecha": (trapecio, (0, 0, 30, 60)),
    "media": (triangulo, (30, 70, 110)),
    "amplia": (trapecio, (80, 130, INF, INF)),
}

# Matriz de Sugeno (constantes de salida, orden cero).
# La prioridad crece con el exceso (filas) y, en menor medida, con la amplitud
# (columnas): una banda amplia significa que P90 puede alcanzar un pico, por lo
# que conviene revisar antes; el exceso pesa más porque es el incremento esperado.
REGLAS = {
    ("bajo", "estrecha"): 10,
    ("bajo", "media"): 20,
    ("bajo", "amplia"): 30,
    ("medio", "estrecha"): 45,
    ("medio", "media"): 55,
    ("medio", "amplia"): 65,
    ("alto", "estrecha"): 75,
    ("alto", "media"): 85,
    ("alto", "amplia"): 95,
}

# Escala de interpretación de la prioridad (criterio del equipo):
#   baja [0, 35)  -> todas las constantes de la fila «exceso bajo» (10, 20, 30)
#   media [35, 70) -> todas las de la fila «exceso medio» (45, 55, 65)
#   alta [70, 100] -> todas las de la fila «exceso alto» (75, 85, 95)
# Así, una regla pura conserva el nivel de su exceso y la banda solo la desplaza
# dentro del nivel; los valores intermedios aparecen solo cuando hay traslape.
CORTES = [(35, "baja"), (70, "media"), (100.0001, "alta")]


def etiqueta_prioridad(p: float) -> str:
    for corte, nombre in CORTES:
        if p < corte:
            return nombre
    return "alta"


def fuzzificar(x: float, conjuntos: dict) -> dict[str, float]:
    return {nombre: round(f(x, *params), 6) for nombre, (f, params) in conjuntos.items()}


@dataclass
class ResultadoDifuso:
    exceso: float
    amplitud: float
    mu_exceso: dict
    mu_amplitud: dict
    reglas_activadas: list = field(default_factory=list)  # (exceso, amplitud, fuerza, constante)
    prioridad: float | None = None
    nivel: str | None = None

    def traza(self) -> str:
        lineas = [
            f"Entradas: exceso = {self.exceso:.2f} %, amplitud = {self.amplitud:.2f} %",
            "Grados de pertenencia (exceso): "
            + ", ".join(f"{k}={v:.3f}" for k, v in self.mu_exceso.items()),
            "Grados de pertenencia (amplitud): "
            + ", ".join(f"{k}={v:.3f}" for k, v in self.mu_amplitud.items()),
            "Reglas activadas (fuerza = min):",
        ]
        for e, a, w, z in self.reglas_activadas:
            lineas.append(f"  SI exceso es {e} Y banda es {a} ENTONCES prioridad = {z}  ->  w = {w:.4f}")
        sw = sum(r[2] for r in self.reglas_activadas)
        swz = sum(r[2] * r[3] for r in self.reglas_activadas)
        lineas.append(f"Promedio ponderado: {swz:.4f} / {sw:.4f} = {self.prioridad:.2f}  ->  prioridad {self.nivel}")
        return "\n".join(lineas)


def calcular_entradas(p10: float, p50: float, p90: float, referencia: float | None):
    """Devuelve (exceso, amplitud) o None si la referencia falta o vale cero."""
    if referencia is None or referencia == 0:
        return None
    exceso = max(0.0, (p50 - referencia) / referencia * 100)
    amplitud = (p90 - p10) / referencia * 100
    return exceso, amplitud


def inferir(exceso: float, amplitud: float) -> ResultadoDifuso:
    mu_e = fuzzificar(exceso, EXCESO)
    mu_a = fuzzificar(amplitud, AMPLITUD)
    res = ResultadoDifuso(exceso, amplitud, mu_e, mu_a)
    for (te, ta), z in REGLAS.items():
        w = min(mu_e[te], mu_a[ta])
        if w > 0:
            res.reglas_activadas.append((te, ta, w, z))
    sw = sum(r[2] for r in res.reglas_activadas)
    if sw == 0:  # no debería ocurrir: las funciones cubren todo el dominio
        raise ValueError("Ninguna regla activada; revisar cobertura de las funciones")
    res.prioridad = sum(r[2] * r[3] for r in res.reglas_activadas) / sw
    res.nivel = etiqueta_prioridad(res.prioridad)
    return res
