# Preparar datos de inspección

## Montaje de taller

1. Fija el teléfono o cámara en un soporte perpendicular al plano. Marca la posición del soporte y usa un alojamiento que presente una sola tuerca por su misma cara. Deja margen libre en la ROI para estimar el fondo. Coloca un pequeño testigo de textura de bajo contraste en el soporte para poder juzgar foco incluso cuando esté vacío.
2. Usa fondo mate y luz difusa repetible. Fija enfoque, exposición, balance de blancos, distancia, lente y resolución. Comprueba el histograma y los reflejos sobre metal. Guarda capturas de soporte vacío, pieza desplazada, luz deficiente y desenfoque. Identifica el modelo de cámara, altura, luz, referencia de pieza, útil y sesión en la hoja de ensayo.
3. Fotografía conformes representativas y conformes difíciles, incluidas variaciones admitidas de acabado, giro y brillo. Incluye defectos leves cercanos al límite acordado, distintas posiciones de la marca y casos evidentes. Si hay varias vistas, asigna `piece` antes del primer disparo. Guarda los originales.
4. Define con calidad la cara inspeccionada y el criterio de conformidad. Dos personas pueden revisar a ciegas los casos frontera y resolver desacuerdos antes de congelar la referencia. Conserva responsable, fecha, procedimiento y adjudicación junto al CSV. Una etiqueta `defectuosa` requiere un criterio independiente del modelo.
5. Antes de aumentar imágenes, distribuye identidades físicas en entrenamiento, calibración y prueba. Reserva un lote o sesión distintos para probar deriva. Documenta el criterio de selección, el sesgo de muestreo y cuántas piezas únicas respaldan cada tasa.

## Carpetas y manifiestos

`--good` y `--input` leen archivos del primer nivel con extensiones PNG, JPG/JPEG, BMP, TIFF o WebP. Con `--good` la herramienta asigna aproximadamente 75 % a entrenamiento y 25 % a calibración mediante semilla fija. Para esta ruta prepara al menos ocho fotos utilizables, una por pieza física. Más piezas, acabados y sesiones aumentan la variedad que se puede aprender. El mínimo técnico del ajuste es de dos capturas por partición.

Un manifiesto de estudio es CSV UTF-8 con cabecera. `path,label` son obligatorios. Las etiquetas admitidas son `conforme`, `defectuosa` y `sin_pieza`. Los campos opcionales son `piece,lot,session,mask,split,condition,defect,captured_at`. `mask` es una imagen del mismo tamaño que la fotografía. El fondo vale cero y un valor positivo indica defecto. `captured_at` admite ISO 8601 con zona, por ejemplo `2026-02-02T10:15:00-03:00`. Las rutas se resuelven desde el manifiesto.

Tanto en estudio como en producción, los nombres de columna deben ser únicos y tener contenido después de retirar espacios exteriores. Cada registro debe incluir exactamente tantas celdas como la cabecera. Para dejar vacío un campo opcional al final, conserva la coma final (por ejemplo, `captura.png,conforme,` bajo `path,label,lot`). Se admite UTF-8 con BOM. Una cabecera ambigua o una fila de longitud incorrecta detienen el comando y el diagnóstico identifica el archivo y la cabecera o la fila.

Para máscaras binarias de taller se admite, por ejemplo, PNG monocanal de 8 o 16 bits. Exporta los positivos en las coordenadas de la foto que procesa la estación. [Codificación y cálculo de IoU](CONTRATO.md)

Las particiones explícitas son `train`, `cal`, `test` y `shift`. Si se usan, deben constar en todas las filas. `train` usa únicamente las dos primeras y exige conformes. `evaluate` selecciona `test` por defecto o `shift` con `--split shift`. En un manifiesto de evaluación sin particiones se evalúan todas las filas. Una carpeta de inferencia puede mezclar capturas buenas y dañadas. Una imagen dañada deja evento `CAPTURA_INVALIDA` y el lote continúa.

~~~console
ivi validate-data --manifest data/estudio.csv --group-by session
ivi train --manifest data/estudio.csv --group-by session --out runs/modelo-reservado
ivi evaluate --manifest data/estudio.csv --model runs/modelo-reservado --out runs/prueba
ivi evaluate --manifest data/estudio.csv --split shift --model runs/modelo-reservado --out runs/cambio
~~~

