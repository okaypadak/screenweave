$ErrorActionPreference='Stop'
$program=Join-Path $PSScriptRoot 'ScreenWeave.exe'
if(!(Test-Path -LiteralPath $program)){$program=Join-Path $PSScriptRoot 'bin\ScreenWeave.exe'}
if(!(Test-Path -LiteralPath $program)){throw 'Uygulama bulunamadi'}
$state=Join-Path $env:LOCALAPPDATA 'EkranKarart'
$local=[ipaddress](Get-Content -Raw (Join-Path $state 'bind.txt')).Trim()
$peer=[ipaddress](Get-Content -Raw (Join-Path $state 'peer.txt')).Trim()
$rule=@{
    Direction='Inbound'; Action='Allow'; Enabled='True'; Program=$program
    Protocol='TCP'; LocalPort=47831; LocalAddress=$local.IPAddressToString
    RemoteAddress=$peer.IPAddressToString; InterfaceType='Wireless'; EdgeTraversalPolicy='Block'
}
$existing=Get-NetFirewallRule -PolicyStore PersistentStore -Direction Inbound | Where-Object {
    $_.Name -eq 'EkranKarartKDE' -or ($_.DisplayName -eq 'ScreenWeave KDE' -and
    ($_ | Get-NetFirewallApplicationFilter).Program -eq $program)
}
if($existing){
    foreach($item in $existing){Set-NetFirewallRule -Name $item.Name @rule}
}else{
    New-NetFirewallRule -Name EkranKarartKDE -DisplayName 'ScreenWeave KDE' @rule
}
