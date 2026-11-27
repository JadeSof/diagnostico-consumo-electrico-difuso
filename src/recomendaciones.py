"""Reglas de recomendación derivadas de publicaciones de la CFE.

Cada regla usa hechos que el usuario puede observar o reportar por aparato
(estado, ocupación, ajuste de temperatura, etc.). Los hechos se evalúan por
separado del pronóstico agregado: sin mediciones por equipo no es posible
atribuir a un aparato una parte del consumo total.

Lógica de tres valores (Kleene) para datos desconocidos:
  * si una condición conocida vale 0, la regla NO APLICA (aunque falten datos);
  * si no hay condiciones en 0 pero falta algún dato, la regla queda PENDIENTE y
    se indica qué debe confirmar el usuario;
  * si todos los datos son conocidos, el grado de activación es el mínimo de
    los grados de sus condiciones (activación gradual cuando la condición lo es).
"""
from __future__ import annotations

from dataclasses import dataclass

DESCONOCIDO = (None, "desconocido", "?", "")

FUENTE_SOMOS = "CFE (2024). Somos más que ahorro. Guía de consumo responsable"
FUENTE_LUZ = "CFE. ¡Y se hizo la luz!"


# ---------------------------------------------------------------------------
# Funciones de grado para condiciones
# ---------------------------------------------------------------------------
def es(valor_esperado):
    return lambda v: 1.0 if v == valor_esperado else 0.0


def mayor_que(umbral):
    return lambda v: 1.0 if float(v) > umbral else 0.0


def rampa_descendente(lleno, cero):
    """1 si v <= lleno, 0 si v >= cero, lineal en medio (activación gradual)."""
    def f(v):
        v = float(v)
        if v <= lleno:
            return 1.0
        if v >= cero:
            return 0.0
        return (cero - v) / (cero - lleno)
    return f


@dataclass
class Condicion:
    aparato: str
    hecho: str
    grado: callable
    pregunta: str  # lo que debe confirmar el usuario si falta el dato


@dataclass
class ReglaCFE:
    id: str
    aparato: str
    condiciones: list
    antecedente: str
    accion: str
    fuente: str
    umbrales: str
    orden: int  # desempate por impacto esperado (criterio del equipo; menor = primero)

    @property
    def entradas(self):
        return [f"{c.aparato}.{c.hecho}" for c in self.condiciones]


