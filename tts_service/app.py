"""Qwen3-TTS 独立配音服务（宿主 GPU，端口 8099）。

启动：
  D:\\AI\\qwen3-tts-env\\Scripts\\python.exe -m uvicorn app:app --host 0.0.0.0 --port 8099
"""
from __future__ import annotations

import io
import os
import threading
from typing import Any

import soundfile as sf
import torch
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

MODEL_PATH = os.environ.get("TTS_MODEL", r"D:\AI\models\Qwen3-TTS-12Hz-0.6B-CustomVoice")
TOKENIZER_PATH = os.environ.get("TTS_TOKENIZER", r"D:\AI\models\Qwen3-TTS-Tokenizer-12Hz")
ATTN = os.environ.get("TTS_ATTN", "sdpa")

app = FastAPI(title="Qwen3-TTS Sidecar", version="1.0.0")
_model = None
_lock = threading.Lock()


def get_model():
    global _model
    if _model is None:
        from qwen_tts import Qwen3TTSModel

        kwargs: dict[str, Any] = {"device_map": "cuda:0", "dtype": torch.bfloat16}
        if ATTN:
            kwargs["attn_implementation"] = ATTN
        try:
            _model = Qwen3TTSModel.from_pretrained(MODEL_PATH, **kwargs)
        except Exception:
            # 某些版本不支持 attn_implementation 参数
            kwargs.pop("attn_implementation", None)
            _model = Qwen3TTSModel.from_pretrained(MODEL_PATH, **kwargs)
    return _model


class SynthReq(BaseModel):
    text: str
    voice: str = "Vivian"
    instruct: str = ""
    language: str = "Chinese"


@app.get("/health")
def health():
    return {
        "ok": True,
        "model": MODEL_PATH,
        "loaded": _model is not None,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "",
    }


@app.post("/unload")
def unload():
    """释放显存，给 ComfyUI 的 Wan2.2 视频模型让路。"""
    global _model
    with _lock:
        _model = None
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    return {"ok": True}


@app.post("/synthesize")
def synthesize(req: SynthReq):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="text 为空")
    if len(req.text) > 2000:
        req.text = req.text[:2000]
    with _lock:
        try:
            model = get_model()
            kwargs: dict[str, Any] = {
                "text": req.text,
                "language": req.language or "Auto",
                "speaker": req.voice or "Vivian",
            }
            if req.instruct:
                kwargs["instruct"] = req.instruct
            wavs, sr = model.generate_custom_voice(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=f"TTS 生成失败: {exc}")
    buf = io.BytesIO()
    sf.write(buf, wavs[0], sr, format="WAV")
    return Response(content=buf.getvalue(), media_type="audio/wav")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8099)
