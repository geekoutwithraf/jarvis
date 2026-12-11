"""Speech to text: mlx-whisper on Apple Silicon, faster-whisper on Windows. Same Whisper models either way.

transcribe() returns {"text": str, "segments": [{"avg_logprob": float}, ...]} on both, which is all
jarvis.py uses (the text, and the confidence that decides whether the fast model was sure).
"""
from __future__ import annotations

import threading

import numpy as np

import plat

_models: dict = {}
_load = threading.Lock()


def _mlx(audio: np.ndarray, model: str, prompt: str | None) -> dict:
    import mlx_whisper
    try:
        import mlx.core as mx
        (mx.set_cache_limit if hasattr(mx, "set_cache_limit") else mx.metal.set_cache_limit)(256 * 2**20)
    except Exception:
        pass
    kw = {"initial_prompt": prompt} if prompt else {}
    return mlx_whisper.transcribe(audio, path_or_hf_repo=model, language="en",
                                  condition_on_previous_text=False, **kw)


_gpu_ok: bool | None = None   # None = not checked yet; False after a GPU failure (missing CUDA/cuDNN DLLs)


def _gpu() -> bool:
    global _gpu_ok
    if _gpu_ok is None:
        try:
            import ctranslate2
            _gpu_ok = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            _gpu_ok = False
    return _gpu_ok


def resolve(model: str) -> str:
    """"auto" (Windows) = the big turbo model with an Nvidia GPU, the small English one on CPU."""
    if model == "auto":
        return "large-v3-turbo" if _gpu() else "small.en"
    return model


def _run(audio: np.ndarray, model: str, prompt: str | None) -> dict:
    from faster_whisper import WhisperModel
    name, gpu = resolve(model), _gpu()
    with _load:
        if name not in _models:
            _models[name] = WhisperModel(name, device="cuda" if gpu else "cpu",
                                         compute_type="float16" if gpu else "int8")
        m = _models[name]
    segs, _info = m.transcribe(audio.astype(np.float32), language="en", initial_prompt=prompt or None,
                               condition_on_previous_text=False, beam_size=5 if gpu else 1,
                               vad_filter=False)
    segs = list(segs)
    return {"text": "".join(s.text for s in segs),
            "segments": [{"avg_logprob": s.avg_logprob} for s in segs]}


def _faster(audio: np.ndarray, model: str, prompt: str | None) -> dict:
    global _gpu_ok
    try:
        return _run(audio, model, prompt)
    except Exception as e:
        if not _gpu():
            raise
        # An Nvidia card without NVIDIA's CUDA 12 / cuDNN 9 libraries fails here: use the processor from now on.
        print(f"GPU speech to text failed ({e}); using the CPU instead.", flush=True)
        with _load:
            _gpu_ok = False
            _models.clear()
        return _run(audio, model, prompt)


def transcribe(audio: np.ndarray, model: str, prompt: str | None = None) -> dict:
    return _mlx(audio, model, prompt) if plat.IS_MAC else _faster(audio, model, prompt)


def free_memory() -> None:
    """MLX keeps a big GPU buffer cache after each run; hand it back so Ollama isn't starved (Mac only)."""
    if not plat.IS_MAC:
        return
    try:
        import mlx.core as mx
        (mx.clear_cache if hasattr(mx, "clear_cache") else mx.metal.clear_cache)()
    except Exception:
        pass
