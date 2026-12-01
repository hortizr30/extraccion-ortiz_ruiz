"""Graba al mismo tiempo varias radios del catálogo insumos-clase2/radios.csv.

Cada radio se graba en su propio hilo durante el mismo lapso (5 minutos por
defecto) y se guarda en audio/ con el formato original del stream (no se
recodifica). Si la conexión se corta, se reintenta hasta completar el tiempo.
Al final se mide la duración real de cada archivo y se informa cuáles
grabaron y cuáles no.

- Streams Icecast/Shoutcast (la mayoría): se descargan los bytes tal cual.
- Streams HLS (.m3u8): se leen con PyAV (incluido en el entorno) y se
  re-empaquetan sin recodificar.

Uso (desde la carpeta del proyecto):
    .venv\\Scripts\\python.exe scripts\\grabar_radios.py
    .venv\\Scripts\\python.exe scripts\\grabar_radios.py --segundos 60
"""
import argparse
import csv
import re
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import av
import requests

RAIZ = Path(__file__).resolve().parent.parent
CATALOGO = RAIZ / "insumos-clase2" / "radios.csv"
SALIDA = RAIZ / "audio"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"

# Dos radios de Apurímac que respondieron el 30/11 (respondio_30nov = si) y
# que grabaron bien en una prueba de 20 s. Se identifican por nombre y URL,
# porque una misma radio puede figurar con dos URL en el catálogo.
SELECCION = [
    ("Radio Phallcha Challhuahuacho", "https://stream.zeno.fm/wh85xmwlgimvv"),  # Cotabambas (zona de Las Bambas)
    ("Radio Super Stereo", "https://stream.zeno.fm/g6nexaf92d0uv"),             # Andahuaylas
]

EXTENSIONES = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/aac": ".aac", "audio/aacp": ".aac",
               "audio/x-aac": ".aac", "application/ogg": ".ogg", "audio/ogg": ".ogg"}


def nombre_archivo(radio, provincia):
    base = unicodedata.normalize("NFKD", f"{provincia}-{radio}").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def grabar_icecast(url, destino_sin_ext, segundos, estado):
    fin = time.time() + segundos
    archivo = None
    while time.time() < fin:
        try:
            with requests.get(url, stream=True, timeout=(10, 20), headers={"User-Agent": UA}) as r:
                r.raise_for_status()
                tipo = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                if not tipo.startswith(("audio", "application/ogg")):
                    raise ValueError(f"no es audio (Content-Type: {tipo or 'vacío'})")
                if archivo is None:
                    archivo = destino_sin_ext.with_suffix(EXTENSIONES.get(tipo, ".mp3"))
                    estado["archivo"] = archivo
                with archivo.open("ab") as fh:
                    for bloque in r.iter_content(16384):
                        fh.write(bloque)
                        estado["bytes"] += len(bloque)
                        if time.time() >= fin:
                            return
        except Exception as e:  # se anota y se reintenta mientras quede tiempo
            estado["errores"].append(f"{type(e).__name__}: {e}"[:150])
            time.sleep(3)


def grabar_hls(url, destino_sin_ext, segundos, estado):
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            entrada = av.open(url, options={"user_agent": UA}, timeout=20)
            audio = entrada.streams.audio[0]
            codec = audio.codec_context.name
            formato, ext = {"aac": ("adts", ".aac"), "mp3": ("mp3", ".mp3")}.get(codec, ("matroska", ".mka"))
            archivo = destino_sin_ext.with_suffix(ext)
            estado["archivo"] = archivo
            # Si hubo un corte, se agrega a lo ya grabado (adts y mp3 admiten concatenar)
            salida = av.open(str(archivo), "a" if archivo.exists() and formato != "matroska" else "w", format=formato)
            pista = salida.add_stream_from_template(audio)
            for paquete in entrada.demux(audio):
                if paquete.dts is None:
                    continue
                paquete.stream = pista
                salida.mux(paquete)
                estado["bytes"] += paquete.size
                if time.time() >= fin:
                    break
            salida.close()
            entrada.close()
        except Exception as e:
            estado["errores"].append(f"{type(e).__name__}: {e}"[:150])
            time.sleep(3)


def duracion_real(archivo):
    """Segundos de audio que se pueden decodificar del archivo."""
    try:
        with av.open(str(archivo)) as c:
            s = c.streams.audio[0]
            total = 0.0
            for frame in c.decode(s):
                total += frame.samples / frame.sample_rate
            return total
    except Exception:
        return 0.0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--segundos", type=int, default=300, help="duración de la grabación (por defecto 300 = 5 min)")
    a = p.parse_args()

    catalogo = {(f["medio"], f["stream"]): f for f in csv.DictReader(CATALOGO.open(encoding="utf-8"))}
    marca = datetime.now().strftime("%Y%m%d-%H%M")
    SALIDA.mkdir(exist_ok=True)

    hilos, estados = [], []
    for radio, url in SELECCION:
        fila = catalogo[(radio, url)]
        assert fila["respondio_30nov"] == "si", radio
        destino = SALIDA / f"{marca}_{nombre_archivo(radio, fila['provincia'])}"
        estado = {"radio": radio, "provincia": fila["provincia"], "archivo": None, "bytes": 0, "errores": []}
        funcion = grabar_hls if url.split("?")[0].endswith(".m3u8") else grabar_icecast
        hilos.append(threading.Thread(target=funcion, args=(url, destino, a.segundos, estado), daemon=True))
        estados.append(estado)

    print(f"Grabando {len(hilos)} radios a la vez durante {a.segundos} s...")
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(a.segundos + 60)

    print(f"\n{'Radio':42s} {'Provincia':12s} {'Audio':>7s} {'MB':>6s}  Resultado")
    for e in estados:
        seg = duracion_real(e["archivo"]) if e["archivo"] and e["archivo"].exists() else 0.0
        ok = seg >= 0.9 * a.segundos
        res = "grabó" if ok else ("grabó en parte" if seg > 0 else "no grabó")
        if e["errores"]:
            res += f" ({len(e['errores'])} cortes/errores; último: {e['errores'][-1]})"
        print(f"{e['radio'][:42]:42s} {e['provincia']:12s} {seg:6.0f}s {e['bytes']/1e6:6.1f}  {res}")
        if e["archivo"]:
            print(f"{'':56s}-> {e['archivo'].name}")


if __name__ == "__main__":
    main()
