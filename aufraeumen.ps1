# Aufräumskript der Tk-Variante
#
# Trockenlauf (löscht nichts, Standard):
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\aufraeumen.ps1
# Tatsächlich löschen:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\aufraeumen.ps1 -Ausfuehren
#
# Immer entfernt: .venv/, build/, *.spec, .pytest_cache/, .hypothesis/ und alle __pycache__-Ordner sowie *.pyc.
# -MitExe: entfernt zusätzlich dist/ mit serienbrief-tk.exe.
#
# Nie entfernt: Quellcode, tests/ (außer __pycache__), tests/referenz/, requirements-*.txt,
# pytest.ini, README.md, .gitignore, build_exe.ps1, aufraeumen.ps1, serienbrief_tk_start.py.
param(
    [switch]$Ausfuehren,
    [switch]$MitExe
)

$ErrorActionPreference = 'Stop'

$tkWurzel = [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
$praefix = $tkWurzel + '\'

# Gegenstücke aus dem Quelltext. Ohne sie bricht das Skript ab, damit es nie im falschen Ordner läuft.
$pflichtDateien = @('serienbrief_tk_start.py', 'pytest.ini', 'build_exe.ps1')

function Fehler([string]$text) {
    Write-Host "FEHLER: $text" -ForegroundColor Red
    exit 1
}

function Relativ([string]$vollerPfad) {
    return $vollerPfad.Substring($praefix.Length)
}

function Pruefe-Innerhalb([string]$vollerPfad) {
    if (-not $vollerPfad.StartsWith($praefix, [StringComparison]::OrdinalIgnoreCase)) {
        Fehler "Pfad liegt außerhalb von tk/: $vollerPfad. Es wurde nichts gelöscht."
    }
}

function Ist-Verknuepfung($objekt) {
    return [bool]($objekt.Attributes -band [IO.FileAttributes]::ReparsePoint)
}

# Liefert alle Einträge unterhalb eines Ordners. Verknüpfungen werden aufgeführt, aber nicht betreten.
function Alle-Eintraege([string]$ordner) {
    $ergebnis = New-Object System.Collections.Generic.List[object]
    # Ist der Ordner selbst eine Verknüpfung, wird er nicht betreten, auch nicht als Wurzel.
    if (Ist-Verknuepfung (Get-Item -LiteralPath $ordner -Force)) { return $ergebnis.ToArray() }
    $stapel = New-Object System.Collections.Generic.Stack[string]
    $stapel.Push($ordner)
    while ($stapel.Count -gt 0) {
        $aktuell = $stapel.Pop()
        foreach ($c in @(Get-ChildItem -LiteralPath $aktuell -Force -ErrorAction SilentlyContinue)) {
            $ergebnis.Add($c)
            if ($c.PSIsContainer -and -not (Ist-Verknuepfung $c)) { $stapel.Push($c.FullName) }
        }
    }
    return $ergebnis.ToArray()
}

function Groesse([string]$vollerPfad) {
    $objekt = Get-Item -LiteralPath $vollerPfad -Force
    if (-not $objekt.PSIsContainer) { return [int64]$objekt.Length }
    $summe = [int64]0
    foreach ($c in @(Alle-Eintraege $vollerPfad)) {
        if (-not $c.PSIsContainer) { $summe += [int64]$c.Length }
    }
    return $summe
}

foreach ($datei in $pflichtDateien) {
    if (-not (Test-Path -LiteralPath (Join-Path $tkWurzel $datei) -PathType Leaf)) {
        Fehler "$datei wurde im Ordner $tkWurzel nicht gefunden. Das Skript muss in tk/ liegen."
    }
}

# 1. Kandidaten sammeln
$kandidaten = New-Object System.Collections.Generic.List[string]
foreach ($name in @('.venv', 'build', '.pytest_cache', '.hypothesis')) {
    $p = Join-Path $tkWurzel $name
    if (Test-Path -LiteralPath $p -PathType Container) { $kandidaten.Add($p) }
}
if ($MitExe) {
    $p = Join-Path $tkWurzel 'dist'
    if (Test-Path -LiteralPath $p -PathType Container) { $kandidaten.Add($p) }
}
foreach ($spec in @(Get-ChildItem -LiteralPath $tkWurzel -Filter '*.spec' -File -Force)) {
    $kandidaten.Add($spec.FullName)
}
$alle = @(Alle-Eintraege $tkWurzel)
foreach ($c in $alle) {
    if ($c.PSIsContainer -and $c.Name -eq '__pycache__') {
        $kandidaten.Add($c.FullName)
    } elseif (-not $c.PSIsContainer -and $c.Extension -eq '.pyc') {
        $kandidaten.Add($c.FullName)
    }
}

# 2. Doppelte entfernen und Einträge streichen, die in einem anderen Löschziel liegen
$eindeutig = @($kandidaten | Sort-Object -Unique)
$verzeichnisse = @($eindeutig | Where-Object { Test-Path -LiteralPath $_ -PathType Container })
$ziele = New-Object System.Collections.Generic.List[string]
foreach ($p in $eindeutig) {
    Pruefe-Innerhalb $p
    $inVerzeichnis = $false
    foreach ($v in $verzeichnisse) {
        if ($v -ne $p -and $p.StartsWith($v + '\', [StringComparison]::OrdinalIgnoreCase)) { $inVerzeichnis = $true; break }
    }
    if (-not $inVerzeichnis) { $ziele.Add($p) }
}

# 3. Ausgabe
$eintraege = @(foreach ($p in @($ziele | Sort-Object)) {
    [pscustomobject]@{
        Pfad      = $p
        Relativ   = (Relativ $p)
        IstOrdner = (Test-Path -LiteralPath $p -PathType Container)
        Bytes     = (Groesse $p)
    }
})
$gesamtBytes = [int64](@($eintraege | Measure-Object -Property Bytes -Sum).Sum)

Write-Host ''
Write-Host "Tk-Ordner: $tkWurzel"
if ($Ausfuehren) { Write-Host 'Modus: Löschen (-Ausfuehren)' } else { Write-Host 'Modus: Trockenlauf (es wird nichts gelöscht)' }
Write-Host ''

if ($eintraege.Count -eq 0) {
    Write-Host 'Es gibt nichts aufzuräumen.'
} else {
    Write-Host "Anzahl: $($eintraege.Count) Einträge"
    foreach ($e in $eintraege) {
        $art = 'Datei'
        if ($e.IstOrdner) { $art = 'Ordner' }
        Write-Host "  [$art] $($e.Relativ)"
    }
    Write-Host ''
    Write-Host ('Gesamtgröße: {0:N2} MB' -f ($gesamtBytes / 1MB))
}

# 4. Löschen (nur mit -Ausfuehren). Jeder Eintrag wird einzeln geprüft.
$fehlerListe = New-Object System.Collections.Generic.List[string]
$geloeschtAnzahl = 0
$geloeschtBytes = [int64]0
if ($Ausfuehren) {
    foreach ($e in $eintraege) {
        $voll = $e.Pfad
        Pruefe-Innerhalb $voll
        if (-not (Test-Path -LiteralPath $voll)) { continue }
        try {
            if ($e.IstOrdner) {
                $objekt = Get-Item -LiteralPath $voll -Force
                if (Ist-Verknuepfung $objekt) {
                    # Nur die Verknüpfung selbst entfernen, nicht rekursiv in das Ziel hinein.
                    [IO.Directory]::Delete($voll, $false)
                    $geloeschtAnzahl++
                    continue
                }
                # Ordner mit Verknüpfung darin wird nicht angefasst. -Recurse könnte in das Ziel laufen.
                $verknuepft = @(Alle-Eintraege $voll | Where-Object { Ist-Verknuepfung $_ })
                if ($verknuepft.Count -gt 0) {
                    $fehlerListe.Add("$($e.Relativ): enthält eine Verknüpfung, nicht gelöscht.")
                    continue
                }
                Remove-Item -LiteralPath $voll -Recurse -Force -ErrorAction Stop
            } else {
                Remove-Item -LiteralPath $voll -Force -ErrorAction Stop
            }
            $geloeschtAnzahl++
            $geloeschtBytes += $e.Bytes
        } catch {
            $fehlerListe.Add("$($e.Relativ): $($_.Exception.Message)")
        }
    }
}

Write-Host ''
if ($Ausfuehren) {
    Write-Host ('Gelöscht: {0} von {1} Einträgen, ca. {2:N2} MB.' -f $geloeschtAnzahl, $eintraege.Count, ($geloeschtBytes / 1MB))
    if ($fehlerListe.Count -eq 0) {
        Write-Host 'ERGEBNIS: GELÖSCHT. Die oben aufgelisteten Einträge wurden entfernt.'
    } else {
        Write-Host 'ERGEBNIS: TEILWEISE GELÖSCHT. Die folgenden Einträge konnten nicht gelöscht werden.'
    }
} else {
    Write-Host 'ERGEBNIS: TROCKENLAUF. Es wurde nichts gelöscht. Zum Löschen mit -Ausfuehren starten.'
}

if ($fehlerListe.Count -gt 0) {
    Write-Host ''
    Write-Host "Fehler ($($fehlerListe.Count)):" -ForegroundColor Red
    foreach ($f in $fehlerListe) { Write-Host "  $f" -ForegroundColor Red }
    exit 1
}
exit 0
