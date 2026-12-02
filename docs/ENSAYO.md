# Ensayo histórico G1 · semilla 1729

Código del histórico en el commit auditado `d6e68a4b48762db38584381903444412017aac3f`, receta 1.0 y generador original G1 (sin campo de versión en el artefacto). El ZIP y la captura de esta publicación histórica se conservan. [Resultados posteriores con el generador G2](AUDITORIA.md)

La unidad del balance es **una captura**. Las dos vistas de una misma identidad pueden correlacionarse. La decisión nominal combinada aceptó 7 de 28 defectuosas y rechazó 0 de 30 conformes. Se conservan todos los disparos, incluidos dos del soporte vacío. Al descomprimir el archivo de evidencia, `test/report.html` y `shift/report.html` permiten abrir cada evento y contrastarlo con los archivos CSV y JSONL. [Evidencia de los dos ensayos](evidence/demo-sintetica.zip)

## Diseño congelado

| Partición | Identidades | Capturas | Uso |
|---|---:|---:|---|
| train | 32 | 64 | Referencia de piezas conformes |
| cal | 18 | 36 | Umbrales con conformes independientes |
| test | 30 | 60 | Evaluación nominal |
| shift | 30 | 60 | Evaluación bajo luz oblicua y menor brillo |

Cada bloque de ensayo usa 26 identidades con adquisición nominal (12 conformes, 7 con muesca y 7 con marca) y cuatro condiciones adicionales (vacío, desenfocado, sobreexpuesto y desplazado). Hay dos disparos por identidad. Se asignó la partición antes de producir las vistas. El cambio de iluminación afecta a todas las clases del segundo bloque. Como son identidades distintas, la diferencia entre tasas incluye variación muestral además del cambio óptico.

Versión del paquete 0.1.0, receta `tuerca-hex-fondo-oscuro` 1.0, semilla 1729. Modelo de esta publicación `fa883760cb81b4badaed28c21791f4bb287ba030d908b0d13d24598d3b1542fe`. Los umbrales de revisión/rechazo fueron 1,5555 / 2,9355 para geometría y 8,5870 / 15,2611 para apariencia. Ambos ensayos usaron el mismo modelo congelado. El archivo `summary.json` de cada ensayo contiene los valores completos y las huellas de sus 100 capturas de ajuste. La receta y los criterios de decisión se fijaron antes de medir la prueba.

## Resultados para calidad

| Bloque y método | Escape | Falso rechazo | Automática | Revisión | Inválida |
|---|---:|---:|---:|---:|---:|
| Nominal · clásico | 14/28 | 0/30 | 33/60 | 23/60 | 4/60 |
| Nominal · anomalías | 10/28 | 0/30 | 33/60 | 23/60 | 4/60 |
| Nominal · combinado | **7/28** | **0/30** | **24/60** | **32/60** | **4/60** |
| Luz oblicua · clásico | 12/28 | 0/30 | 32/60 | 22/60 | 6/60 |
| Luz oblicua · anomalías | 10/28 | 0/30 | 27/60 | 27/60 | 6/60 |
| Luz oblicua · combinado | **8/28** | **0/30** | **25/60** | **29/60** | **6/60** |

**Matriz combinada.** La referencia «conforme» incluye piezas buenas desplazadas y capturas de piezas buenas con adquisición degradada.

| Bloque | Referencia | ACEPTADA | RECHAZADA | REVISAR | CAPTURA_INVALIDA |
|---|---|---:|---:|---:|---:|
| Nominal | Conforme | 14 | 0 | 12 | 4 |
| Nominal | Defectuosa | 7 | 1 | 20 | 0 |
| Nominal | Sin pieza | 0 | 2 | 0 | 0 |
| Luz oblicua | Conforme | 13 | 0 | 13 | 4 |
| Luz oblicua | Defectuosa | 8 | 4 | 16 | 0 |
| Luz oblicua | Sin pieza | 0 | 0 | 0 | 2 |

| Bloque y defecto conocido | ACEPTADA | RECHAZADA | REVISAR | CAPTURA_INVALIDA |
|---|---:|---:|---:|---:|
| Nominal · marca | 7 | 0 | 7 | 0 |
| Nominal · muesca | 0 | 1 | 13 | 0 |
| Luz oblicua · marca | 7 | 0 | 7 | 0 |
| Luz oblicua · muesca | 1 | 4 | 9 | 0 |

