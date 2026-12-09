# Install Folio on Windows: Python environment, voice models, Start menu entry.
# Usage: powershell -ExecutionPolicy Bypass -File install.ps1 [-Uninstall]
# Folio needs Python 3.11-3.13; uv can supply Python 3.12 itself. FOLIO_PYTHON names an interpreter.
param([switch]$Uninstall)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = '.venv\Scripts\python.exe'

function Find-Python {
    # The full path of the first interpreter that can run Folio, or nothing.
    $candidates = @()
    if ($env:FOLIO_PYTHON) { $candidates += ,@($env:FOLIO_PYTHON) }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($version in '3.13', '3.12', '3.11') { $candidates += ,@('py', "-$version") }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) { $candidates += ,@('python') }
    $ErrorActionPreference = 'Continue'  # an interpreter may complain on its own; its exit code decides
    foreach ($candidate in $candidates) {
        $exe = & $candidate -c 'import sys; print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $exe) {
            & $exe -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)' 2>$null
            if ($LASTEXITCODE -eq 0) { return $exe }
        }
    }
    return $null
}

if ($Uninstall) {
    # Registration needs only the standard library, so any Python can remove it.
    if (-not (Test-Path $python)) { $python = 'python' }
    & $python folio.pyw --unregister
    exit $LASTEXITCODE
}

if (-not (Test-Path $python)) {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv --python 3.12 .venv
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } else {
        $interpreter = Find-Python
        if (-not $interpreter) {
            Write-Error 'Folio needs Python 3.11-3.13. Install uv from https://docs.astral.sh/uv/ and run again, or install Python 3.12 from python.org.'
            exit 1
        }
        & $interpreter -m venv .venv
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    if (-not (Test-Path $python)) {
        Write-Error 'The Python environment could not be created.'
        exit 1
    }
}

if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv pip install --python $python -r requirements.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
# Enable DirectML GPU acceleration on Windows when a hardware GPU is detected; fall back to CPU otherwise.
if ($env:FOLIO_FORCE_CPU -ne '1') {
    $hasGpu = $false
    try {
        $gpus = Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Where-Object {
            $_.Name -and $_.Name -notmatch 'Microsoft Basic Display|Hyper-V|Remote Display|Virtual'
        }
        $hasGpu = ($null -ne $gpus -and @($gpus).Count -gt 0)
    } catch { $hasGpu = $false }
    if ($hasGpu) {
        Write-Host 'GPU detected - installing DirectML ONNX Runtime acceleration...'
        $ErrorActionPreference = 'Continue'
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            uv pip uninstall --python $python onnxruntime
            uv pip install --python $python onnxruntime-directml
            if ($LASTEXITCODE -ne 0) { uv pip install --python $python onnxruntime }
        } else {
            & $python -m pip uninstall -y onnxruntime
            & $python -m pip install onnxruntime-directml
            if ($LASTEXITCODE -ne 0) { & $python -m pip install onnxruntime }
        }
        $ErrorActionPreference = 'Stop'
    }
}
& $python scripts\fetch_models.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python folio.pyw --register
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host 'Folio is installed. Open it from the Start menu or run .\run.bat "book.pdf".'
