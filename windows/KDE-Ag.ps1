$ErrorActionPreference='Stop'
$program=Join-Path $PSScriptRoot "ScreenWeave.exe"
if(!(Test-Path -LiteralPath $program)){$program=Join-Path $PSScriptRoot "bin\ScreenWeave.exe"}
if(!(Test-Path -LiteralPath $program)){throw 'Uygulama bulunamadi'}
$state=Join-Path $env:LOCALAPPDATA 'EkranKarart'
$local=(Get-Content (Join-Path $state 'bind.txt')).Trim()
$peer=(Get-Content (Join-Path $state 'peer.txt')).Trim()
if(!(Get-NetFirewallRule -Name EkranKarartKDE -ErrorAction SilentlyContinue)){
 New-NetFirewallRule -Name EkranKarartKDE -DisplayName 'ScreenWeave KDE' -Direction Inbound -Action Allow -Program $program -Protocol TCP -LocalPort 49183 -LocalAddress  $local -RemoteAddress  $peer -InterfaceType Wireless -EdgeTraversalPolicy Block
}
