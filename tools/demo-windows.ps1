# 나는 쏠로싸피 체험 화면 자동 준비 (Windows, 관리자 권한 필요 없음)
#
# 처음 실행할 때만:
#   1) uv(파이썬 도구)가 없으면 공식 설치 스크립트로 설치
#   2) PostgreSQL 16 이상이 설치돼 있으면 그 프로그램만 빌려 쓰고, 없으면 EDB 공식 압축본(16.16)을
#      %LOCALAPPDATA%\solossafy-demo 에 내려받아 SHA-256을 확인한 뒤 풀어서 쓴다
#   3) 같은 폴더에 체험 전용 DB를 만든다 (127.0.0.1:54329, 이 컴퓨터에서만 접속)
# 그다음 backend\scripts\demo.py 를 실행한다. 창을 닫거나 Ctrl+C 를 누르면 체험 DB도 끈다.
param([switch]$Reset)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
# Windows PowerShell 5.1은 오래된 TLS를 쓸 수 있어 내려받기가 실패한다
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Work = Join-Path $env:LOCALAPPDATA 'solossafy-demo'
$Data = Join-Path $Work 'data'
$Port = 54329
$PgRelease = '16.16-4'

function Say([string]$Message) { Write-Host ">> $Message" -ForegroundColor Cyan }

New-Item -ItemType Directory -Force -Path $Work | Out-Null

# 1. uv ------------------------------------------------------------------
$uv = $null
$found = Get-Command uv -ErrorAction SilentlyContinue
if ($found) { $uv = $found.Source }
if (-not $uv) {
    $candidate = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (Test-Path $candidate) { $uv = $candidate }
}
if (-not $uv) {
    Say 'uv(파이썬 도구)를 설치해요. 처음 한 번만이에요.'
    powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
    $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (-not (Test-Path $uv)) { throw 'uv 설치에 실패했어요. 인터넷 연결을 확인하고 다시 실행해 주세요.' }
}

# 2. PostgreSQL 프로그램 ---------------------------------------------------
function Find-PgBin {
    $own = Join-Path $Work 'pgsql\bin'
    if (Test-Path (Join-Path $own 'pg_ctl.exe')) { return $own }
    foreach ($major in 18, 17, 16) {
        $installed = Join-Path $env:ProgramFiles "PostgreSQL\$major\bin"
        if (Test-Path (Join-Path $installed 'pg_ctl.exe')) { return $installed }
    }
    return $null
}

$PgBin = Find-PgBin
if (-not $PgBin) {
    Say 'PostgreSQL 16 압축본(약 300MB)을 내려받아요. 처음 한 번만이고 몇 분 걸려요.'
    $url = "https://get.enterprisedb.com/postgresql/postgresql-$PgRelease-windows-x64-binaries.zip"
    $zip = Join-Path $Work 'pgsql.zip'
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    try {
        $sum = (Invoke-WebRequest -UseBasicParsing -Uri "$url.sha256").Content
        if ($sum -is [byte[]]) { $sum = [Text.Encoding]::ASCII.GetString($sum) }
        $want = ($sum.Trim() -split '\s+')[0].ToUpper()
    } catch {
        $want = $null
        Write-Host '   (확인용 SHA-256 값을 받지 못해 파일 검사는 건너뛰어요)' -ForegroundColor Yellow
    }
    if ($want -and ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $want)) {
        Remove-Item $zip -Force
        throw '내려받은 PostgreSQL 파일이 손상됐어요(SHA-256 불일치). 다시 실행해 주세요.'
    }
    Say '압축을 풀어요...'
    $tar = Join-Path $env:SystemRoot 'System32\tar.exe'
    if (Test-Path $tar) {
        & $tar -xf $zip -C $Work --exclude 'pgsql/pgAdmin 4' --exclude 'pgsql/symbols' --exclude 'pgsql/doc'
        if ($LASTEXITCODE -ne 0) { throw '압축 풀기에 실패했어요.' }
    } else {
        Expand-Archive -Path $zip -DestinationPath $Work -Force
    }
    Remove-Item $zip -Force
    $PgBin = Join-Path $Work 'pgsql\bin'
    if (-not (Test-Path (Join-Path $PgBin 'pg_ctl.exe'))) { throw 'PostgreSQL 프로그램을 찾지 못했어요.' }
}
$PgCtl = Join-Path $PgBin 'pg_ctl.exe'

