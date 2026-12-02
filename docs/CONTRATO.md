# Contrato de inspección y evento de calidad

## Qué ve la estación

La receta `tuerca-hex-fondo-oscuro` v1.0 describe una tuerca individual presentada siempre por la misma cara. La ROI se expresa como `[x0,y0,x1,y1]` en fracciones del ancho y alto. Dentro de ella se toma el cuadrado central y se reduce por área a 192 × 192 px. Una ROI de menos de 192 px de lado da una captura inválida. El evento registra el recorte en coordenadas de la imagen decodificada.

La demo entrena con giros de ±4°, radios exteriores de 52–55 px, radios de agujero de 18–20 px y pequeños desplazamientos. El operario mantiene la orientación con el útil. El algoritmo mide el desplazamiento respecto del centro antes de alinear y sólo traslada para comparar parches. Conserva escala, orientación y cara visible. La prueba de alineación verifica que una traslación reaparece en la posición correcta del mapa y que una imagen invertida conserva otra distribución de descriptores. La estación carece de una regla certificada de orientación o de identificación de la cara.

La altura modifica los píxeles que ocupa una misma muesca. Una marca estrecha puede diluirse en un parche de 8 × 8 px al reducir la ROI. El reflejo de una superficie brillante puede tapar la marca o parecer otra anomalía. La inclinación de cámara cambia la proyección del agujero. La pérdida de foco elimina gradientes. Por ello la receta informa áreas y distancias en píxeles. Para establecer un defecto mínimo observable hay que fotografiar patrones o defectos de tamaño conocido bajo las condiciones extremas admitidas y medir su tasa de detección. Una conversión a mm exigiría calibración trazable en el plano de la pieza y verificación de perspectiva y distorsión.

## Reglas en orden de aplicación

| Orden | Regla de la receta v1.0 | Resultado |
|---|---|---|
| 1 | Archivo ausente, ilegible o ROI demasiado pequeña | CAPTURA_INVALIDA |
| 2 | Media de gris fuera de [15, 238], o al menos 55 % de la ROI con gris <4 o >251 | CAPTURA_INVALIDA por iluminación |
| 3 | Varianza del laplaciano <75 | CAPTURA_INVALIDA por foco o soporte sin textura |
| 4 | Ningún contorno exterior ocupa al menos 1,2 % de la ROI | RECHAZADA por pieza ausente |
| 5 | Más de un objeto significativo | REVISAR |
| 6 | Centro desplazado más de 21 px o pieza en contacto con el límite de la ROI | REVISAR por posición |
| 7 | Alguna señal alcanza su umbral de rechazo | RECHAZADA |
| 8 | Alguna señal alcanza su umbral de revisión | REVISAR |
| 9 | Las dos señales quedan bajo sus umbrales de revisión | ACEPTADA |

Los tres métodos comparten las reglas 1–6 porque pertenecen a la estación. Ante un empate de severidad en la fusión se informa primero la regla geométrica y se conservan ambos resultados. Un soporte vacío necesita contraste de enfoque suficiente. La foto negra cae en la regla 2. Una pieza desplazada se aparta antes de que la alineación pueda ocultar el desplazamiento.

## Dos señales reproducibles

**Geometría.** OpenCV estima el gris del fondo con la mediana de una banda periférica de 4 px. La receta segmenta píxeles más claros que el fondo por más de 34 niveles. La opción `dark` invierte el sentido. Se usa el contorno exterior y su mayor contorno hijo. La superposición dibuja el exterior en amarillo, el agujero en cian, la envolvente convexa en violeta y el centro en verde. Se miden área exterior, razón área del agujero/área exterior y solidez (área exterior/área convexa). Si falta agujero, su razón vale cero. Cada distancia absoluta a la mediana de entrenamiento se divide por su escala robusta. La mayor distancia determina la puntuación y el nombre de la señal geométrica.

**Apariencia.** Tras centrar, cada parche aporta las medias de tres canales Lab, la desviación de luminosidad y el gradiente Sobel medio. Los centros y escalas se estiman por posición exclusivamente con `train`. La escala usa 1,4826 × desviación absoluta mediana, con un suelo por descriptor. La zona de comparación se aprende de la mediana de luminosidad y se expande un parche para cubrir el borde. Se toma la raíz de la media de los cuadrados de las desviaciones normalizadas por parche y el máximo espacial como puntuación de imagen. Son operaciones de CPU sobre una rejilla de 24 × 24 y un conjunto pequeño de matrices. El modelo se distribuye localmente como NPZ y JSON.

**Calibración.** Los umbrales de revisión son los percentiles 85 de las puntuaciones conformes de `cal`. Los de rechazo son los máximos de calibración multiplicados por un margen predefinido de 1,25, con suelos numéricos para muestras idénticas. Geometría y apariencia se calibran por separado. Igualar el umbral entra en el estado de mayor severidad. La calibración conforme caracteriza la distribución de puntuaciones buenas y la derivación esperable en condiciones parecidas. Medir escapes exige defectuosas independientes. Un nuevo ajuste requiere otro ensayo reservado.