Con varias vistas, informa `piece` en todas. El validador detecta un identificador repartido entre particiones. `--group-by session` o `lot` añade la restricción de grupo y exige ese campo. Si sólo hay conformes sin `split`, se asignan juntas las vistas conectadas por pieza o por el grupo elegido. Los tres comandos de estudio comprueban el manifiesto entero antes de elegir el bloque. Un SHA-256 cubre los bytes del archivo. Un segundo SHA-256 cubre el prefijo `ivi:bgr8:v1`, alto y ancho como enteros de 32 bits en orden de red y los píxeles BGR uint8 contiguos en orden de filas que recibe la inspección. Se rechazan coincidencias de cualquiera de las huellas, incluso dentro de una partición. Así se detectan también PNG y BMP con idéntica decodificación. Cambios de píxel, recorte, compresión con pérdidas y otras vistas requieren la identidad física o la reserva de lote/sesión. Dos vistas distintas de la misma pieza en un bloque son válidas y cuentan como capturas correlacionadas.

El modelo de formato 2 guarda las dos huellas de cada captura de entrenamiento y calibración. `evaluate` contrasta todos los bloques de ensayo con ese inventario. Un modelo válido de formato 1 sigue disponible para `inspect`. Para evaluar hay que reentrenar con los originales y conservar el modelo nuevo. Un SHA de archivo antiguo por sí solo no permite recuperar la huella de los píxeles.

En producción, `inspect --manifest` requiere únicamente `path` y admite `piece,lot,session,captured_at`. La hora requiere zona si se informa. Se registran todos los disparos y sus UUID. Las columnas de evaluación, incluida `label`, se ignoran en esta ruta. La lectura por carpeta sigue disponible. En estudios, una máscara declarada debe existir, decodificar y tener las dimensiones de la foto. Los diagnósticos incluyen la fila y la ruta. La salida completa se publica al terminar. Tras corregir una anotación se puede repetir el comando en el mismo destino libre.


Las salidas requieren directorios nuevos. El inspector escribe sus propias vistas y deja los archivos fuente en su lugar. En el taller, resguarda CSV y JSONL junto con `model.json`, `weights.npz`, los originales y la revisión humana. Una nueva ejecución genera otros UUID y tiempos de procesamiento.

## Demo sintética

El generador G2.0 asigna radios, acabado y daño en coordenadas de pieza usando la semilla y la identidad. La marca tiene posición angular, dirección, longitud, grosor y contraste propios. La muesca se ubica en uno de seis vértices y conserva su radio. Cada captura modifica pose, ruido y luz. Una misma transformación proyecta la pieza y la máscara; tras una rotación pequeña el número de píxeles puede variar por rasterización. Los nombres son hashes opacos y todas las clases usan el mismo tamaño de imagen y codificador PNG.

El test de controles emparejados genera la misma escena con y sin defecto y compara todos los píxeles fuera de la máscara. Otra prueba renombra copias idénticas con nombres que sugieren defectos y comprueba la misma decisión y puntuación. Los métodos reciben píxeles. El patrón de foco existe en todas las clases. El fondo cambia en el ensayo de luz oblicua para todas las clases a la vez.

## MVTec AD metal_nut

MVTec Software GmbH publica el conjunto de Bergmann et al., *MVTec AD — A Comprehensive Real-World Dataset for Unsupervised Anomaly Detection*, CVPR 2019. Sus imágenes y anotaciones se ofrecen bajo **CC BY-NC-SA 4.0**, con atribución, uso no comercial y obligación de compartir adaptaciones bajo la misma licencia. MVTec indica contactarles en caso de duda sobre un uso comercial. Obtén la copia local desde la fuente oficial y conserva los avisos de licencia. [Fuente, descarga y condiciones de MVTec](https://www.mvtec.com/research-teaching/datasets/mvtec-ad) · [Licencia CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)

~~~text
data/metal_nut/
  train/good/*.png
  test/good/*.png
  test/<tipo>/*.png
  ground_truth/<tipo>/<nombre>_mask.png
~~~

~~~console
ivi import-mvtec --root data/metal_nut --out runs/mvtec-import
ivi validate-data --manifest runs/mvtec-import/manifest.csv
ivi train --manifest runs/mvtec-import/manifest.csv --recipe runs/mvtec-import/recipe.json --out runs/mvtec-model
ivi evaluate --manifest runs/mvtec-import/manifest.csv --model runs/mvtec-model --out runs/mvtec-test
~~~

El importador escribe referencias a archivos locales y una receta inicial de polaridad oscura. Antes de abrir `test`, comprueba iluminación, contraste pieza/fondo, encuadre, tolerancia de posición y escala con `train/good`. Adapta la receta a ese montaje si procede y congélala junto con el modelo. La separación de entrenamiento/calibración usa sólo `train/good`, con semilla 1729. El test oficial y sus máscaras quedan para la evaluación final. El importador conserva la categoría de cada muestra defectuosa y no dispone de identificadores verificados de pieza física o lote.

Se probó la estructura con un banco artificial de 12 imágenes de ajuste y dos de test, incluida una máscara. **Benchmark oficial pendiente.** Los directorios de datos, informes de ejecución y pesos están excluidos de Git. La evidencia publicada procede exclusivamente del generador propio.
