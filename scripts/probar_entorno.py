"""Prueba que PaddleOCR y faster-whisper cargan en el entorno .venv.

Uso (desde la carpeta del proyecto):
    .venv\\Scripts\\python.exe scripts\\probar_entorno.py
"""
import os
import sys
import time
from pathlib import Path

# En Windows, las DLL de CUDA instaladas por pip (nvidia-cublas, nvidia-cudnn)
# no se encuentran solas: hay que registrar sus carpetas antes de cargar Whisper.
nvidia = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
for sub in ("cublas", "cudnn"):
    bin_dir = nvidia / sub / "bin"
    if bin_dir.is_dir():
        os.add_dll_directory(str(bin_dir))
        os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]

import numpy as np

# Importante: cargar faster-whisper (ctranslate2) ANTES que Paddle. Si Paddle
# se carga primero, sus DLL internas chocan con las de ctranslate2 y Whisper
# falla con "WinError 127". En scripts separados no hay problema.
import ctranslate2
from faster_whisper import WhisperModel

# --- PaddleOCR ---
t = time.time()
from paddleocr import PaddleOCR
import paddle

ocr = PaddleOCR(
    lang="es",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
)
print(f"PaddleOCR cargó (paddle {paddle.__version__}, dispositivo {paddle.device.get_device()}) "
      f"en {time.time() - t:.1f} s")

# --- faster-whisper ---
t = time.time()
if ctranslate2.get_cuda_device_count() > 0:
    device, compute = "cuda", "float16"
else:
    device, compute = "cpu", "int8"
modelo = WhisperModel("small", device=device, compute_type=compute)
silencio = np.zeros(16000, dtype=np.float32)  # 1 segundo de audio vacío
segmentos, info = modelo.transcribe(silencio, language="es")
list(segmentos)
print(f"faster-whisper cargó (modelo small, {device}/{compute}) en {time.time() - t:.1f} s")
