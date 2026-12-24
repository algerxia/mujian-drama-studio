# 启动本机 ComfyUI（RTX 4090 Laptop 16GB，端口 8188）
$ErrorActionPreference = "Stop"
$py = "C:\Users\18656\miniconda3\python.exe"
Set-Location "D:\ComfyUI"
$env:PYTHONIOENCODING = "utf-8"
& $py main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch
