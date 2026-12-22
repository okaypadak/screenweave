$ErrorActionPreference = 'Stop'

Push-Location $PSScriptRoot
try {
    $running = Get-Process -Name 'ScreenWeave' -ErrorAction SilentlyContinue
    if ($running) {
        Write-Host 'Calisan uygulama kapatiliyor...'
        $running | Stop-Process -Force
        $running | Wait-Process -Timeout 10 -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 300
    }

    Write-Host 'Derleniyor ve testler calistiriliyor...'
    & (Join-Path $PSScriptRoot 'build.ps1')

    $exe = Join-Path $PSScriptRoot 'bin\ScreenWeave.exe'
    Write-Host 'Uygulama baslatiliyor...'
    Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe -Parent)
    Write-Host 'Tamamlandi.'
} finally {
    Pop-Location
}
