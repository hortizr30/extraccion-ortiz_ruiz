"""Transcribe con Whisper (faster-whisper, GPU) los audios de audio/.

Por cada audio escribe en datos/transcripciones/:
    <audio>.json   segmentos con inicio, fin, texto, probabilidad de que no
                   haya voz y confianza media; más los tramos sin voz
    <audio>.txt    la transcripción legible, con el minuto:segundo de cada
                   segmento y los tramos sin voz marcados [sin voz: ...]

Por defecto NO se usa el filtro de actividad de voz (VAD): en una prueba con
radios musicales el filtro trató el canto como "no voz" y descartó los 5
minutos completos, incluida la locución. Sin filtro, Whisper transcribe
también las letras de las canciones y a veces inventa frases sobre la música
(p. ej. "¡Suscríbete al canal!"); por eso cada segmento guarda su
probabilidad de "sin voz" y la clasificación (locución, música, publicidad,
ruido) se hace después, leyendo la transcripción. Con --vad se activa el
filtro (útil para audio hablado, como noticieros).

Uso (desde la carpeta del proyecto):
    .venv\\Scripts\\python.exe scripts\\transcribir_audios.py
    .venv\\Scripts\\python.exe scripts\\transcribir_audios.py --modelo small
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

# DLL de CUDA instaladas por pip (nvidia-cublas): en Windows hay que registrarlas.
_bin = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia" / "cublas" / "bin"
if _bin.is_dir():
    os.add_dll_directory(str(_bin))
    os.environ["PATH"] = str(_bin) + os.pathsep + os.environ["PATH"]

import ctranslate2  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
AUDIO = RAIZ / "audio"
SALIDA = RAIZ / "datos" / "transcripciones"
EXT = {".mp3", ".aac", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".mka", ".webm"}


def cargar_audio(ruta, tasa=16000):
    """Lee el audio como mono a 16 kHz (lo que espera Whisper).

    Se hace aquí con PyAV porque el lector interno de faster-whisper 1.2.1 usa
    un parámetro (metadata_errors) que PyAV 19 ya no acepta."""
    import av
    import numpy as np

    trozos = []
    with av.open(str(ruta)) as c:
        rs = av.AudioResampler(format="s16", layout="mono", rate=tasa)
        for frame in c.decode(audio=0):
            for f in rs.resample(frame):
                trozos.append(f.to_ndarray().reshape(-1))
        for f in rs.resample(None):
            trozos.append(f.to_ndarray().reshape(-1))
    return np.concatenate(trozos).astype(np.float32) / 32768.0


def mmss(s):
    return f"{int(s // 60):02d}:{int(s % 60):02d}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modelo", default="large-v3-turbo",
                   help="modelo de Whisper (por defecto large-v3-turbo; 'small' es más rápido y menos preciso)")
    p.add_argument("--vad", action="store_true", help="activa el filtro de actividad de voz")
    p.add_argument("--rehacer", action="store_true", help="vuelve a transcribir audios ya transcritos")
    a = p.parse_args()

    gpu = ctranslate2.get_cuda_device_count() > 0
    modelo = WhisperModel(a.modelo, device="cuda" if gpu else "cpu", compute_type="float16" if gpu else "int8")
    print(f"Modelo {a.modelo} en {'GPU' if gpu else 'CPU'}")
    SALIDA.mkdir(parents=True, exist_ok=True)

    for audio in sorted(f for f in AUDIO.iterdir() if f.suffix.lower() in EXT):
        destino = SALIDA / audio.stem
        if destino.with_suffix(".json").exists() and not a.rehacer:
            print(f"  ya existe: {audio.name}")
            continue
        t = time.time()
        segmentos, info = modelo.transcribe(
            cargar_audio(audio), language="es", beam_size=5, vad_filter=a.vad,
            vad_parameters={"min_silence_duration_ms": 1000} if a.vad else None,
            condition_on_previous_text=False,  # evita que un error se repita en cadena
        )
        segs = [{"inicio": round(s.start, 1), "fin": round(s.end, 1), "texto": s.text.strip(),
                 "prob_sin_voz": round(s.no_speech_prob, 3), "confianza_media": round(s.avg_logprob, 3)}
                for s in segmentos]

        # Tramos sin voz: huecos de 5 s o más entre segmentos (incluye inicio y final)
        sin_voz, previo = [], 0.0
        for s in segs + [{"inicio": info.duration, "fin": info.duration}]:
            if s["inicio"] - previo >= 5:
                sin_voz.append({"inicio": round(previo, 1), "fin": round(s["inicio"], 1)})
            previo = max(previo, s["fin"])

        destino.with_suffix(".json").write_text(json.dumps(
            {"audio": audio.name, "modelo": a.modelo, "duracion": round(info.duration, 1),
             "segmentos": segs, "sin_voz": sin_voz}, ensure_ascii=False, indent=1), encoding="utf-8")

        eventos = [(s["inicio"], f"[{mmss(s['inicio'])}] {s['texto']}") for s in segs]
        eventos += [(v["inicio"], f"[{mmss(v['inicio'])}] [sin voz: {mmss(v['inicio'])}-{mmss(v['fin'])}]")
                    for v in sin_voz]
        destino.with_suffix(".txt").write_text("\n".join(e for _, e in sorted(eventos)) + "\n", encoding="utf-8")
        voz = sum(s["fin"] - s["inicio"] for s in segs)
        print(f"  {audio.name}: {info.duration:.0f} s de audio, {voz:.0f} s con voz, "
              f"{len(segs)} segmentos, {len(sin_voz)} tramos sin voz ({time.time() - t:.0f} s)")


if __name__ == "__main__":
    main()
