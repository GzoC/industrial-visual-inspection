# Preparar datos de inspección

## Montaje de taller

1. Fija el teléfono o cámara en un soporte perpendicular al plano. Marca la posición del soporte y usa un alojamiento que presente una sola tuerca por su misma cara. Deja margen libre en la ROI para estimar el fondo. Coloca un pequeño testigo de textura de bajo contraste en el soporte para poder juzgar foco incluso cuando esté vacío.
2. Usa fondo mate y luz difusa repetible. Fija enfoque, exposición, balance de blancos, distancia, lente y resolución. Comprueba el histograma y los reflejos sobre metal. Guarda capturas de soporte vacío, pieza desplazada, luz deficiente y desenfoque. Identifica el modelo de cámara, altura, luz, referencia de pieza, útil y sesión en la hoja de ensayo.
3. Fotografía conformes representativas y conformes difíciles, incluidas variaciones admitidas de acabado, giro y brillo. Incluye defectos leves cercanos al límite acordado, distintas posiciones de la marca y casos evidentes. Si hay varias vistas, asigna `piece` antes del primer disparo. Guarda los originales.
4. Define con calidad la cara inspeccionada y el criterio de conformidad. Dos personas pueden revisar a ciegas los casos frontera y resolver desacuerdos antes de congelar la referencia. Conserva responsable, fecha, procedimiento y adjudicación junto al CSV. Una etiqueta `defectuosa` requiere un criterio independiente del modelo.
5. Antes de aumentar imágenes, distribuye identidades físicas en entrenamiento, calibración y prueba. Reserva un lote o sesión distintos para probar deriva. Documenta el criterio de selección, el sesgo de muestreo y cuántas piezas únicas respaldan cada tasa.

## Carpetas y manifiestos

`--good` y `--input` leen archivos del primer nivel con extensiones PNG, JPG/JPEG, BMP, TIFF o WebP. Con `--good` la herramienta asigna aproximadamente 75 % a entrenamiento y 25 % a calibración mediante semilla fija. Para esta ruta prepara al menos ocho fotos utilizables, una por pieza física. Más piezas, acabados y sesiones aumentan la variedad que se puede aprender. El mínimo técnico del ajuste es de dos capturas por partición.

Un manifiesto es CSV UTF-8 con cabecera. `path,label` son obligatorios. Las etiquetas admitidas son `conforme`, `defectuosa` y `sin_pieza`. Los campos opcionales son `piece,lot,session,mask,split,condition,defect,captured_at`. `mask` es una imagen del mismo tamaño que la fotografía. El fondo vale cero y un valor positivo indica defecto. `captured_at` admite ISO 8601 con zona, por ejemplo `2026-02-02T10:15:00-03:00`. Las rutas se resuelven desde el manifiesto.

Las particiones explícitas son `train`, `cal`, `test` y `shift`. Si se usan, deben constar en todas las filas. `train` usa únicamente las dos primeras y exige conformes. `evaluate` selecciona `test` por defecto o `shift` con `--split shift`. En un manifiesto de evaluación sin particiones se evalúan todas las filas. Una carpeta de inferencia puede mezclar capturas buenas y dañadas. Una imagen dañada deja evento `CAPTURA_INVALIDA` y el lote continúa.

~~~console
ivi validate-data --manifest data/estudio.csv --group-by session
ivi train --manifest data/estudio.csv --group-by session --out runs/modelo-reservado
ivi evaluate --manifest data/estudio.csv --model runs/modelo-reservado --out runs/prueba
ivi evaluate --manifest data/estudio.csv --split shift --model runs/modelo-reservado --out runs/cambio
~~~

Con varias vistas, informa `piece` en todas. El validador detecta un identificador repartido entre particiones. `--group-by session` o `lot` añade la restricción de grupo y exige ese campo. Si sólo hay conformes sin `split`, se asignan juntas las vistas conectadas por pieza o por el grupo elegido. La evaluación comprueba los identificadores y los SHA-256 contra el modelo congelado. Un hash detecta copias idénticas. Una recodificación o una vista diferente exige identidad documentada. Sin identificadores sólo se verifica la separación de archivos y contenido idéntico.

Las salidas requieren directorios nuevos. El inspector escribe sus propias vistas y deja los archivos fuente en su lugar. En el taller, resguarda CSV y JSONL junto con `model.json`, `weights.npz`, los originales y la revisión humana. Una nueva ejecución genera otros UUID y tiempos de procesamiento.

## Demo sintética

El generador asigna identidad y partición antes de crear dos vistas por pieza o condición de soporte. Las semillas derivan de identidad y vista. La geometría nominal, el material y las variaciones ópticas preceden a la aplicación de una muesca de borde o una marca superficial. Las máscaras registran los píxeles intervenidos. Los nombres son hashes opacos y todas las clases usan el mismo tamaño de imagen y codificador PNG.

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
