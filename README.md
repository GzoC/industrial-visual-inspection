# industrial-visual-inspection

¿Pasó la tuerca, qué vio la cámara y cuántos defectos se escaparon? Esta estación local inspecciona una pieza metálica por disparo cenital. Mide el contorno, el agujero y la posición, y compara la apariencia de la cara visible con piezas conformes. Entrega una decisión explicada, tres vistas y un evento de calidad por captura.

![Informe del ensayo sintético G2 con la receta de superficie 1.1](docs/evidence/informe-g2.png)

**Arranque.** Con Python 3.11–3.13, instala el proyecto en un entorno virtual y ejecuta `ivi demo --out runs/demo`. La receta predeterminada 1.0 utiliza geometría y parches. Para reproducir el candidato usa `ivi demo --seed 73129 --recipe experiments/nut-surface.json --out runs/demo-superficie`. Abre `test/report.html` dentro de la salida. El ZIP contiene los cuatro informes comparables y sus registros. [Descargar el ensayo G2](docs/evidence/ensayo-g2.zip)

**Ensayo sintético independiente.** G2.0, semilla 73129 y dos vistas por pieza. Las dos recetas se congelaron antes de evaluar las mismas capturas. La 1.1 añade contraste local en el interior de la tuerca.

| Condición y receta | Defectuosas aceptadas | Conformes rechazadas | Revisión | Automáticas | IoU media |
|---|---:|---:|---:|---:|---:|
| Nominal · 1.0 | 12/28 | 0/30 | 23/60 | 33/60 | 0,000 (28 máscaras) |
| Nominal · 1.1 | 6/28 | 0/30 | 23/60 | 33/60 | 0,190 (28 máscaras) |
| Luz oblicua · 1.0 | 9/28 | 0/30 | 29/60 | 25/60 | 0,000 (28 máscaras) |
| Luz oblicua · 1.1 | 4/28 | 0/30 | 22/60 | 32/60 | 0,386 (28 máscaras) |

El histórico G1 con semilla 1729 permanece disponible. Sus escapes fueron 7/28 y 8/28. G2 genera una población distinta y mantiene el daño físico entre vistas. [Auditoría y comparación nueva](docs/AUDITORIA.md) · [Ensayo histórico](docs/ENSAYO.md)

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

Para registrar pieza y lote antes del dictamen, guarda este manifiesto como `data/produccion.csv`. Cada fila representa un disparo, incluso si dos filas apuntan a los mismos píxeles. Las rutas son relativas al CSV.

~~~csv
path,piece,lot,session,captured_at
entrada/foto_123.png,P123,L07,S04,2026-04-01T10:15:00-03:00
entrada/foto_124.png,P124,L08,S04,2026-04-01T10:15:03-03:00
~~~

~~~powershell
ivi inspect --manifest data/produccion.csv --model runs/modelo-taller --out runs/produccion-001
python examples/count_events.py runs/produccion-001/events.jsonl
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

**English summary.** An offline, CPU-based inspection station for a single metal nut under a fixed overhead camera. It combines explainable contour measurements with a normal-only patch model. Each trigger produces a quality event, evidence images and an auditable decision. On the paired G2 nominal holdout the candidate reduced escapes from 12/28 to 6/28 with 23/60 reviews for both methods. Physical validation and the official MVTec benchmark remain open.
