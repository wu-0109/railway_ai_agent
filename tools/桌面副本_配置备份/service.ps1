param(
    [ValidateSet('start','stop','restart','status','config','repair','check')]
    [string]$Action = 'start'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path $Root '.venv\Scripts\python.exe'
$EnvFile = Join-Path $Root '.env'
$Runtime = Join-Path $Root 'runtime'
$PidFile = Join-Path $Runtime 'server.pid'
$OutLog = Join-Path $Runtime 'server.log'
$ErrLog = Join-Path $Runtime 'server.error.log'
$Base = 'http://127.0.0.1:8000'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

function Say([string]$msg, [string]$color = 'Gray') { Write-Host $msg -ForegroundColor $color }
function Head([string]$t) { Write-Host ''; Write-Host "==== $t ====" -ForegroundColor Cyan }

function EnvValue([string]$name) {
    if (-not (Test-Path $EnvFile)) { return '' }
    foreach ($line in [System.IO.File]::ReadAllLines($EnvFile, [System.Text.Encoding]::UTF8)) {
        if ($line -match ('^\s*' + [regex]::Escape($name) + '\s*=\s*(.*?)\s*$')) { return $matches[1] }
    }
    return ''
}

function SetEnvValue([string]$name, [string]$value) {
    $lines = @()
    foreach ($line in [System.IO.File]::ReadAllLines($EnvFile, [System.Text.Encoding]::UTF8)) {
        if ($line -match ('^\s*' + [regex]::Escape($name) + '\s*=')) { $lines += "$name=$value" }
        else { $lines += $line }
    }
    [System.IO.File]::WriteAllText($EnvFile, ($lines -join "`r`n") + "`r`n", (New-Object System.Text.UTF8Encoding($false)))
}

function Normalize-ProxyEnv {
    # 某些终端会同时注入 HTTP_PROXY 和 http_proxy（仅大小写不同），
    # PowerShell 5.1 的 Start-Process 构造子进程环境时会因此报"已添加项"。
    # 这里合并成唯一的大写变量，保证双击启动在任何环境下都正常。
    foreach ($name in @('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY')) {
        $val = [System.Environment]::GetEnvironmentVariable($name, 'Process')
        foreach ($variant in @($name, $name.ToLowerInvariant())) {
            try { [System.Environment]::SetEnvironmentVariable($variant, $null, 'Process') } catch {}
        }
        if ($val) {
            try { [System.Environment]::SetEnvironmentVariable($name, $val, 'Process') } catch {}
        }
    }
}

function Stop-Server {
    Head '停止服务 / 释放 8000 端口'
    $targets = @{}
    foreach ($line in (netstat -ano 2>$null)) {
        if ($line -match '^\s*TCP\s+\S+:(\d+)\s+\S+\s+LISTENING\s+(\d+)') {
            if ($matches[1] -eq '8000' -or $matches[1] -eq '8002') { $targets[[string]$matches[2]] = $true }
        }
    }
    try {
        Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" | Where-Object {
            $_.CommandLine -match 'uvicorn' -and $_.CommandLine -match 'app\.main'
        } | ForEach-Object { $targets[[string]$_.ProcessId] = $true }
    } catch {}
    if (Test-Path $PidFile) {
        $saved = (Get-Content $PidFile -Raw).Trim()
        if ($saved -match '^\d+$') { $targets[$saved] = $true }
    }
    foreach ($id in $targets.Keys) {
        try { Stop-Process -Id ([int]$id) -Force -ErrorAction Stop; Say "  已结束进程 $id" } catch {}
    }
    if (Test-Path $PidFile) { Remove-Item $PidFile -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 20; $i++) {
        $busy = $false
        foreach ($line in (netstat -ano 2>$null)) {
            if ($line -match '^\s*TCP\s+\S+:8000\s+\S+\s+LISTENING') { $busy = $true; break }
        }
        if (-not $busy) { Say '  端口 8000 已释放，可以安全启动' 'Green'; return }
        Start-Sleep -Milliseconds 400
    }
    Say '  注意：8000 仍被其它程序占用，请查看任务管理器' 'Yellow'
}

function Get-Health {
    try { return Invoke-RestMethod -Uri "$Base/api/health" -TimeoutSec 3 -UseBasicParsing } catch { return $null }
}

