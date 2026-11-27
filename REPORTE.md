# Diagnóstico del consumo eléctrico con lógica difusa

**Tecnológico Nacional de México · Campus Culiacán — Inteligencia Artificial, Unidad 4 (Proyecto A)**

La aplicación pronostica con Chronos-Bolt Tiny el consumo agregado de los electrodomésticos
(`Appliances`, Wh cada 10 min) en el siguiente intervalo, lo compara con el consumo habitual,
calcula con un sistema Sugeno de orden cero una prioridad de verificación (0–100) y sugiere acciones
de ahorro tomadas de publicaciones de la CFE.

**Repositorio:** https://github.com/JadeSof/diagnostico-consumo-electrico-difuso

Las instrucciones para ejecutarla están en
[README.md](README.md) y toda la evidencia está en la carpeta [resultados/](resultados/).

---

## 1. Datos, modelo y procedimiento

| Elemento | Decisión |
| --- | --- |
| Datos | `hoangbang/smart-home-energy-prediction`, partición **train** (15 882 lecturas, 11/01/2016 – 30/04/2016). Solo `date` y `Appliances`, ordenadas por fecha y hora. |
| Modelo | `amazon/chronos-bolt-tiny`, ejecutado localmente en CPU (`chronos-forecasting` 2.3.2). |
| Contexto | Las 144 lecturas consecutivas (24 h) que terminan en el corte. Si falta alguna, se informa «historial insuficiente». |
| Salida del modelo | Cuantiles P10, P50 y P90 del siguiente intervalo de 10 min. P50 es el pronóstico central y P10–P90 la banda predictiva. |
| Consumo habitual | Mediana de las lecturas de la **misma franja del intervalo pronosticado** en los 14 días anteriores (p. ej., corte 18:40 → franja 18:50). |
| Lectura real | Se consulta solo después de calcular el pronóstico y la prioridad, para medir el error. |
| Línea base | Pronóstico ingenuo = última lectura disponible. |

Entradas del sistema difuso:

- **Exceso (%)** = máx(0, (P50 − referencia) ÷ referencia × 100)
- **Amplitud relativa (%)** = (P90 − P10) ÷ referencia × 100

Si la referencia falta o vale cero, la prioridad queda **sin calcular** y solo se muestra el
pronóstico. Los hechos sobre los aparatos se evalúan por separado.

Como la partición train es un subconjunto de la serie original, puede tener huecos. Por eso, en cada
corte se verifica: (a) 144 lecturas consecutivas, (b) una lectura de la franja objetivo en cada uno de
los 14 días previos y (c) la lectura real del objetivo. Si un corte no cumple, se avanza 10 min hasta
el siguiente corte válido y se registra el cambio (`datos.corte_valido`).

---

## 2. Diseño del sistema difuso

### 2.1 Funciones de pertenencia

![Funciones de pertenencia](resultados/funciones_pertenencia.png)

| Entrada | Término | Tipo y parámetros | Justificación |
| --- | --- | --- | --- |
| Exceso (%) | bajo | trapecio (0, 0, 10, 30) | Hasta +10 % es variación normal en un hogar; a partir de +30 % ya no se considera bajo. |
| | medio | triángulo (10, 40, 70) | Pico en +40 %: el consumo está claramente por encima de lo habitual. |
| | alto | trapecio (50, 80, ∞, ∞) | Desde +80 % (casi el doble de lo habitual) la pertenencia es total; el hombro abierto cubre cualquier exceso mayor. |
| Amplitud (%) | estrecha | trapecio (0, 0, 30, 60) | Una banda de hasta 30 % de la referencia indica un pronóstico confiable. |
| | media | triángulo (30, 70, 110) | Pico en 70 %: la incertidumbre es comparable a la propia referencia. |
| | amplia | trapecio (80, 130, ∞, ∞) | Desde 130 % la banda supera ampliamente la referencia (posibles picos). Hombro abierto. |

