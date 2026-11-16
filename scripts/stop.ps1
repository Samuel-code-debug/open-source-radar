$projectRoot = Split-Path -Parent $PSScriptRoot
$record = Join-Path $projectRoot 'data\processes.json'
if (Test-Path $record) {
    $failed = $false
    foreach ($entry in (Get-Content $record | ConvertFrom-Json)) {
        $process = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
        if ($process -and $process.StartTime.ToUniversalTime().ToString('o') -eq $entry.start) {
            # Windows venv launchers have a child Python process; stop this verified tree.
            & taskkill.exe /PID $process.Id /T /F | Out-Null
            if ($LASTEXITCODE -ne 0) { $failed = $true }
        }
    }
    if ($failed) { throw 'Stop failed; process records retained. Retry with sufficient process permissions.' }
    Remove-Item -LiteralPath $record
}
