# Ensayo preregistrado

El desarrollo utiliza G2.0 y semilla 41017. La prueba de publicación se reserva con semilla 73129, identidades propias y dos vistas por pieza. Se conserva el histórico G1 y semilla 1729. La comparación empareja imágenes, anotaciones y particiones de G2. Se congelan ambos modelos antes de evaluar test o shift.

Se compara la receta 1.0 de parches de 8 px con la 1.1, que añade el contraste de cierre morfológico de 11 px dentro de la pieza erosionada. Se conserva la puerta de foco. El tamaño del cierre cubre el grosor de las marcas del generador. La ganancia iguala las medianas de máximos de ambas señales sobre train conforme. Se usa el máximo espacial de las dos señales y se calibran los umbrales con cal conforme. La máscara utiliza el mismo umbral de rechazo que la decisión por imagen. Las máscaras de prueba sólo intervienen en el cálculo de IoU.

Los resultados principales son escapes, falsos rechazos, revisiones, cobertura e IoU por captura. La decisión de adopción depende del coste de revisión y de los resultados en ambos bloques. Se conservan ambos métodos para repetir la comparación.