function Show-Health($h) {
    Head 'API 健康状态 /api/health'
    $rows = @(
        @('ok  接口存活', $h.ok),
        @('llm_mode  大模型', $h.llm_mode),
        @('voice_cloud_configured  云端语音', $h.voice_cloud_configured),
        @('workflow_engine  工作流引擎', $h.workflow_engine),
        @('langgraph_requested  启用LangGraph', $h.langgraph_requested),
        @('langgraph_error  引擎错误', $h.langgraph_error)
    )
    foreach ($r in $rows) {
        $v = $r[1]
        if ($null -eq $v) { $v = 'null' }
        $s = [string]$v
        $c = 'Gray'
        if ($s -eq 'True' -or $s -eq 'langgraph' -or $s -eq 'qwen-api' -or $s -eq 'null') { $c = 'Green' }
        if ($s -eq 'False' -or $s -eq 'local' -or $s -eq 'offline-rule') { $c = 'Red' }
        Say ('  {0,-42} {1}' -f $r[0], $s) $c
    }
    $good = ($h.ok -eq $true) -and ($h.voice_cloud_configured -eq $true) -and
            ($h.workflow_engine -eq 'langgraph') -and ($h.langgraph_requested -eq $true) -and
            ($null -eq $h.langgraph_error) -and ($h.llm_mode -eq 'qwen-api')
    if ($good) { Say '  结论：全部通过（云端语音 + LangGraph + 大模型 均已就绪）' 'Green' }
    else { Say '  结论：仍有项目未通过，请看上面的红色项' 'Red' }
}

