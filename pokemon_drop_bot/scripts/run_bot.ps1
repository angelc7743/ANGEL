Set-Location $PSScriptRoot\..

if (-not (Test-Path .venv)) {
    py -m venv .venv
}

. .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium
python main.py