**Traslape.** Cada par de términos vecinos se cruza (exceso: 10–30 y 50–70; amplitud: 30–60 y
80–110), así la prioridad cambia de forma gradual y no en saltos. Los términos de los extremos son
hombros abiertos (0 % y +∞), por lo que **toda entrada válida activa al menos una regla**.
`pruebas.py` lo comprueba con una malla de 1001 × 1001 puntos (exceso 0–500 %, amplitud 0–1000 %).
El menor grado máximo encontrado es **0.333**, que es mayor que 0.

Los cortes se basan en la variabilidad observada de `Appliances`. Las lecturas van en pasos de
10 Wh y la mediana habitual suele estar entre 50 y 130 Wh, así que una diferencia de 10 Wh ya
representa entre 8 % y 20 %. Por eso «bajo» tolera hasta 10 % sin penalización. La amplitud tiene
un rango mayor porque el consumo de este hogar tiene picos frecuentes de 300 a 600 Wh (ver figuras
de H1–H3).

### 2.2 Matriz de Sugeno (orden cero, 9 reglas)

`SI exceso es X Y banda es Y ENTONCES prioridad = z`

| Exceso \ Banda | estrecha | media | amplia |
| --- | :---: | :---: | :---: |
| **bajo** | 10 | 20 | 30 |
| **medio** | 45 | 55 | 65 |
| **alto** | 75 | 85 | 95 |

- **Al aumentar el exceso** (bajar por una columna), la prioridad sube unos 35 puntos por nivel. El
  exceso es el incremento esperado del consumo, así que es el factor principal.
- **Al ensancharse la banda** (avanzar por una fila), la prioridad sube 10 puntos. Una banda amplia
  significa que P90 puede llegar a un pico aunque P50 no lo haga, lo que justifica revisar antes. Pesa
  menos que el exceso porque solo expresa incertidumbre, no un aumento confirmado.
- La matriz es monótona en ambas entradas.

![Constantes de salida](resultados/salida_prioridad.png)

**Escala de prioridad (criterio del equipo):** baja [0, 35), media [35, 70), alta [70, 100]. Los
cortes se eligieron para que **cada fila de exceso quede completa dentro de un nivel** (10/20/30 →
baja, 45/55/65 → media, 75/85/95 → alta). Así, cuando se activa una sola regla, el nivel lo decide
el exceso y la banda solo mueve la prioridad dentro de ese nivel. Los valores cercanos a un corte
solo aparecen cuando hay traslape entre términos de exceso, y en ese caso conviene revisar.

**Inferencia:** fuerza wᵢ = mín(μ_exceso, μ_amplitud); prioridad = Σ wᵢ·zᵢ ÷ Σ wᵢ.

![Superficie de control](resultados/superficie_control.png)

---

## 3. Reglas de recomendación derivadas de la CFE

Fuentes consultadas:

- **[S]** CFE (2024). *Somos más que ahorro. Guía de consumo responsable.* https://app.cfe.mx/Libros/LIBRO_Somos_mas_que_ahorro.pdf. Secciones «Conservación/ahorro de energía… en aparatos electrónicos» (p. 58), «Consideraciones para aires acondicionados» (pp. 60–61), «Iluminar y ahorrar es posible» (p. 62), computadoras (p. 63) y «Vampiros eléctricos» (pp. 71–74).
- **[L]** CFE. *¡Y se hizo la luz!* https://app.cfe.mx/Libros/LIBRO_se_hizo_la_luz.pdf. Cap. 18, «Tips para ahorrar energía de forma cotidiana», pp. 110–111.

(Las páginas citadas son las **páginas impresas** de cada libro).

### 3.1 Registro de reglas