# 2b. 예전에 켠 체험이 남아 있으면 끈다 ----------------------------------------
# 예전 창의 서버가 8027 포트를 쥐고 있으면 새 서버가 뜨지 못하고, 브라우저에는 옛 화면(또는 404)이 열린다.
$WebPort = 8027
$listeners = @(Get-NetTCPConnection -LocalPort $WebPort -State Listen -ErrorAction SilentlyContinue)
foreach ($c in $listeners) {
    $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)" -ErrorAction SilentlyContinue
    if ($p -and $p.CommandLine -match 'demo\.py') {
        Say '예전에 켠 체험이 남아 있어서 끄고 새로 켜요.'
        Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.ProcessId)" -ErrorAction SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 5  # 예전 창이 DB를 끄는 동안 기다린다
    } elseif ($p) {
        throw "$WebPort 번 포트를 다른 프로그램($($p.Name))이 쓰고 있어요. 그 프로그램을 끄고 다시 실행해 주세요."
    }
}

# 3. 체험 전용 DB ---------------------------------------------------------
if (-not (Test-Path (Join-Path $Data 'PG_VERSION'))) {
    Say '체험 전용 DB를 만들어요.'
    & (Join-Path $PgBin 'initdb.exe') -D $Data -U postgres -A trust -E UTF8 --locale=C | Out-Null
    if ($LASTEXITCODE -ne 0) { throw '체험 DB를 만들지 못했어요.' }
}
& $PgCtl status -D $Data | Out-Null
if ($LASTEXITCODE -ne 0) {
    # 출력을 파이프로 받으면 안 된다: 뒤에 남는 DB 프로세스가 파이프를 계속 쥐고 있어 여기서 영원히 멈춘다.
    # pg_ctl 프로세스 하나만 기다린다 (DB는 뒤에서 계속 돈다).
    # 로그는 켤 때마다 새 파일로 쓴다: 지난 실행이 붙잡고 있는 파일 때문에 못 켜지는 일을 막는다.
    $log = Join-Path $Work "postgres-$(Get-Date -Format 'yyyyMMdd-HHmmss').log"
    $pgArgs = "start -D `"$Data`" -w -t 60 -l `"$log`" -o `"-p $Port -h 127.0.0.1`""
    # 이 창과 따로 띄운다: 창을 바로 닫아도 DB가 강제로 끊기지 않고 다음 실행이 이어서 쓴다.
    $proc = Start-Process -FilePath $PgCtl -ArgumentList $pgArgs -WindowStyle Hidden -PassThru
    $null = $proc.Handle  # PowerShell 5.1에서 종료 코드를 읽으려면 먼저 핸들을 잡아 둬야 한다
    $proc.WaitForExit()
    if ($proc.ExitCode -ne 0) { throw "체험 DB를 켜지 못했어요. $log 를 확인해 주세요." }
}

# 4. 서버 실행 -------------------------------------------------------------
$env:PYTHONUTF8 = '1'
$env:DATABASE_URL = "postgres://postgres@127.0.0.1:$Port/postgres"
$envFile = Join-Path $Backend '.env'
if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $Backend '.env.example') $envFile }

$code = 0
Push-Location $Backend
try {
    Say '파이썬과 패키지를 준비해요. 처음에는 몇 분 걸려요.'
    & $uv sync --frozen
    if ($LASTEXITCODE -ne 0) { throw '패키지 설치(uv sync)에 실패했어요.' }
    $demoArgs = @('run', '--frozen', 'python', 'scripts\demo.py')
    if ($Reset) { $demoArgs += '--reset' }
    & $uv @demoArgs
    $code = $LASTEXITCODE
} finally {
    Pop-Location
    Say '체험 DB를 끄는 중이에요.'
    & $PgCtl stop -D $Data -m fast | Out-Null
}

# -1073741510 = Ctrl+C로 끈 경우 (오류 아님)
if ($code -ne 0 -and $code -ne -1073741510) {
    Write-Host ''
    Write-Host '체험이 위 메시지 때문에 멈췄어요. 이 창의 내용을 캡처해서 알려 주세요.' -ForegroundColor Red
    exit $code
}
