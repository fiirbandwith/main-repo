[CmdletBinding(SupportsShouldProcess = $true)]
param()

$ErrorActionPreference = "Stop"

function Find-RepositoryRoot {
    param([string]$StartPath)

    $currentPath = (Resolve-Path -LiteralPath $StartPath).Path
    while ($currentPath) {
        $markers = @(
            "webapp\beach-please-ops\backend\run.py",
            "webapp\beach-please-ops\desktop-web\package.json",
            "machine-vision\backend\main.py",
            "live-music-translation\backend\app\main.py"
        )

        $isRepositoryRoot = $true
        foreach ($marker in $markers) {
            if (-not (Test-Path -LiteralPath (Join-Path $currentPath $marker) -PathType Leaf)) {
                $isRepositoryRoot = $false
                break
            }
        }

        if ($isRepositoryRoot) {
            return $currentPath
        }

        $parentPath = Split-Path -Parent $currentPath
        if (-not $parentPath -or $parentPath -eq $currentPath) {
            break
        }
        $currentPath = $parentPath
    }

    throw "Could not find the repository root above '$StartPath'. Keep this script inside the repository's scripts folder."
}

function ConvertTo-PowerShellLiteral {
    param([string]$Value)

    return "'" + $Value.Replace("'", "''") + "'"
}

function New-ServiceCommand {
    param(
        [string]$Executable,
        [string[]]$Arguments
    )

    $parts = @("& " + (ConvertTo-PowerShellLiteral $Executable))
    foreach ($argument in $Arguments) {
        if ($argument -match "^[A-Za-z0-9_./:=+-]+$") {
            $parts += $argument
        } else {
            $parts += (ConvertTo-PowerShellLiteral $argument)
        }
    }

    return ($parts -join " ")
}

function Test-PortListening {
    param([int]$Port)

    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -First 1
    return $null -ne $listener
}

function Start-ServiceTerminal {
    param(
        [string]$Name,
        [string]$WorkingDirectory,
        [string]$Command,
        [string]$PowerShellExecutable
    )

    $locationLiteral = ConvertTo-PowerShellLiteral $WorkingDirectory
    $nameLiteral = ConvertTo-PowerShellLiteral $Name
    $childScript = @"
`$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $locationLiteral
Write-Host ''
Write-Host ("=== Starting " + $nameLiteral + " ===") -ForegroundColor Cyan
$Command
if (`$LASTEXITCODE -ne 0) {
    Write-Host ("Process exited with code " + `$LASTEXITCODE) -ForegroundColor Red
}
"@
    $encodedCommand = [Convert]::ToBase64String(
        [Text.Encoding]::Unicode.GetBytes($childScript)
    )

    return Start-Process `
        -FilePath $PowerShellExecutable `
        -ArgumentList @("-NoExit", "-EncodedCommand", $encodedCommand) `
        -WorkingDirectory $WorkingDirectory `
        -PassThru
}

$repositoryRoot = Find-RepositoryRoot -StartPath $PSScriptRoot
$opsRoot = Join-Path $repositoryRoot "webapp\beach-please-ops"
$mainBackend = Join-Path $opsRoot "backend"
$fciBackend = Join-Path $repositoryRoot "machine-vision\backend"
$lyricsBackend = Join-Path $repositoryRoot "live-music-translation\backend"
$desktopWeb = Join-Path $opsRoot "desktop-web"

$mainPython = Join-Path $mainBackend ".venv\Scripts\python.exe"
$fciPython = Join-Path $fciBackend ".venv\Scripts\python.exe"
$lyricsPython = Join-Path $lyricsBackend ".venv\Scripts\python.exe"
$llamaServer = "C:\AI_Portable\engine\llama-server.exe"
$llmModel = if ($env:LLM_MODEL_PATH) {
    $env:LLM_MODEL_PATH
} else {
    "C:\AI_Portable\models\gemma-4-E2B-it-Q4_K_M.gguf"
}

$requiredPaths = @(
    @{ Path = $mainPython; Setup = "Set up the main backend virtual environment as documented in README.md." },
    @{ Path = $fciPython; Setup = "Set up the machine-vision backend virtual environment as documented in README.md." },
    @{ Path = $lyricsPython; Setup = "Set up the Live Lyrics backend virtual environment as documented in README.md." },
    @{ Path = (Join-Path $desktopWeb "node_modules\.bin\next.cmd"); Setup = "Run npm ci in webapp\beach-please-ops\desktop-web." }
)

foreach ($required in $requiredPaths) {
    if (-not (Test-Path -LiteralPath $required.Path -PathType Leaf)) {
        throw "Required runtime/dependency not found: $($required.Path)`n$($required.Setup)"
    }
}