| ID | Equipo / hábito | Entradas requeridas | Antecedente | Acción | Fuente | Umbrales |
| --- | --- | --- | --- | --- | --- | --- |
| CFE-AC-01 | Aire acondicionado | `estado`, `temperatura_ajuste` | AC encendido **Y** ajuste frío: grado 1 si ≤ 20 °C, 0 si ≥ 24 °C y lineal entre ambos (**gradual**) | Ajustar el termostato entre 24 y 26 °C | [S] p. 60 | 24–26 °C y 20 °C: **documento**. Rampa lineal: **equipo** |
| CFE-AC-02 | Aire acondicionado | `estado`, `ocupada` | AC encendido **Y** habitación desocupada | Apagar el AC al salir del espacio | [S] p. 61 | Binaria, **documento** |
| CFE-AC-03 | Aire acondicionado | `dias_desde_limpieza_filtro` | Días desde la última limpieza > 15 | Limpiar el filtro de aire | [S] p. 61 | 15 días: **documento** |
| CFE-RF-01 | Refrigerador | `distancia_pared_cm` | Distancia corta: grado 1 si ≤ 5 cm, 0 si ≥ 10 cm y lineal entre ambos (**gradual**) | Separarlo 10 cm de la pared y alejarlo de fuentes de calor | [L] p. 111 | 10 cm: **documento**. 5 cm y rampa: **equipo** |
| CFE-IL-01 | Iluminación | `luces_encendidas`, `ocupada` | Luces encendidas **Y** habitación vacía | Apagar las luces y aprovechar la luz natural | [S] p. 62 | Binaria, **documento** |
| CFE-PC-01 | Computadora | `encendida`, `en_uso` | Encendida **Y** sin uso | Modo de ahorro, apagar el monitor y el regulador | [L] p. 110; [S] p. 63 | Binaria, **documento** |
| CFE-EL-01 | Electrónicos y cargadores | `conectados_sin_uso` | Aparatos o cargadores conectados sin usarse (consumo en espera) | Desconectarlos o cortar la corriente con un multicontacto | [S] pp. 58, 74; [L] p. 111 | Binaria, **documento** |

El registro también se exporta en [resultados/registro_reglas_cfe.csv](resultados/registro_reglas_cfe.csv).

### 3.2 Manejo de datos desconocidos y orden de las recomendaciones

- Los datos de cada aparato (estado, ocupación, temperatura de ajuste, etc.) se piden **por
  separado** (`--hechos archivo.json` o `--preguntar`). No se combinan con el pronóstico porque
  `Appliances` es un consumo **agregado**: sin mediciones por equipo no se puede atribuir una parte del
  consumo a un aparato. Por eso los hechos **no cambian la prioridad**, solo las recomendaciones.
- Se usa lógica de tres valores (Kleene). Un valor `null` o `"desconocido"` cuenta como faltante.
  - Si alguna condición **conocida** vale 0, la regla **no aplica** (no hace falta preguntar lo demás).
  - Si ninguna condición vale 0 pero falta un dato, la regla queda **pendiente** y se muestra la
    pregunta que el usuario debe responder (p. ej., «¿Hay alguien en la habitación donde está
    encendido el aire acondicionado?»).
  - Si todos los datos son conocidos, el grado de activación es el **mínimo** de las condiciones.
- **Orden:** primero las reglas activas, de mayor a menor grado de activación. Si hay empate, se usa
  el impacto esperado (criterio del equipo): aire acondicionado → refrigerador → iluminación →
  computadora → aparatos en espera, porque el AC es el equipo de mayor potencia del hogar. Al final se
  listan las reglas pendientes.

---

## 4. Pruebas históricas H1–H3

Las tres fechas de corte cumplieron las condiciones (144 lecturas consecutivas, 14 lecturas de la
franja objetivo y lectura real disponible), así que **no hubo cambio de corte**.

