param(
    [switch]$Reset
)

$ErrorActionPreference = 'Stop'
$ApiPort = 8011
$WebPort = 5181
$repoRoot = Split-Path -Parent $PSScriptRoot
$demoDir = Join-Path $repoRoot 'outputs\portfolio-demo'
$python = Join-Path $repoRoot '.venv\Scripts\python.exe'
$vite = Join-Path $repoRoot 'web\node_modules\.bin\vite.cmd'
if (-not (Test-Path $python) -or -not (Test-Path $vite)) { throw '먼저 README의 Python 및 웹 의존성을 설치해 주세요.' }

function Port-Open([int]$Port) {
    $socket = [System.Net.Sockets.TcpClient]::new()
    try {
        $attempt = $socket.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $attempt.AsyncWaitHandle.WaitOne(350)) { return $false }
        try { $socket.EndConnect($attempt); return $true } catch { return $false }
    } finally { $socket.Dispose() }
}

if ($Reset) {
    foreach ($port in @($ApiPort, $WebPort)) {
        $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $listener) { continue }
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ParentProcessId)"
        $knownApi = $port -eq $ApiPort -and $process.CommandLine -like "*uvicorn app.main:app*--port $ApiPort*" -and $parent.CommandLine -like "*$python*"
        $knownWeb = $port -eq $WebPort -and $process.CommandLine -like "*vite.js*--port $WebPort*" -and $parent.CommandLine -like "*$vite*"
        if (-not ($knownApi -or $knownWeb)) { throw "포트 $port 를 사용하는 시연 이외의 프로세스는 종료할 수 없습니다." }
        Stop-Process -Id $process.ProcessId -Force
    }
    for ($attempt = 0; $attempt -lt 30 -and ((Port-Open $ApiPort) -or (Port-Open $WebPort)); $attempt++) {
        Start-Sleep -Milliseconds 200
    }
    if ((Port-Open $ApiPort) -or (Port-Open $WebPort)) { throw '시연 서버가 종료되지 않아 초기화를 중단했습니다.' }
    $outputsRoot = [System.IO.Path]::GetFullPath((Join-Path $repoRoot 'outputs'))
    $target = [System.IO.Path]::GetFullPath($demoDir)
    if ($target -ne (Join-Path $outputsRoot 'portfolio-demo') -or -not $target.StartsWith($outputsRoot + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw '시연 데이터 경로가 예상한 outputs 폴더 밖입니다.'
    }
    if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
}

if ((Port-Open $ApiPort) -or (Port-Open $WebPort)) {
    throw "시연 포트 $ApiPort 또는 $WebPort 가 사용 중입니다. 기존 프로세스는 종료하지 않았습니다."
}

Push-Location $repoRoot
try {
    & $python -m evaluation.prepare_portfolio_demo
    if ($LASTEXITCODE -ne 0) { throw '격리된 시연 데이터 준비에 실패했습니다.' }
} finally { Pop-Location }

$env:APP_ENV = 'development'
$env:DATABASE_URL = 'sqlite:///' + ((Join-Path $demoDir 'demo.sqlite3') -replace '\\', '/')
$env:STORAGE_DIR = Join-Path $demoDir 'uploads'
$env:APP_ORIGIN = "http://localhost:$WebPort"
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:OLLAMA_CHAT_MODEL = 'qwen3:4b-instruct'
$env:OLLAMA_EMBEDDING_MODEL = 'embeddinggemma'
$env:VITE_PROXY_TARGET = "http://127.0.0.1:$ApiPort"

$api = Start-Process -FilePath $python -WindowStyle Hidden -WorkingDirectory $repoRoot -PassThru `
    -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--app-dir', 'server', '--host', '127.0.0.1', '--port', "$ApiPort") `
    -RedirectStandardOutput (Join-Path $demoDir 'api.stdout.log') -RedirectStandardError (Join-Path $demoDir 'api.stderr.log')
$web = Start-Process -FilePath $vite -WindowStyle Hidden -WorkingDirectory (Join-Path $repoRoot 'web') -PassThru `
    -ArgumentList @('--host', '127.0.0.1', '--port', "$WebPort", '--strictPort') `
    -RedirectStandardOutput (Join-Path $demoDir 'web.stdout.log') -RedirectStandardError (Join-Path $demoDir 'web.stderr.log')

$deadline = (Get-Date).AddSeconds(65)
$ready = $false
do {
    try {
        $apiStatus = Invoke-RestMethod -Uri "http://127.0.0.1:$ApiPort/api/health" -TimeoutSec 6
        $webStatus = Invoke-WebRequest -Uri "http://localhost:$WebPort/demo" -TimeoutSec 6 -UseBasicParsing
        $proxyStatus = Invoke-RestMethod -Uri "http://localhost:$WebPort/api/health" -TimeoutSec 6
        $ready = $apiStatus.status -eq 'ok' -and $proxyStatus.status -eq 'ok' -and $webStatus.StatusCode -eq 200
    } catch { Start-Sleep -Milliseconds 500 }
} until ($ready -or (Get-Date) -ge $deadline)
if (-not $ready) { throw "시연 서버 시작을 확인하지 못했습니다. 로그: $demoDir" }

@{ api_pid = $api.Id; web_pid = $web.Id } | ConvertTo-Json | Set-Content (Join-Path $demoDir 'processes.json') -Encoding UTF8
Write-Host "시연 웹: http://localhost:$WebPort/demo"
Write-Host "계정 정보: $(Join-Path $demoDir 'credentials.txt')"
Write-Host '기존 data/local.sqlite3 및 업로드 파일은 사용하지 않았습니다.'
