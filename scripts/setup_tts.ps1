# 创建 Qwen3-TTS 虚拟环境并下载 0.6B CustomVoice 模型（复用 miniconda 的 GPU PyTorch）
$ErrorActionPreference = "Stop"
$basePy = "C:\Users\18656\miniconda3\python.exe"
$venv = "D:\AI\qwen3-tts-env"
if (-not (Test-Path "$venv\Scripts\python.exe")) {
  & $basePy -m venv --system-site-packages $venv
}
$vpy = "$venv\Scripts\python.exe"
$mirror = "https://pypi.tuna.tsinghua.edu.cn/simple"
& $vpy -m pip install -i $mirror --upgrade pip
& $vpy -m pip install -i $mirror "transformers==4.57.3" "accelerate==1.12.0" soundfile librosa onnxruntime einops sox fastapi uvicorn
& $vpy -m pip install -i $mirror --no-deps qwen-tts

$env:HF_ENDPOINT = "https://hf-mirror.com"
$hf = "C:\Users\18656\miniconda3\Scripts\hf.exe"
New-Item -ItemType Directory -Force -Path "D:\AI\models" | Out-Null
& $hf download Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice --local-dir "D:\AI\models\Qwen3-TTS-12Hz-0.6B-CustomVoice"
& $hf download Qwen/Qwen3-TTS-Tokenizer-12Hz --local-dir "D:\AI\models\Qwen3-TTS-Tokenizer-12Hz"
Write-Host "Qwen3-TTS 环境准备完成。运行 scripts\start_tts.ps1 启动服务。"
