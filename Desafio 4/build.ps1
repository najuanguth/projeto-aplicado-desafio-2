$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    python -m PyInstaller --noconfirm --onefile --windowed --name Schulz_Calibracao --add-data '03_banco.sql:.' 07_gerador_certificado.py
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o executável.' }
} finally {
    Pop-Location
}