REGLAS_CFE = [
    ReglaCFE(
        id="CFE-AC-01",
        aparato="Aire acondicionado",
        condiciones=[
            Condicion("aire_acondicionado", "estado", es("encendido"),
                      "¿El aire acondicionado está encendido o apagado?"),
            Condicion("aire_acondicionado", "temperatura_ajuste", rampa_descendente(20, 24),
                      "¿A qué temperatura (°C) está ajustado el aire acondicionado?"),
        ],
        antecedente="AC encendido Y temperatura de ajuste fría (grado 1 si ≤ 20 °C, 0 si ≥ 24 °C, lineal entre ambos)",
        accion="Ajustar el termostato entre 24 y 26 °C; por debajo de 20 °C el compresor trabaja más y consume más energía.",
        fuente=f"{FUENTE_SOMOS}, «Consideraciones para aires acondicionados», p. 60",
        umbrales="24–26 °C óptimo y 20 °C: del documento. Rampa lineal 20→24 °C: elegida por el equipo.",
        orden=1,
    ),
    ReglaCFE(
        id="CFE-AC-02",
        aparato="Aire acondicionado",
        condiciones=[
            Condicion("aire_acondicionado", "estado", es("encendido"),
                      "¿El aire acondicionado está encendido o apagado?"),
            Condicion("aire_acondicionado", "ocupada", es(False),
                      "¿Hay alguien en la habitación donde está encendido el aire acondicionado?"),
        ],
        antecedente="AC encendido Y habitación desocupada",
        accion="Apagar el aire acondicionado al salir del espacio en el que se usa.",
        fuente=f"{FUENTE_SOMOS}, «Consideraciones para aires acondicionados», p. 61",
        umbrales="Condición binaria tomada del documento.",
        orden=2,
    ),
    ReglaCFE(
        id="CFE-AC-03",
        aparato="Aire acondicionado",
        condiciones=[
            Condicion("aire_acondicionado", "dias_desde_limpieza_filtro", mayor_que(15),
                      "¿Hace cuántos días se limpió el filtro del aire acondicionado?"),
        ],
        antecedente="Días desde la última limpieza del filtro > 15",
        accion="Limpiar el filtro de aire (cada 15 días); un filtro sucio sobrecarga el compresor.",
        fuente=f"{FUENTE_SOMOS}, «Consideraciones para aires acondicionados», p. 61",
        umbrales="15 días: del documento.",
        orden=3,
    ),
    ReglaCFE(
        id="CFE-RF-01",
        aparato="Refrigerador",
        condiciones=[
            Condicion("refrigerador", "distancia_pared_cm", rampa_descendente(5, 10),
                      "¿A cuántos centímetros de la pared está el refrigerador?"),
        ],
        antecedente="Distancia a la pared corta (grado 1 si ≤ 5 cm, 0 si ≥ 10 cm, lineal entre ambos)",
        accion="Separar el refrigerador 10 cm de la pared y alejarlo de fuentes de calor.",
        fuente=f"{FUENTE_LUZ}, cap. 18, «Tips para ahorrar energía de forma cotidiana», p. 111",
        umbrales="10 cm: del documento. 5 cm (grado total) y rampa lineal: elegidos por el equipo.",
        orden=4,
    ),
    ReglaCFE(
        id="CFE-IL-01",
        aparato="Iluminación",
        condiciones=[
            Condicion("iluminacion", "luces_encendidas", es(True),
                      "¿Hay luces encendidas?"),
            Condicion("iluminacion", "ocupada", es(False),
                      "¿Hay alguien en la habitación con las luces encendidas?"),
        ],
        antecedente="Luces encendidas Y habitación vacía",
        accion="Apagar las luces al salir de una habitación vacía y aprovechar la luz natural.",
        fuente=f"{FUENTE_SOMOS}, «Iluminar y ahorrar es posible», p. 62",
        umbrales="Condición binaria tomada del documento.",
        orden=5,
    ),
    ReglaCFE(
        id="CFE-PC-01",
        aparato="Computadora",
        condiciones=[
            Condicion("computadora", "encendida", es(True), "¿La computadora está encendida?"),
            Condicion("computadora", "en_uso", es(False), "¿Alguien está usando la computadora?"),
        ],
        antecedente="Computadora encendida Y sin uso",
        accion="Activar el modo de ahorro de energía, apagar el monitor y, si tiene regulador, apagarlo también.",
        fuente=f"{FUENTE_LUZ}, cap. 18, «Computadora», p. 110; {FUENTE_SOMOS}, p. 63",
        umbrales="Condición binaria tomada del documento.",
        orden=6,
    ),
    ReglaCFE(
        id="CFE-EL-01",
        aparato="Aparatos electrónicos y cargadores",
        condiciones=[
            Condicion("electronicos", "conectados_sin_uso", es(True),
                      "¿Hay cargadores o aparatos electrónicos conectados que no se estén usando?"),
        ],
        antecedente="Hay aparatos o cargadores conectados sin uso (consumo en espera)",
        accion="Desconectar cargadores y aparatos que no se usen (vampiros eléctricos) o cortar con un multicontacto.",
        fuente=f"{FUENTE_SOMOS}, pp. 58 y 74; {FUENTE_LUZ}, cap. 18, p. 111",
        umbrales="Condición binaria tomada del documento.",
        orden=7,
    ),
]


@dataclass
class EvaluacionRegla:
    regla: ReglaCFE
    estado: str  # "activa", "no aplica", "pendiente"
    grado: float | None
    faltantes: list  # preguntas para el usuario


def _valor(hechos: dict, aparato: str, hecho: str):
    v = (hechos or {}).get(aparato, {}).get(hecho)
    return None if v in DESCONOCIDO else v


def evaluar_regla(regla: ReglaCFE, hechos: dict) -> EvaluacionRegla:
    grados, faltantes = [], []
    for c in regla.condiciones:
        v = _valor(hechos, c.aparato, c.hecho)
        if v is None:
            faltantes.append(c.pregunta)
        else:
            grados.append(c.grado(v))
    if any(g == 0 for g in grados):
        return EvaluacionRegla(regla, "no aplica", 0.0, [])
    if faltantes:
        return EvaluacionRegla(regla, "pendiente", None, faltantes)
    return EvaluacionRegla(regla, "activa", min(grados), [])


def evaluar(hechos: dict) -> dict:
    """Evalúa todas las reglas.

    Orden de las aplicables: mayor grado de activación primero; empate -> mayor
    impacto esperado (campo `orden`, criterio del equipo: el aire acondicionado es
    el equipo de mayor potencia en el hogar, luego refrigerador, iluminación,
    computadora y aparatos en espera). Solo se evalúan aparatos reportados.
    """
    hechos = hechos or {}
    evals = [evaluar_regla(r, hechos) for r in REGLAS_CFE
             if any(c.aparato in hechos for c in r.condiciones)]
    activas = sorted([e for e in evals if e.estado == "activa"],
                     key=lambda e: (-e.grado, e.regla.orden))
    pendientes = sorted([e for e in evals if e.estado == "pendiente"], key=lambda e: e.regla.orden)
    no_aplica = [e for e in evals if e.estado == "no aplica"]
    return {"activas": activas, "pendientes": pendientes, "no_aplica": no_aplica}