function Start-Server {
    Head '启动服务（自动先停止旧服务）'
    Stop-Server
    if (-not (Test-Path $Py)) {
        Say '  找不到 .venv\Scripts\python.exe，请双击「★修复环境」' 'Red'
        return
    }
    if (-not (Test-Path $Runtime)) { New-Item -ItemType Directory -Path $Runtime -Force | Out-Null }
    $arguments = @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000')
    Normalize-ProxyEnv
    try {
        $proc = Start-Process -FilePath $Py -ArgumentList $arguments -WorkingDirectory $Root `
            -WindowStyle Hidden -PassThru -RedirectStandardOutput $OutLog -RedirectStandardError $ErrLog
        [System.IO.File]::WriteAllText($PidFile, [string]$proc.Id)
        Say "  服务进程已创建 (PID $($proc.Id))"
    } catch {
        Say "  启动失败：$($_.Exception.Message)" 'Red'
        return
    }
    $h = $null
    for ($i = 0; $i -lt 45; $i++) {
        Start-Sleep -Milliseconds 600
        $h = Get-Health
        if ($null -ne $h) { break }
    }
    if ($null -eq $h) {
        Say '  服务未在 27 秒内就绪，错误日志末尾：' 'Red'
        if (Test-Path $ErrLog) { Get-Content $ErrLog -Tail 25 }
        return
    }
    Show-Health $h
    try { Start-Process "$Base/" | Out-Null } catch {}
    Say ''
    Say "  已打开浏览器：$Base/" 'Green'
    Say "  健康检查：$Base/api/health" 'Green'
    Say '  服务在后台运行。结束请双击「★停止服务」；改了 .env 或代码请双击「★重启服务」' 'Yellow'
}

function Show-Status {
    $h = Get-Health
    if ($null -eq $h) {
        Say '  服务当前未运行。双击「★启动服务」即可。' 'Yellow'
        return
    }
    Show-Health $h
    try {
        $o = Invoke-RestMethod -Uri "$Base/api/orange/health" -TimeoutSec 3 -UseBasicParsing
        Say ("  对话页 configured = {0}；本机离线识别 = {1}" -f $o.configured, $o.offline_asr) 'Gray'
    } catch {}
}

function Edit-Keys {
    Head '修改 API 凭证（直接回车 = 保持原值）'
    $k = Read-Host '  粘贴新的 DASHSCOPE_API_KEY'
    $w = Read-Host '  粘贴新的 DASHSCOPE_WORKSPACE_ID'
    if ($k -and $k.Trim()) { SetEnvValue 'DASHSCOPE_API_KEY' $k.Trim(); Say '  已写入 API Key' 'Green' }
    if ($w -and $w.Trim()) { SetEnvValue 'DASHSCOPE_WORKSPACE_ID' $w.Trim(); Say '  已写入 Workspace ID' 'Green' }
    Say '  正在自动重启服务，让新凭证立即生效...' 'Cyan'
    Start-Server
}

function Check-Env {
    Head '环境自检'
    if (Test-Path $Py) { Say '  .venv\Scripts\python.exe  存在' 'Green' }
    else { Say '  .venv 缺失，请双击「★修复环境」' 'Red'; return }
    $key = EnvValue 'DASHSCOPE_API_KEY'
    $ws = EnvValue 'DASHSCOPE_WORKSPACE_ID'
    $engine = EnvValue 'WORKFLOW_ENGINE'
    Say ("  API Key  {0}" -f $(if ($key) { '已填写' } else { '为空！' })) $(if ($key) { 'Green' } else { 'Red' })
    Say ("  Workspace ID  {0}" -f $(if ($ws) { '已填写' } else { '为空！' })) $(if ($ws) { 'Green' } else { 'Red' })
    Say ("  WORKFLOW_ENGINE = $engine") $(if ($engine -eq 'langgraph') { 'Green' } else { 'Yellow' })
    # 不要在 -c 代码里写带引号的字符串：PowerShell 5.1 传参时会吞掉引号，
    # 导致 Python 收到语法错误、误报「依赖导入失败」。只看退出码即可。
    $code = 'import dashscope, langgraph, langgraph.checkpoint.sqlite, fastapi, uvicorn'
    & $Py -c $code
    if ($LASTEXITCODE -eq 0) { Say '  DashScope SDK / LangGraph  安装正常' 'Green' }
    else { Say '  依赖导入失败，请双击「★修复环境」' 'Red' }
    # 该 JS 用 LF 换行，PowerShell 5.1 的 Get-Content -TotalCount 取到的第4行可能为空；
    # 直接按 UTF-8 读取并查找模式行，显示结果更可靠。
    $jsPath = Join-Path $Root 'web\orange-voice.js'
    $modeLine = '(未找到 DIALOGUE_MODE)'
    if (Test-Path $jsPath) {
        $found = [System.IO.File]::ReadAllLines($jsPath, [System.Text.Encoding]::UTF8) |
            Where-Object { $_ -match 'DIALOGUE_MODE\s*=' } | Select-Object -First 1
        if ($found) { $modeLine = ([string]$found).Trim() }
    }
    Say ("  orange-voice.js 对话模式：{0}" -f $modeLine) 'Gray'
    Show-Status
}

function Repair-Env {
    Head '修复环境（备份旧 .venv → 重建 → 重装依赖）'
    $basePyFile = Join-Path $Runtime 'base_python.txt'
    $basePy = ''
    if (Test-Path $basePyFile) { $basePy = (Get-Content $basePyFile -Raw).Trim() }
    if (-not $basePy -or -not (Test-Path $basePy)) {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if ($cmd) { $basePy = $cmd.Source } else { $basePy = 'C:\Users\1\Desktop\python\python.exe' }
    }
    Say "  使用 Python：$basePy"
    Stop-Server
    $venvPath = Join-Path $Root '.venv'
    if (Test-Path $venvPath) {
        $bakName = '.venv_backup_' + (Get-Date -Format 'yyyyMMdd_HHmmss')
        Rename-Item -Path $venvPath -NewName $bakName
        Say "  旧环境已备份为 $bakName"
    }
    & $basePy -m venv $venvPath
    if (-not (Test-Path $Py)) { Say '  重建 .venv 失败' 'Red'; return }
    & $Py -m pip install --disable-pip-version-check --index-url https://mirrors.aliyun.com/pypi/simple/ --timeout 40 --retries 2 `
        -r (Join-Path $Root 'requirements.txt') `
        -r (Join-Path $Root 'requirements-voice.txt') `
        -r (Join-Path $Root 'requirements-langgraph.txt')
    if ($LASTEXITCODE -ne 0) { Say '  依赖安装失败，请检查网络' 'Red'; return }
    Say '  依赖安装完成' 'Green'
    Check-Env
}

switch ($Action) {
    'start'   { Start-Server }
    'stop'    { Stop-Server; Say '  已停止。现在可以安全改 .env / 代码，或直接双击「★启动服务」' 'Green' }
    'restart' { Start-Server }
    'status'  { Show-Status }
    'config'  { Edit-Keys }
    'repair'  { Repair-Env }
    'check'   { Check-Env }
}
Write-Host ''