| Caso | Corte | Hora objetivo | P10 | P50 | P90 | Consumo habitual | Lectura real | Exceso % | Amplitud % | Prioridad | Reglas activadas (w → z) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| H1 · Mañana | 15/02/2016 06:50 | 07:00 | 25.48 | 37.65 | 52.72 | 50 | 70 | 0.00 | 54.48 | **17.69 baja** | bajo/estrecha (0.18 → 10); bajo/media (0.61 → 20) |
| H2 · Mediodía | 15/03/2016 13:50 | 14:00 | 40.63 | 53.59 | 106.19 | 70 | 50 | 0.00 | 93.65 | **24.00 baja** | bajo/media (0.41 → 20); bajo/amplia (0.27 → 30) |
| H3 · Tarde | 15/04/2016 18:40 | 18:50 | 59.67 | 111.31 | 258.99 | 125 | 100 | 0.00 | 159.46 | **30.00 baja** | bajo/amplia (1.00 → 30) |

**Comparación de errores absolutos (Wh)**

| Caso | Última lectura | Error Chronos \|P50 − real\| | Error última lectura | Mejor |
| --- | ---: | ---: | ---: | --- |
| H1 | 30 | **32.35** | 40.00 | Chronos |
| H2 | 50 | 3.59 | **0.00** | Última lectura |
| H3 | 100 | 11.31 | **0.00** | Última lectura |
| Promedio | | 15.75 | 13.33 | |

![H1](resultados/H1_pronostico.png)
![H2](resultados/H2_pronostico.png)
![H3](resultados/H3_pronostico.png)

Evidencia: [resultados/pruebas_historicas.txt](resultados/pruebas_historicas.txt) (incluye las 14
lecturas de referencia y la traza completa de cada corte) y
[resultados/pruebas_historicas.csv](resultados/pruebas_historicas.csv).

En los tres cortes, P50 quedó **por debajo** del consumo habitual, así que el exceso fue 0 % y la
prioridad salió baja. La amplitud sí varió: en H3 la banda llegó a 259 Wh, porque el contexto tenía
un pico de 500 Wh una hora antes, y eso subió la prioridad a 30, el máximo de la fila «bajo». En H1
la lectura real (70 Wh) quedó **fuera** de la banda P10–P90 (25–53 Wh). Fue un aumento que el modelo
no anticipó.

---

## 5. Pruebas controladas C1–C5 (y C6 en el traslape)

Los hechos de aparato usados en C2 y C4 están en [ejemplos/](ejemplos/).

- **C2:** `aire_acondicionado = {estado: encendido, ocupada: false, temperatura_ajuste: 22}`
- **C4:** los mismos valores, pero `ocupada: "desconocido"`

| Caso | P10/P50/P90 (Wh) | Ref. (Wh) | Exceso % | Amplitud % | Esperado (a mano) | Obtenido | Recomendaciones | Resultado |
| --- | --- | --- | ---: | ---: | --- | --- | --- | --- |
| C1 · Consumo habitual | 56/80/104 | 80 | 0 | 60 | 20.00 (baja) | 20.00 (baja) | — | OK |
| C2 · Exceso | 96/120/144 | 80 | 50 | 60 | 55.00 (media) | 55.00 (media) | **Activas:** CFE-AC-02 (1.00), CFE-AC-01 (0.50). **Pendiente:** CFE-AC-03 | OK |
| C3 · Exceso y banda amplia | 96/144/176 | 80 | 80 | 100 | 91.15 (alta) | 91.15 (alta) | — | OK |
| C4 · Dato desconocido | 96/120/144 | 80 | 50 | 60 | 55.00 (media) | 55.00 (media) | **Activa:** CFE-AC-01 (0.50). **Pendientes:** CFE-AC-02 («¿Hay alguien en la habitación…?»), CFE-AC-03 | OK |
| C5 · Sin referencia | 96/120/144 | sin dato | — | — | sin calcular | sin calcular | — | OK |
| C6 · Traslape (agregado) | 96/96/132 | 80 | 20 | 45 | 29.73 (baja) | 29.73 (baja) | — | OK |

