# 启动 Qwen3-TTS 配音 sidecar（宿主机 GPU，端口 8099）
$ErrorActionPreference = "Stop"
$env:HF_ENDPOINT = "https://hf-mirror.com"
$env:TTS_MODEL = "D:\AI\models\Qwen3-TTS-12Hz-0.6B-CustomVoice"
$env:TTS_TOKENIZER = "D:\AI\models\Qwen3-TTS-Tokenizer-12Hz"
$env:TTS_ATTN = "sdpa"
$py = "D:\AI\qwen3-tts-env\Scripts\python.exe"
if (-not (Test-Path $py)) {
  throw "未找到 Qwen3-TTS 虚拟环境：$py。请先运行 scripts\setup_tts.ps1"
}
Set-Location $PSScriptRoot\..\tts_service
& $py -m uvicorn app:app --host 0.0.0.0 --port 8099