En nominal, **32/60** revisiones (53,3 %) se repartieron entre proporción de agujero (17), apariencia (9), solidez (4) y posición (2). Las **4/60** inválidas (6,7 %) fueron dos por foco y dos por iluminación. Bajo luz oblicua, las **29/60** revisiones (48,3 %) fueron por proporción de agujero (15), apariencia (7), solidez (5) y posición (2). Las **6/60** inválidas (10 %) fueron cuatro por foco o textura insuficiente y dos por iluminación. Los informes incluyen las matrices por condición y método y muestran «sin datos» cuando el denominador vale cero.

## Tres fallos observados

1. **Marcas superficiales aceptadas.** Las marcas explican los siete escapes nominales. En el bloque de luz oblicua escapan otras siete marcas y una muesca. Los filtros del informe permiten inspeccionar las imágenes concretas, sus puntuaciones y los umbrales usados.
2. **Poca resolución automática cerca del límite.** Trece de las catorce capturas nominales con muesca pasaron a revisión. También se derivaron 10 de las 24 capturas conformes en condición nominal, más las dos desplazadas. El 0/30 de falsos rechazos coexistió con sólo 40 % de cobertura automática.
3. **Pérdida de la incidencia de ausencia bajo luz oblicua.** Ambos disparos nominales del soporte vacío dieron `pieza_ausente`. Los dos vacíos del segundo bloque cayeron bajo el umbral de foco o textura y quedaron inválidos. Se necesita una referencia de enfoque que siga siendo visible en los extremos de iluminación del taller.

**Localización.** En ambos bloques la máscara predicha estuvo vacía en todas las capturas con máscara. IoU media nominal **0,00 en 28/28** máscaras y **0,00 en 28/28** con luz oblicua. El umbral de rechazo de apariencia jamás se alcanzó en estas tomas. El color del mapa muestra variación continua. Usarlo para medir o delimitar daños requeriría otra validación.

## Latencia de CPU

Windows x64, Intel Core i7-10750H a 2,60 GHz, 12 procesadores lógicos. Python 3.12.13, OpenCV 4.12.0, un hilo de OpenCV y ROI de 192 × 192. Se midió cada disparo, incluida la primera inferencia y las salidas tempranas, con reloj monotónico. Cada bloque tiene 60 capturas. Los percentiles del total se calculan sobre los tiempos totales individuales.

| Etapa | Nominal mediana / p95 (ms) | Luz oblicua mediana / p95 (ms) |
|---|---:|---:|
| Lectura y decodificación | 1,64 / 2,11 | 1,57 / 2,30 |
| ROI, calidad, contornos y descriptores | 6,23 / 8,74 | 5,74 / 8,04 |
| Puntuación, decisión y proyección del mapa | 0,38 / 0,70 | 0,26 / 0,57 |
| **Total por imagen** | **8,32 / 11,06** | **7,86 / 10,75** |

La medición termina antes de crear los JPEG, escribir los eventos y generar el informe. Para un piloto de línea hace falta cronometrar también adquisición, almacenamiento y respuesta de calidad de extremo a extremo.

## Verificación y condiciones para un piloto

Se instaló el paquete construido en un entorno virtual limpio. Pytest ejercita la precedencia, los umbrales exactos, la alineación, la repetición del modelo en otro proceso, la separación por identidad y lote, colisiones de salida, la integridad de originales y un lote mixto con un archivo dañado. Un recuento independiente sobre CSV verifica las matrices y las tasas de los tres métodos y su correspondencia con JSONL y el contenido del HTML. En Edge sin conexión se seleccionaron los 60 casos nominales, se decodificaron sus imágenes y se comprobaron los cuatro filtros de estado y los dos de errores.

Se descargó un clon público nuevo y se instaló con Python 3.12 y los paquetes en caché. La demo reprodujo la huella del modelo publicado. Los comandos de taller del README se ejecutaron con 16 conformes sintéticas de identidad distinta y una carpeta nueva de tres archivos con nombres arbitrarios. La CLI registró las tres filas, marcó el JPEG dañado como inválido y el consumidor de eventos leyó el lote etiquetado. La matriz de CI completó instalación, Ruff, 14 pruebas y demo en Windows (Python 3.12 y 3.13) y Ubuntu (3.11 y 3.12). [Verificación en GitHub Actions](https://github.com/GzoC/industrial-visual-inspection/actions/runs/46654990109)

Para una decisión de planta faltan fotos de piezas físicas con referencia humana, variabilidad entre sesiones y lotes, patrones de tamaño conocido y un estudio de repetibilidad. El piloto debería acordar el coste de un escape y la capacidad de revisión por turno, reservar una prueba ciega antes de fijar los parámetros y medir por pieza física además de por disparo. Esta muestra sintética permite describir los conteos observados. Una tasa industrial del 1 % requeriría un ensayo independiente dimensionado para esa afirmación.
