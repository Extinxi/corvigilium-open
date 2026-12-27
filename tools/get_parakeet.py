"""Download Parakeet v2, which only knows English, (int8 ONNX) into models/ and check that it loads."""
import os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
import onnx_asr
t = time.perf_counter()
onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", quantization="int8")
print(f"ready in {time.perf_counter() - t:.1f}s")
