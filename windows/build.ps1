$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $compiler)) {
    $compiler = Join-Path $env:windir 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
}

Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path bin -Force | Out-Null
    Copy-Item -Path wallpapers -Destination bin -Recurse -Force
    $sources = @('Dimmer.cs','Panorama.cs','WallpaperServer.cs','WallpaperMenu.cs','SetupConfig.cs','MouseSharing.cs','DisplayModes.cs','DisplayLayout.cs','SharedVirtualPointer.cs','LayoutSync.cs','ClipboardSync.cs','MouseProtocol.cs','KeyMap.cs','MouseInput.cs','MouseSession.cs','WindowsMouseCapture.cs','WindowsCaptureSession.cs','PairedConnection.cs','/r:System.Security.dll','/r:System.Web.Extensions.dll')
    & $compiler /nologo /codepage:65001 /optimize+ /target:winexe /win32icon:..\assets\screenweave.ico /out:bin\ScreenWeave.exe @sources
    if ($LASTEXITCODE) { throw 'Build failed' }
    & $compiler /nologo /codepage:65001 /main:Tests /out:bin\Tests.exe @sources Tests.cs
    if ($LASTEXITCODE) { throw 'Test compilation failed' }
    & .\bin\Tests.exe
    if ($LASTEXITCODE) { throw 'Tests failed' }
} finally {
    Pop-Location
}
