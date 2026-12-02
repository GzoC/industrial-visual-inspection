# Auditoría de independencia, configuración y trazabilidad

El HEAD local y remoto al iniciar era **d6e68a4b48762db38584381903444412017aac3f**. Se reprodujeron los hallazgos en Windows usando los comandos públicos y los datos históricos. El ensayo nuevo y las recetas se congelaron en **5e6c92dc0438c8840fdd20727c020e72051fd1af**. La descarga incluye CSV, JSONL, resumen, HTML y evidencias de los cuatro lotes. [Informes G2](evidence/ensayo-g2.zip) · [Resultados y huellas de modelo](evidence/comparacion-g2.json)

| Hallazgo | Reproducción en el HEAD auditado | Causa | Corrección y regresión |
|---|---|---|---|
| Independencia | La copia entre test/shift pasó ambas evaluaciones. En el mismo test contó dos veces. El BMP recodificado desde train pasó como prueba. | Validaciones distintas por comando y huella limitada a los bytes. | Inventario completo de archivo y píxeles, más grupos físicos y contraste con el ajuste. La CLI rechaza las tres variantes. Dos vistas de una identidad en el mismo bloque pasan. |
| Receta y modelo | Margen 1e309 y escala [1] entrenaron con éxito. El informe del primero contenía Infinity. | Validación parcial, difusión de escalas NumPy y JSON permisivo. | Validación por campo en receta y modelo, formas exactas y exportación estricta. Pruebas por CLI con desbordamiento, brillo y cuantiles invertidos, tipos y escalas inválidas. |
| Publicación | Una segunda máscara ausente dejó tres JPEG, ningún registro y el destino ocupado. | La estación escribía directamente en el destino antes de terminar. | Verificación previa de anotaciones y publicación por renombrado. Se prueban ausencia, archivo dañado, tamaño erróneo, escritura fallida, reintento y protección del resultado anterior. |
| Trazabilidad | La CLI exigió carpeta en inspect y dejó vacíos los identificadores. | El lector con metadatos exigía etiqueta humana. | Manifiesto operativo con ruta y datos opcionales por disparo. Se cotejaron CSV, JSONL, HTML y consumidor con dos lotes, horas con zona, repetición y JPEG dañado. |
| Defecto físico | S0074 tenía máscaras de 89 y 9 px en dos vistas. | El sorteo del daño dependía de la captura. | G2.0 fija daño y pieza por identidad y los proyecta juntos. Pruebas con pose fija y cambiada para marca y muesca. |
| Apariencia | El histórico G1 tenía siete escapes nominales por marcas e IoU media cero. | En desarrollo se observaron dilución del contraste y máximos fuera del daño. | Receta candidata 1.1 con contraste de superficie. Comparación emparejada contra 1.0, con calibración sólo conforme. |

## Diagnóstico y elección

**Desarrollo G2.0, semilla 41017.** Se generaron 28 capturas con marca entre ambas condiciones. En todas, el soporte cubrió el 100 % de la máscara. Con pares idénticos salvo el daño, la pérdida mediana de gris en el defecto fue 35,52 niveles. La máxima pérdida de luminosidad Lab media por parche tuvo mediana 17,88 con lado 8 y 31,44 con lado 4. El parche del máximo tocó el defecto en 15/28 y 7/28 respectivamente. Cambiar sólo el tamaño de parche elevó el umbral de rechazo de apariencia de 13,89 a 24,85. [Medidas por captura](evidence/diagnostico-g2.json)

- En b1e43113ea504257.png, una marca de 7 px perdió 50,71 niveles de gris. Con lado 8, la caída de luminosidad por parche fue 3,88. El pico sobre el defecto fue 2,60 y el máximo de la imagen fue 10,79 en otra zona.
- En df6af95f44682a91.png, una marca de 50 px produjo una caída de 27,45 por parche. El máximo de 8,95 sí tocó la marca, aunque sólo alcanzó la zona de revisión.
- En un soporte vacío nítido, la varianza global de laplaciano cayó de 87,42 a 62,19 con luz oblicua y cruzó el mínimo de 75. La desviación local de gris del testigo permaneció en 12,68 y 10,64. Al desenfocar cayó a 1,65 y 1,47. Una sola escena emparejada no basta para modificar la puerta de calidad de cámara.

Se eligió el cierre morfológico interior de 11 px para conservar contraste de marcas estrechas y excluir el borde del agujero y el contorno. La ganancia se aprende con train conforme y los dos umbrales con cal conforme. La máscara de localización utiliza el mismo umbral de rechazo de imagen. [Protocolo congelado](../experiments/PROTOCOLO.md)

## Prueba nueva, G2.0 y semilla 73129

64 capturas de entrenamiento, 36 de calibración, 60 nominales y 60 con cambio de luz. Las dos recetas vieron las mismas imágenes. Cada denominador cuenta capturas, con dos vistas por identidad.

| Bloque y receta | Escape | Falso rechazo | Revisión | Automática | Inválida | IoU media |
|---|---:|---:|---:|---:|---:|---:|
| Nominal 1.0 | 12/28 | 0/30 | 23/60 | 33/60 | 4/60 | 0,000 en 28/28 máscaras |
| Nominal 1.1 | 6/28 | 0/30 | 23/60 | 33/60 | 4/60 | 0,190 en 28/28 |
| Oblicua 1.0 | 9/28 | 0/30 | 29/60 | 25/60 | 6/60 | 0,000 en 28/28 |
| Oblicua 1.1 | 4/28 | 0/30 | 22/60 | 32/60 | 6/60 | 0,386 en 28/28 |

El candidato rechazó 8/28 defectuosas en nominal y 15/28 bajo luz oblicua. Todos sus escapes fueron muescas. Conservamos la 1.1 como opción para ensayar en el taller y la 1.0 como receta predeterminada. El histórico con generador G1 y semilla 1729 tuvo 7/28 y 8/28 escapes, 24/60 y 25/60 automáticas e IoU 0,00 en 28 máscaras por bloque. En nominal rechazó una defectuosa. [Original y limitaciones](ENSAYO.md)

## Recorridos ejecutados

Se instaló el paquete en un entorno limpio de Python 3.12.13, usando la caché local y las dependencias fijadas. Se ejecutaron Ruff, formato, pytest, demo, validación, entrenamiento, inferencia por carpeta y por manifiesto, evaluación de test y shift y consumidor. El consumidor recibió un evento del lote L1 y dos del lote L2, incluido un archivo inválido. Se recalcularon las matrices de los tres métodos directamente desde los cuatro CSV y se contrastaron todos los campos con JSONL y el HTML, además del resumen. Chromium abrió sin conexión el informe de la CLI y el informe extraído del ZIP. Se recorrieron 60 casos y seis filtros en cada uno, comprobando UUID, motivo, imágenes y decodificación.

Para repetir los experimentos desde la raíz con el entorno activo:

~~~powershell
python experiments/diagnose.py --out runs/desarrollo-nuevo
python experiments/compare.py --out runs/comparacion-nueva
~~~

Toda la evidencia cuantitativa es sintética. Se probó el adaptador MVTec con una estructura artificial. Siguen pendientes el benchmark oficial y la validación con piezas físicas.
