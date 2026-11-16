$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) { throw '请先创建 .venv 并安装 backend/requirements.lock.txt' }
if (-not (Test-Path 'frontend\dist\index.html')) { throw '请先在 frontend 运行 npm.cmd ci 和 npm.cmd run build' }
New-Item -ItemType Directory -Path 'logs' -Force | Out-Null
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$backendPath = Join-Path $projectRoot 'backend'
Push-Location $backendPath
try {
    & $pythonPath -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw '数据库迁移失败，未启动服务' }
} finally { Pop-Location }
if (Test-Path 'data\processes.json') {
    $old = Get-Content 'data\processes.json' | ConvertFrom-Json
    foreach ($entry in $old) { if (Get-Process -Id $entry.id -ErrorAction SilentlyContinue) { throw '已有启动记录中的进程运行，请先执行 scripts/stop.ps1' } }
}
$web = Start-Process -FilePath $pythonPath -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory $backendPath -WindowStyle Hidden -RedirectStandardOutput "$projectRoot\logs\web.log" -RedirectStandardError "$projectRoot\logs\web-error.log" -PassThru
$worker = Start-Process -FilePath $pythonPath -ArgumentList '-m','app.worker' -WorkingDirectory $backendPath -WindowStyle Hidden -RedirectStandardOutput "$projectRoot\logs\worker.log" -RedirectStandardError "$projectRoot\logs\worker-error.log" -PassThru
New-Item -ItemType Directory -Path 'data' -Force | Out-Null
@(@{id=$web.Id;name='web';start=$web.StartTime.ToUniversalTime().ToString('o')},@{id=$worker.Id;name='worker';start=$worker.StartTime.ToUniversalTime().ToString('o')}) | ConvertTo-Json | Set-Content 'data\processes.json'
Start-Sleep -Seconds 2
if ($web.HasExited -or $worker.HasExited) { throw '服务启动失败，请检查 logs 目录；运行 stop.ps1 清理本次启动' }
try { Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/status' -TimeoutSec 10 | Out-Null }
catch { throw '服务尚未就绪，请检查 logs/web-error.log' }
Write-Output 'Open Source Radar: http://127.0.0.1:8000'
