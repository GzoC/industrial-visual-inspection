# industrial-visual-inspection

¿Pasó la tuerca, qué vio la cámara y cuántos defectos se escaparon? Esta estación local inspecciona una pieza metálica por disparo cenital. Mide el contorno, el agujero y la posición, y compara la apariencia de la cara visible con piezas conformes. Entrega una decisión explicada, tres vistas y un evento de calidad por captura.

![Informe real de la demo sintética. Una muesca reduce la solidez del contorno y dispara el rechazo.](docs/evidence/informe.png)

**Arranque.** Con Python 3.11–3.13, instala el proyecto en un entorno virtual y ejecuta `ivi demo --out runs/demo`. La orden genera las imágenes, entrena, congela el modelo e inspecciona dos bloques independientes en CPU. Abre `runs/demo/test/report.html`. También puedes descargar los dos informes ya generados, extraer la carpeta completa y abrir `test/report.html` o `shift/report.html`. [Informes, eventos y fotografías sintéticas · ZIP de 3,4 MiB](docs/evidence/demo-sintetica.zip)

**Resultado principal.** Ensayo sintético nominal con semilla 1729. Cada fila cuenta capturas. Hay dos vistas por identidad y 60 disparos en total.

| Referencia | ACEPTADA | RECHAZADA | REVISAR | CAPTURA_INVALIDA | Total |
|---|---:|---:|---:|---:|---:|
| Tuerca conforme | 14 | 0 | 12 | 4 | 30 |
| Tuerca defectuosa | 7 | 1 | 20 | 0 | 28 |
| Soporte vacío | 0 | 2 | 0 | 0 | 2 |

Escaparon **7/28** capturas defectuosas. El falso rechazo fue **0/30** y la cobertura automática **24/60**. En el bloque con luz oblicua escaparon **8/28**. La localización por umbral obtuvo IoU media **0,00** en 28 máscaras nominales. Las cifras permiten valorar el coste de revisión antes de plantear un ensayo físico. [Balance completo, errores y latencias](docs/ENSAYO.md)

## Probar con mis piezas

Desde un clon nuevo, usa uno de estos bloques. Requieren Git y `uv`. La instalación necesita acceso a los paquetes o una caché local. La inspección y los informes funcionan sin conexión.

**Windows PowerShell**

~~~powershell
git clone https://github.com/GzoC/industrial-visual-inspection.git
cd industrial-visual-inspection
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe .
$env:Path = (Resolve-Path .venv/Scripts).Path + ";" + $env:Path
ivi demo --out runs/demo
Start-Process .\runs\demo\test\report.html
~~~

**Linux**

~~~bash
git clone https://github.com/GzoC/industrial-visual-inspection.git
cd industrial-visual-inspection
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python .
export PATH="$PWD/.venv/bin:$PATH"
ivi demo --out runs/demo
xdg-open runs/demo/test/report.html
~~~

Con el entorno en el `PATH`, los siguientes comandos son iguales en ambos sistemas. Coloca las fotos buenas en `data/conformes/` y las nuevas en `data/entrada/`. Usa una sola referencia, un fondo mate más oscuro que la pieza y una carpeta nueva para cada salida. En una carpeta sin manifiesto, usa una fotografía por pieza física.

~~~console
ivi validate-data --good data/conformes
ivi train --good data/conformes --out runs/modelo-taller
ivi inspect --input data/entrada --model runs/modelo-taller --out runs/lote-001
~~~

Para medir escapes y falsos rechazos, un inspector registra su criterio en `data/lote.csv`. Las rutas son relativas al CSV. Una captura puede quedar sin etiqueta durante `inspect`. En `evaluate` cada fila requiere referencia humana.

~~~csv
path,label,piece,lot,session,defect,condition
entrada/foto_123.png,conforme,P123,L07,S04,,nominal
entrada/foto_124.png,defectuosa,P124,L07,S04,muesca,nominal
~~~

~~~console
ivi validate-data --manifest data/lote.csv
ivi evaluate --manifest data/lote.csv --model runs/modelo-taller --out runs/evaluacion-001
python examples/count_events.py runs/evaluacion-001/events.jsonl
~~~

Para cambiar la ROI, el fondo o el encuadre, copia `src/inspection/nut.json`, cambia `id` y `version`, y pasa la copia a `train --recipe`. Si hay varias vistas de una pieza, usa el manifiesto de entrenamiento con `piece`. Puedes reservar lotes o sesiones enteras con `--group-by lot` o `--group-by session`. [Montaje, etiquetado y particiones](docs/DATOS.md)

## Del disparo al histórico de calidad

~~~text
Foto → ROI y calidad de captura → presencia y posición
                                     ├─ contorno, agujero y solidez ─┐
                                     └─ apariencia por parches ─────┤
                                                                    ↓
                                    regla de decisión → CSV + JSONL + informe
~~~

Cada caso conserva el motivo, los valores medidos, los umbrales y la huella del modelo. En el informe, usa **Escapes** para ver las defectuosas aceptadas y **Falsos rechazos** para las conformes rechazadas. El consumidor de ejemplo agrupa por lote y lista las piezas que requieren revisión o nueva captura. [Contrato de inspección y esquema del evento](docs/CONTRATO.md)

## Evidencia disponible

| Ruta | Ejecución y alcance |
|---|---|
| Demo sintética | 220 capturas. Entrenamiento y calibración sólo con conformes. Dos ensayos separados de 60 capturas y comparación de los tres métodos. |
| Fotografías propias | Flujo completo de CLI probado con archivos de nombres arbitrarios y un lote mixto con JPEG dañado. Se usaron imágenes generadas para verificar el procedimiento. Ensayo con piezas físicas pendiente. |
| MVTec AD `metal_nut` | Importación, partición, entrenamiento, evaluación y lectura de máscaras probados con una réplica mínima creada para los tests. Benchmark oficial pendiente de datos locales. [Cómo ejecutarlo y atribución](docs/DATOS.md#mvtec-ad-metal_nut) |

Para verificar el proyecto, instala `requirements-dev.txt` además del paquete y ejecuta `ruff check .` y `python -m pytest -q`. La CI instala el paquete y ejecuta también los comandos públicos en Ubuntu y Windows. [GitHub Actions](https://github.com/GzoC/industrial-visual-inspection/actions/workflows/ci.yml)

**English summary.** An offline, CPU-based inspection station for a single metal nut under a fixed overhead camera. It combines explainable contour measurements with a normal-only patch model. Each trigger produces a quality event, evidence images and an auditable decision. The synthetic holdout exposed seven escapes in 28 defective captures. Physical validation and the official MVTec benchmark remain open.