Evidencia: [resultados/pruebas_controladas.txt](resultados/pruebas_controladas.txt) y
[resultados/pruebas_controladas.csv](resultados/pruebas_controladas.csv). Ejemplo de salida (C2):

```
Consumo esperado en los próximos 10 min: 120.0 Wh (banda probable 96.0–144.0 Wh).
Consumo habitual en esta franja: 80.0 Wh. El pronóstico está 50.0 % por encima de lo habitual.
Entradas difusas: exceso = 50.0 %, amplitud de banda = 60.0 %.
Prioridad de verificación: 55.0/100 (MEDIA).
Reglas difusas activadas:
  - SI exceso es medio Y banda es media ENTONCES 55  (fuerza 0.667)
Acciones de ahorro sugeridas (CFE):
  1. [CFE-AC-02] Aire acondicionado — Apagar el aire acondicionado al salir del espacio en el que se usa. (activación 1.00). Fuente: CFE (2024). Somos más que ahorro. Guía de consumo responsable, «Consideraciones para aires acondicionados», p. 61.
  2. [CFE-AC-01] Aire acondicionado — Ajustar el termostato entre 24 y 26 °C; por debajo de 20 °C el compresor trabaja más y consume más energía. (activación 0.50). Fuente: CFE (2024). Somos más que ahorro. Guía de consumo responsable, «Consideraciones para aires acondicionados», p. 60.
Recomendaciones que requieren confirmación del usuario:
  - [CFE-AC-03] Aire acondicionado: ¿Hace cuántos días se limpió el filtro del aire acondicionado?
```

**Cambio entre C2 y C4.** Los valores numéricos son idénticos, así que la **prioridad no cambia
(55, media)**: los hechos del aparato no intervienen en el sistema difuso. Lo que cambia es la
recomendación. En C2 la regla CFE-AC-02 («apagar el AC al salir») se activa con grado 1 y queda en
primer lugar. En C4 se desconoce la ocupación, y como «AC encendido» es verdadero, la regla no puede
descartarse ni confirmarse: queda **pendiente** y se pide al usuario que confirme si hay alguien en la
habitación. CFE-AC-01 (temperatura 22 °C, activación gradual (24 − 22)/4 = 0.50) no depende de la
ocupación y se mantiene activa en ambos casos.

**Tratamiento de C5.** Sin referencia no se pueden calcular el exceso ni la amplitud. La aplicación
muestra el pronóstico (120 Wh, banda 96–144 Wh) e indica: «Consumo habitual: SIN DATO. Falta la
referencia (mediana de la misma franja en los 14 días previos), por lo que la prioridad queda SIN
CALCULAR». No inventa un valor ni usa cero, lo que evitaría una división entre cero.

---

## 6. Comprobación manual en el traslape

### Caso C6: exceso 20 %, amplitud 45 % (cuatro reglas activas)

Exceso = (96 − 80)/80 × 100 = 20 %; amplitud = (132 − 96)/80 × 100 = 45 %.

| Término | Cálculo | μ |
| --- | --- | ---: |
| exceso bajo | (30 − 20)/(30 − 10) | 0.500 |
| exceso medio | (20 − 10)/(40 − 10) | 0.333 |
| exceso alto | 20 < 50 | 0 |
| banda estrecha | (60 − 45)/(60 − 30) | 0.500 |
| banda media | (45 − 30)/(70 − 30) | 0.375 |
| banda amplia | 45 < 80 | 0 |

| Regla | Fuerza w = mín | Constante z | w·z |
| --- | ---: | ---: | ---: |
| bajo ∧ estrecha | mín(0.500, 0.500) = 0.500 | 10 | 5.000 |
| bajo ∧ media | mín(0.500, 0.375) = 0.375 | 20 | 7.500 |
| medio ∧ estrecha | mín(0.333, 0.500) = 0.333 | 45 | 15.000 |
| medio ∧ media | mín(0.333, 0.375) = 0.333 | 55 | 18.333 |
| **Σ** | **1.5417** | | **45.833** |

