param(
    [Parameter(Mandatory=$true)][string]$InputFile,
    [Parameter(Mandatory=$true)][string]$OutputFile,
    [ValidateSet('wps','word')][string]$Engine = 'wps'
)

$ErrorActionPreference = 'Stop'
$program = if ($Engine -eq 'word') { 'Word.Application' } else { 'KWPS.Application' }
$document = $null
$office = New-Object -ComObject $program
try {
    $office.Visible = $false
    $office.DisplayAlerts = 0
    $document = $office.Documents.Open($InputFile, $false, $true, $false)
    $document.ExportAsFixedFormat($OutputFile, 17)
} finally {
    if ($document) {
        try { $document.Close(0) } catch { Write-Warning 'Could not close the report document.' }
    }
    try {
        if ($office.Documents.Count -eq 0) { $office.Quit(0) }
    } catch {
        Write-Warning 'Could not close the report converter.'
    }
}
