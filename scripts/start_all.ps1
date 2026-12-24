# 一键启动：Docker 数据库/对象存储/API + ComfyUI；角色音色默认走 RunningHub TTS（本地 Qwen3-TTS 可选备用）
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "[1/2] 启动 Docker Compose（Postgres / Neo4j / Qdrant / MinIO / API）..."
docker compose up -d --build

Write-Host "[2/2] 启动 ComfyUI（8188，本地备选出图/视频需要）..."
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "$root\scripts\start_comfyui.ps1"

Write-Host "角色音色默认使用 RunningHub qwen-audio-3.1-tts-flash；如无 RunningHub Key，可手动运行 scripts\start_tts.ps1 使用本地备用。"

Write-Host ""
Write-Host "平台地址: http://localhost:8088"
Write-Host "ComfyUI:  http://127.0.0.1:8188"
Write-Host "MinIO:    http://127.0.0.1:19001 (drama_minio / drama_minio_password)"
Write-Host "Neo4j:    http://127.0.0.1:17474 (neo4j / drama_password)"
Write-Host "Qdrant:   http://127.0.0.1:16333/dashboard"