Prioridad = 45.833 ÷ 1.5417 = **29.73 → baja**. Coincide con lo que obtuvo el programa.

### Caso C3: exceso 80 %, amplitud 100 % (dos reglas activas)

μ_alto(80) = 1; μ_media(100) = (110 − 100)/40 = 0.25; μ_amplia(100) = (100 − 80)/50 = 0.40.

| Regla | w | z | w·z |
| --- | ---: | ---: | ---: |
| alto ∧ media | 0.25 | 85 | 21.25 |
| alto ∧ amplia | 0.40 | 95 | 38.00 |
| **Σ** | **0.65** | | **59.25** |

Prioridad = 59.25 ÷ 0.65 = **91.15 → alta**. Coincide con lo que obtuvo el programa.

---

## 7. Conclusiones

**Qué funcionó.**

- El flujo completo corre localmente: carga del histórico, validación del corte, pronóstico P10/P50/P90
  con Chronos-Bolt Tiny, referencia de 14 días, inferencia Sugeno con su traza y recomendaciones de la
  CFE con su fuente.
- Las seis pruebas controladas dieron exactamente el valor calculado a mano.
- Las funciones de pertenencia cubren todo el dominio, así que siempre se activa al menos una regla.
- El manejo de datos desconocidos distingue entre «no aplica» y «pendiente», y dice qué debe
  confirmar el usuario.

**Dónde hubo diferencias.**

- **Exactitud del pronóstico.** Chronos solo superó a la última lectura en H1 (32.4 vs 40.0 Wh). En H2
  y H3 la última lectura acertó exactamente (error 0). `Appliances` se registra en pasos de 10 Wh y
  suele mantenerse plana durante varios intervalos, lo que favorece al pronóstico ingenuo. En
  cambio, Chronos aporta la **banda de incertidumbre**, que la última lectura no tiene. Tres cortes son
  muy pocos para concluir cuál método es mejor en general.
- **Lectura fuera de la banda.** En H1 la lectura real (70 Wh) quedó por encima de P90 (52.7 Wh): fue
  un aumento matutino que el contexto de 24 h no anticipaba.
- **Exceso nulo en los tres cortes.** P50 quedó por debajo de la mediana habitual. El modelo tiende a
  seguir el nivel base reciente, mientras que la mediana de la franja incluye días con picos (p. ej.,
  320, 340 y 410 Wh en H3). Por eso, en los datos reales la prioridad dependió solo de la amplitud y
  nunca pasó de «baja».

**Datos adicionales para atribuir consumo a un aparato.**

- Mediciones **por equipo** (enchufes inteligentes o submedidores en el aire acondicionado, el
  refrigerador, la iluminación, etc.) con la misma resolución de 10 min.
- El estado de cada equipo (encendido/apagado/en espera) con marca de tiempo, la ocupación por
  habitación, el ajuste de temperatura y la potencia nominal de cada aparato.
- Con esos datos se podrían pronosticar series por aparato o aplicar desagregación de carga
  (NILM). Así cada recomendación de la CFE se vincularía con el consumo que realmente genera, en lugar
  de evaluarse por separado del total agregado.

---

## 8. Archivos

| Archivo | Contenido |
| --- | --- |
| `app.py` | Aplicación de línea de comandos (modo `historico` con Chronos y modo `manual`). |
| `pruebas.py` | Ejecuta H1–H3 y C1–C6, comprueba la cobertura y genera las gráficas y los CSV. |
| `src/` | Código de datos, pronóstico, sistema difuso, reglas CFE y mensajes. |
| `resultados/ejecucion_completa.txt` | Registro completo de la última ejecución de todas las pruebas. |
| `requirements.txt`, `README.md` | Dependencias e instrucciones para ejecutar localmente. |