**Mapa.** Cada celda del mapa se devuelve a la posición de cámara y se superpone con una escala común al lote. Para IoU se usa `puntuación local >= umbral de rechazo de anomalías`, expansión por vecino más próximo y predicción cero fuera de la ROI. IoU es intersección/unión en el plano de la máscara original. Se publica la media por captura con máscara y mapa, junto con el número de máscaras disponibles y puntuadas. Si faltan máscara, mapa o unión, el valor queda vacío. En el ensayo histórico G1 el mapa umbralizado obtuvo IoU media 0,00. El mapa de intensidad es una ayuda visual para el revisor.

**Máscara de referencia.** Validación y evaluación usan el mismo lector. El archivo debe decodificarse a un solo canal de enteros sin signo de 8 o 16 bits, con el alto, ancho y orientación de la foto decodificada. Un cero representa fondo. Cualquier valor mayor que cero representa defecto, evaluado a su profundidad original. Por ejemplo, los PNG `uint8` con 0/1 o 0/255 y los PNG `uint16` con 0/1 representan la misma región si los píxeles positivos ocupan las mismas posiciones. Una máscara de color, con alfa o de tipo incompatible detiene la evaluación con la ruta, la forma y el tipo recibido. Los errores de lectura o dimensiones también identifican la anotación afectada.

**Receta 1.1 de superficie.** El candidato conserva la geometría y los parches. Calcula el cierre morfológico menos la intensidad en gris con un disco de 11 px. Excluye exterior, agujero y la franja erosionada de borde. Escala la respuesta para igualar la mediana de los máximos de los parches y del contraste en entrenamiento conforme. El máximo de los dos mapas forma la señal de apariencia. Revisión y rechazo se calibran sobre capturas conformes separadas. El umbral de rechazo se aplica también al mapa para obtener la máscara binaria. [Ensayo y artefactos](AUDITORIA.md)

**Validación y escritura.** La estación comprueba rangos, tipos, orden y finitud antes del ajuste. Hay tres escalas geométricas positivas. La carga del modelo valida la receta, dimensiones de rejilla, soporte, escalas, umbrales y firma de contenido. Los exportadores exigen JSON finito. Los lotes se escriben en un directorio hermano y se publican al completar los archivos. Los resultados existentes están protegidos.

La receta admite los nombres funcionales de [la receta base](../src/inspection/nut.json) y la opción `surface_kernel_px`. Esta opción habilita el contraste de superficie y genera el peso `surface_gain` con cualquier identificador de versión. Guarda metadatos descriptivos propios dentro del objeto `setup`. Una clave desconocida en la raíz o una clave JSON duplicada en cualquier objeto interrumpen la carga antes del entrenamiento.

`ivi demo` valida la receta y la semilla antes de generar las imágenes. Publica el conjunto de datos, el modelo y los dos informes como una sola carpeta al terminar. Si falla una etapa, se puede corregir la causa y repetir el mismo comando y destino. Si el destino ya existía al comenzar, la demo lo conserva.

## Evento v1 y relación con los archivos

`events.jsonl` contiene un objeto JSON por línea. `inspections.csv` conserva las mismas claves y serializa diccionarios como JSON. Un informe transportable necesita el HTML y su carpeta `evidence/`. `summary.json` añade la receta completa, las particiones de ajuste con SHA-256, el entorno, el balance de los tres métodos y sus desgloses.

| Campos | Significado |
|---|---|
| `schema, inspection_id, capture, sha256, pixel_sha256` | Versión del evento, UUID de la inspección, nombre de origen y huellas de archivo y píxeles decodificados. Reinspeccionar genera un UUID nuevo. |
| `piece, lot, session, source, split` | Identificadores aportados, procedencia y partición. En carpetas sin manifiesto se conservan vacíos los identificadores desconocidos. |
| `captured_at, capture_clock` | Hora ISO 8601 con zona si el manifiesto la aporta. Por defecto quedan fecha vacía y origen `desconocido`. |
| `processed_at, process_clock` | Inicio del procesamiento, reloj del sistema en UTC. |
| `recipe, recipe_version, model_id` | Identificador, versión de receta y SHA-256 de metadatos y matrices aprendidas. Se comprueba al cargar. |
| `classic, anomaly, final` y sus campos `_reason` | Estado de cada método y regla aplicada. |
| `geometry_score, anomaly_score, measures` | Puntuaciones y mediciones disponibles según la etapa alcanzada. Una decisión temprana deja las puntuaciones en `null`. |
| `thresholds, capture_limits` | Pares revisión/rechazo para cada puntuación y parámetros de captura, segmentación y posición. |
| `label, defect, condition` | Referencia y anotaciones aportadas por el manifiesto. Sirven para la evaluación posterior. |
| `original, overlay, heatmap` | Rutas relativas de evidencias. La vista original es una copia JPEG de hasta 960 px de lado mayor. Una ruta vacía indica evidencia indisponible. |
| `mask_supplied, mask_iou` | Disponibilidad de máscara y concordancia medida. |
| `ms` | Milisegundos por lectura/decodificación, observación, decisión/proyección y total. Exportación y generación de evidencias se ejecutan después. |

El consumidor de ejemplo lee JSONL, deduplica UUID, cuenta estados por lote y distingue revisión manual de repetición de captura. Así puede alimentarse un histórico de calidad sin conectar un PLC ni escribir órdenes al proceso. [Consumidor de eventos](../examples/count_events.py)