$npmCommand = Get-Command "npm.cmd" -ErrorAction SilentlyContinue
if (-not $npmCommand) {
    throw "npm.cmd was not found on PATH. Install Node.js and npm, then open a new PowerShell window."
}

$powerShellCommand = Get-Command "powershell.exe" -ErrorAction SilentlyContinue
if (-not $powerShellCommand) {
    $powerShellCommand = Get-Command "pwsh.exe" -ErrorAction SilentlyContinue
}
if (-not $powerShellCommand) {
    throw "Could not find powershell.exe or pwsh.exe to open service terminals."
}

$services = @()
$missingLlmAssets = @()
if (-not (Test-Path -LiteralPath $llamaServer -PathType Leaf)) {
    $missingLlmAssets += $llamaServer
}
if (-not (Test-Path -LiteralPath $llmModel -PathType Leaf)) {
    $missingLlmAssets += $llmModel
}

if ($missingLlmAssets.Count -eq 0) {
    $services += @{
        Name = "Local LLM (llama-server, 8080)"
        Directory = $repositoryRoot
        Executable = $llamaServer
        Arguments = @(
            "-m", $llmModel,
            "--n-gpu-layers", "99",
            "-c", "8192",
            "--port", "8080",
            "--parallel", "2"
        )
        Port = 8080
    }
} else {
    Write-Warning "Local LLM will not start; missing asset(s): $($missingLlmAssets -join ', '). Set LLM_MODEL_PATH if the model is elsewhere. Live lyric translations will be unavailable without a reachable LLM."
}

$services += @(
    @{
        Name = "Main BEACH, PLEASE! API (8000)"
        Directory = $mainBackend
        Executable = $mainPython
        Arguments = @("run.py")
        Port = 8000
    },
    @{
        Name = "Festival Crowd Intelligence (8001)"
        Directory = $fciBackend
        Executable = $fciPython
        Arguments = @("-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8001")
        Port = 8001
    },
    @{
        Name = "Live Lyrics API (8090)"
        Directory = $lyricsBackend
        Executable = $lyricsPython
        Arguments = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8090")
        Port = 8090
    },
    @{
        Name = "Next.js webapp (3000)"
        Directory = $desktopWeb
        Executable = $npmCommand.Source
        Arguments = @("run", "dev")
        Port = 3000
    }
)

Write-Host "Repository: $repositoryRoot" -ForegroundColor Cyan
Write-Host "Starting services in separate PowerShell windows. Close a service window to stop that service."

foreach ($service in $services) {
    if (Test-PortListening -Port $service.Port) {
        Write-Warning "Port $($service.Port) is already listening; skipping $($service.Name). Verify the existing service is the one you want."
        continue
    }

    $command = New-ServiceCommand `
        -Executable $service.Executable `
        -Arguments $service.Arguments

    if ($PSCmdlet.ShouldProcess($service.Name, "Open a PowerShell service window")) {
        $process = Start-ServiceTerminal `
            -Name $service.Name `
            -WorkingDirectory $service.Directory `
            -Command $command `
            -PowerShellExecutable $powerShellCommand.Source
        Write-Host "Started $($service.Name) (PowerShell PID $($process.Id))."
    }
}

Write-Host ""
Write-Host "Webapp:       http://localhost:3000"
Write-Host "Main API:     http://localhost:8000/health"
Write-Host "FCI API:      http://localhost:8001/api/health"
Write-Host "Local LLM:    http://localhost:8080/health"
Write-Host "Live Lyrics:  http://localhost:8090/healthz"
Write-Host "The local LLM uses llama.cpp's llama-server (not Ollama). This script does not install dependencies or launch the mobile app."
