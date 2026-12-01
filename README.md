# Extracción de datos: conflictos sociales y radios locales del Perú

Ejercicio de la clase 2. A partir de fuentes que **no vienen como datos** —reportes
escaneados de la Defensoría del Pueblo y la señal en vivo de radios locales— se
construyen tablas verificables y un informe breve. Sirve de base para una pregunta más
amplia: en los departamentos mineros del Perú, ¿la renta minera reduce la conflictividad
social o solo cambia aquello por lo que se protesta?

## Qué se hizo

1. **OCR de los reportes escaneados.** Los 10 reportes (50 páginas) se leyeron con
   PaddleOCR y se guardó el texto de cada página renglón por renglón, con la posición y
   la confianza de cada fragmento (confianza media 0,994).
2. **Cuadros a CSV.** Se identificaron los cuadros de cada reporte por su título (la
   numeración cambia entre meses) y se armó un CSV por cada uno de los seis cuadros que
   aparecen en los diez meses, con una columna `mes`.
3. **Revisión.** Mes por mes se comprobó que las filas sumen el TOTAL de cada cuadro, que
   estén todas las categorías y que los nombres se escriban igual. Las inconsistencias que
   vienen del propio reporte se dejaron como las publica la Defensoría y se listan en el
   informe.
4. **Radios.** Se eligieron dos radios de Apurímac que respondieron en la prueba del
   30/11/2026, se grabaron cinco minutos de ambas a la vez, se transcribieron con Whisper
   y cada tramo se clasificó (noticia, anuncio, música, publicidad o ruido) leyendo la
   transcripción. En esos cinco minutos no hubo noticias ni anuncios: fue casi todo música.
5. **Informe.** Dos páginas en Word con la pregunta, las fuentes, una tabla de la
   Defensoría, una de las radios, un hallazgo y las limitaciones.

**Hallazgo principal:** el número de conflictos se mantuvo estable (190–204 al mes), pero
los conflictos mineros pasaron de 60–62 % a 63–66 % de los socioambientales, mientras los
de hidrocarburos bajaron de 30 a 16 casos.

## De dónde vienen los datos

| Fuente | Qué es | Dónde está |
|---|---|---|
| Defensoría del Pueblo, Reportes Mensuales de Conflictos Sociales N.° 258–269 (ago 2025 – jul 2026; faltan 261 y 263) | 5 páginas de cada reporte, escaneadas como imagen | `insumos-clase2/pdfs-escaneados/` (no se suben a GitHub; ver abajo) |
| Catálogo de radios del proyecto [Tremor](https://github.com/nicosil02/tremor), de Nicolás Silva Andújar (licencia MIT) | 348 radios del Perú con la dirección de su señal en vivo | `insumos-clase2/radios.csv` |
| Grabación propia, 30/11/2026, 21:14 h | 5 minutos de Radio Super Stereo (Andahuaylas) y Radio Phallcha (Challhuahuacho, Cotabambas) | `audio/` (no se sube a GitHub) |

Los reportes originales están en
<https://www.defensoria.gob.pe/categorias_de_documentos/reportes/>.

## Estructura

```
insumos-clase2/      datos de partida (LEEME.md, radios.csv; PDFs fuera de git)
scripts/
  probar_entorno.py      prueba que PaddleOCR y Whisper cargan
  ocr_pdfs.py            OCR de los PDFs  -> datos/ocr/
  cuadros_csv.py         cuadros -> datos/cuadro_*.csv (y verifica sumas)
  grabar_radios.py       graba radios a la vez -> audio/
  transcribir_audios.py  Whisper -> datos/transcripciones/
  generar_informe.py     CSV -> informe/informe.docx
datos/
  ocr/                   texto de cada página (.txt) y fragmentos con confianza (.json)
  cuadro_*.csv           seis cuadros de la Defensoría, columna "mes"
  transcripciones/       transcripción de cada audio, con minuto:segundo
  radios.csv             un tramo por fila: radio, provincia, minuto, tipo, tema, lugar, cita
informe/informe.docx     informe de dos páginas
```

## Cómo repetirlo

Probado en Windows 11 con Python 3.12 y una GPU NVIDIA (Whisper usa la GPU si existe; si
no, la CPU). Desde la carpeta del proyecto, en PowerShell:

```powershell
# 1. Entorno
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\probar_entorno.py

# 2. Defensoría: poner los PDFs en insumos-clase2\pdfs-escaneados\ y luego
.venv\Scripts\python.exe scripts\ocr_pdfs.py          # ~40 min en CPU (4 procesos)
.venv\Scripts\python.exe scripts\cuadros_csv.py       # CSV y verificación de sumas

# 3. Radios
.venv\Scripts\python.exe scripts\grabar_radios.py     # 5 minutos (--segundos para cambiarlo)
.venv\Scripts\python.exe scripts\transcribir_audios.py

# 4. Informe
.venv\Scripts\python.exe scripts\generar_informe.py
```

La clasificación de los tramos de radio (`datos/radios.csv`) se hizo leyendo las
transcripciones; no la genera un programa. Una nueva grabación da otro audio, así que ese
paso hay que rehacerlo a mano.

**Problemas conocidos del entorno**, ya resueltos en el código y en `requirements.txt`:

- `paddlepaddle` 3.3 falla con la aceleración oneDNN: el OCR corre sin ella (opción
  `--onednn` para activarla si una versión futura funciona).
- El Control inteligente de aplicaciones de Windows bloqueó `pandas` 3.1 y `lxml`: se usa
  `pandas` 2.3 y el informe se escribe sin `python-docx`.
- Si Paddle y Whisper se cargan en el mismo programa, Whisper debe importarse primero.
- `faster-whisper` 1.2.1 no funciona con PyAV 19 al leer archivos: el audio se lee con
  PyAV dentro de `transcribir_audios.py`.
- El filtro de voz (VAD) de Whisper descarta el canto y la locución sobre música: está
  apagado por defecto (`--vad` para activarlo en audio solo hablado).

## Qué no está en el repositorio

Los PDFs, los audios y el entorno `.venv` están en `.gitignore` por su tamaño. Los PDFs se
descargan del portal de la Defensoría; los audios son una grabación de un momento puntual
y no se pueden volver a obtener iguales.
