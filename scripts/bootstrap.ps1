param([string]$Python = "3.11")

$ErrorActionPreference = "Stop"
py -$Python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.lock
& .\.venv\Scripts\python.exe -m pip install -e . --no-deps
