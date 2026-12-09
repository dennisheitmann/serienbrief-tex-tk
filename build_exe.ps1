# Baut die Einzeldatei ./dist/serienbrief-tk.exe mit PyInstaller.
# Aufruf: powershell -ExecutionPolicy Bypass -File tk\build_exe.ps1
$ErrorActionPreference = "Stop"
$tkOrdner = $PSScriptRoot
Set-Location $tkOrdner

$python = Join-Path $tkOrdner ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Build-Umgebung wird angelegt ..."
    python -m venv (Join-Path $tkOrdner ".venv")
    if ($LASTEXITCODE -ne 0) { Write-Error "Die Build-Umgebung konnte nicht angelegt werden."; exit 1 }
}

Write-Host "Abhaengigkeiten werden installiert ..."
& $python -m pip install --quiet -r requirements-tk-dev.txt
if ($LASTEXITCODE -ne 0) { Write-Error "pip install ist fehlgeschlagen (Code $LASTEXITCODE)."; exit 1 }

# MiKTeX liegt im PATH. Ohne diesen Schritt nimmt PyInstaller DLLs aus dem MiKTeX-Ordner ins Paket.
# Die Eintraege werden nur fuer den Build-Lauf entfernt und danach wiederhergestellt.
$pfadVorher = $env:PATH
$env:PATH = (($env:PATH -split ';') | Where-Object { $_ -and ($_ -notmatch 'MiKTeX') }) -join ';'
Write-Host "PyInstaller laeuft (MiKTeX-Eintraege aus dem PATH ausgeblendet) ..."
try {
    & $python -m PyInstaller --noconfirm --onefile --windowed `
        --name serienbrief-tk `
        --collect-all pypdfium2 `
        --distpath (Join-Path $tkOrdner "dist") `
        --workpath (Join-Path $tkOrdner "build") `
        --specpath (Join-Path $tkOrdner "build") `
        (Join-Path $tkOrdner "serienbrief_tk_start.py")
    $buildCode = $LASTEXITCODE
} finally {
    $env:PATH = $pfadVorher
}
if ($buildCode -ne 0) {
    Write-Error "PyInstaller ist fehlgeschlagen (Code $buildCode). Die Ausgabe oben nennt die Ursache."
    exit 1
}

$exe = Join-Path $tkOrdner "dist\serienbrief-tk.exe"
if (-not (Test-Path $exe)) {
    Write-Error "Die Datei $exe wurde nicht erzeugt."
    exit 1
}
Write-Host ("Fertig: {0} ({1:N1} MB)" -f $exe, ((Get-Item $exe).Length / 1MB))
exit 0
