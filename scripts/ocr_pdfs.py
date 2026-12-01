"""OCR de los reportes escaneados de la Defensoría con PaddleOCR.

Lee cada PDF de insumos-clase2/pdfs-escaneados, convierte cada página en
imagen, la pasa por PaddleOCR y guarda el texto renglón por renglón en
    datos/ocr/<nombre-del-pdf>/pagina-NN.txt
y, para revisar la calidad después, las cajas y la confianza de cada
fragmento en
    datos/ocr/<nombre-del-pdf>/pagina-NN.json

Las páginas se reparten entre varios procesos (núcleos); cada proceso carga
su propio modelo una sola vez.

Uso (desde la carpeta del proyecto):
    .venv\\Scripts\\python.exe scripts\\ocr_pdfs.py                  # todos los PDF
    .venv\\Scripts\\python.exe scripts\\ocr_pdfs.py --pdf reporte-258-2025-08-escaneado.pdf
    .venv\\Scripts\\python.exe scripts\\ocr_pdfs.py --procesos 4 --dpi 200
"""
import argparse
import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "insumos-clase2" / "pdfs-escaneados"
SALIDA = RAIZ / "datos" / "ocr"
SEPARADOR = " | "  # entre fragmentos del mismo renglón (p. ej., celdas de un cuadro)

_ocr = None  # modelo de cada proceso


def _iniciar(hilos, onednn):
    """Se ejecuta una vez en cada proceso: carga PaddleOCR."""
    global _ocr
    from paddleocr import PaddleOCR

    _ocr = PaddleOCR(
        lang="es",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        cpu_threads=hilos,
        # oneDNN (MKL-DNN) aceleraría en CPU, pero falla en paddlepaddle 3.3
        # ("ConvertPirAttribute2RuntimeAttribute not support") y también en
        # 3.2.2: queda apagado salvo que se pida con --onednn.
        enable_mkldnn=onednn,
    )


def _agrupar_renglones(textos, cajas, confianzas):
    """Junta en un renglón los fragmentos cuya altura se superpone.

    PaddleOCR devuelve fragmentos sueltos (en un cuadro, cada celda es uno).
    Se ordenan de arriba abajo; un fragmento pasa a un renglón nuevo cuando su
    centro vertical se aleja del renglón actual más de media altura típica.
    Dentro de cada renglón se ordenan de izquierda a derecha.
    """
    frags = [
        {"texto": t, "x": float(c[0]), "y": (float(c[1]) + float(c[3])) / 2,
         "alto": float(c[3]) - float(c[1]), "caja": [float(v) for v in c],
         "confianza": float(s)}
        for t, c, s in zip(textos, cajas, confianzas)
        if t.strip()
    ]
    if not frags:
        return []
    tolerancia = 0.5 * statistics.median(f["alto"] for f in frags)
    frags.sort(key=lambda f: f["y"])
    renglones, actual = [], [frags[0]]
    for f in frags[1:]:
        y_actual = statistics.mean(g["y"] for g in actual)
        if abs(f["y"] - y_actual) <= tolerancia:
            actual.append(f)
        else:
            renglones.append(actual)
            actual = [f]
    renglones.append(actual)
    return [sorted(r, key=lambda f: f["x"]) for r in renglones]


def procesar_pagina(pdf, indice, dpi):
    """OCR de una página; devuelve (pdf, número de página, renglones, segundos)."""
    import numpy as np
    import pypdfium2 as pdfium

    t = time.time()
    doc = pdfium.PdfDocument(str(pdf))
    imagen = doc[indice].render(scale=dpi / 72).to_pil().convert("RGB")
    doc.close()
    bgr = np.ascontiguousarray(np.array(imagen)[:, :, ::-1])  # PaddleOCR espera BGR

    res = _ocr.predict(bgr)[0]
    renglones = _agrupar_renglones(res["rec_texts"], res["rec_boxes"], res["rec_scores"])
    return str(pdf), indice + 1, renglones, time.time() - t


def guardar(pdf, pagina, renglones):
    carpeta = SALIDA / Path(pdf).stem
    carpeta.mkdir(parents=True, exist_ok=True)
    base = carpeta / f"pagina-{pagina:02d}"
    lineas = [SEPARADOR.join(f["texto"] for f in r) for r in renglones]
    base.with_suffix(".txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    detalle = [
        {"renglon": i + 1, "texto": linea,
         "fragmentos": [{k: f[k] for k in ("texto", "caja", "confianza")} for f in r]}
        for i, (linea, r) in enumerate(zip(lineas, renglones))
    ]
    base.with_suffix(".json").write_text(
        json.dumps(detalle, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    import pypdfium2 as pdfium

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pdf", nargs="*", help="nombres de PDF dentro de pdfs-escaneados (por defecto, todos)")
    p.add_argument("--procesos", type=int, default=4, help="procesos en paralelo (por defecto 4)")
    p.add_argument("--onednn", action="store_true", help="activa la aceleración oneDNN (falla en paddlepaddle 3.3)")
    p.add_argument("--dpi", type=int, default=200, help="resolución al convertir la página (por defecto 200)")
    a = p.parse_args()

    pdfs = [ENTRADA / n for n in a.pdf] if a.pdf else sorted(ENTRADA.glob("*.pdf"))
    tareas = []
    for pdf in pdfs:
        doc = pdfium.PdfDocument(str(pdf))
        tareas += [(pdf, i) for i in range(len(doc))]
        doc.close()

    nucleos = os.cpu_count() or 4
    procesos = max(1, min(a.procesos, len(tareas)))
    hilos = max(1, nucleos // procesos)
    print(f"{len(pdfs)} PDF, {len(tareas)} páginas; {procesos} procesos x {hilos} hilos ({nucleos} núcleos lógicos)")

    t0 = time.time()
    with ProcessPoolExecutor(procesos, initializer=_iniciar, initargs=(hilos, a.onednn)) as ex:
        futuros = [ex.submit(procesar_pagina, pdf, i, a.dpi) for pdf, i in tareas]
        for fut in as_completed(futuros):
            pdf, pagina, renglones, seg = fut.result()
            guardar(pdf, pagina, renglones)
            print(f"  {Path(pdf).stem} p.{pagina:02d}: {len(renglones):3d} renglones ({seg:.1f} s)")
    print(f"Listo en {time.time() - t0:.0f} s. Resultados en {SALIDA}")


if __name__ == "__main__":
    main()
