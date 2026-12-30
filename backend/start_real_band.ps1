$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
python -c "import bleak, fastapi, uvicorn, scipy"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Install dependencies in your Python environment: python -m pip install -r requirements.txt"
    exit 1
}
python -m uvicorn app.main:app --host 127.0.0.1 --port 8005
