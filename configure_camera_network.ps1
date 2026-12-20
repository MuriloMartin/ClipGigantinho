
param(
    [string]$InterfaceAlias = "Ethernet",
    [string]$LocalIP = "192.168.1.10",
    [int]$PrefixLength = 24,
    [string[]]$CameraIPs = @("192.168.1.108", "192.168.1.109"),
    [switch]$RestoreDhcp
)

$currentIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($currentIdentity)
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    $forwardedArgs = @()

    foreach ($entry in $PSBoundParameters.GetEnumerator()) {
        $key = $entry.Key
        $value = $entry.Value

        if ($value -is [System.Management.Automation.SwitchParameter]) {
            if ($value.IsPresent) {
                $forwardedArgs += "-$key"
            }
            continue
        }

        if ($value -is [System.Array]) {
            foreach ($item in $value) {
                $forwardedArgs += "-$key"
                $forwardedArgs += "$item"
            }
            continue
        }

        $forwardedArgs += "-$key"
        $forwardedArgs += "$value"
    }

    $argList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $PSCommandPath) + $forwardedArgs
    Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList $argList
    exit 0
}


$ErrorActionPreference = "Stop"

$adapter = Get-NetAdapter -Name $InterfaceAlias -ErrorAction SilentlyContinue
if (-not $adapter) {
    Write-Error "Interface '$InterfaceAlias' nao encontrada. Use Get-NetAdapter para ver os nomes validos."
    exit 1
}

if ($RestoreDhcp) {
    Write-Host "[INFO] Restaurando DHCP em '$InterfaceAlias'..."
    Set-NetIPInterface -InterfaceAlias $InterfaceAlias -AddressFamily IPv4 -Dhcp Enabled
    Set-DnsClientServerAddress -InterfaceAlias $InterfaceAlias -ResetServerAddresses
    ipconfig /renew | Out-Null

    Write-Host "[OK] DHCP restaurado."
    Get-NetIPConfiguration -InterfaceAlias $InterfaceAlias |
        Format-List InterfaceAlias, IPv4Address, IPv4DefaultGateway
    exit 0
}

Write-Host "[INFO] Limpando IPv4 atual da interface '$InterfaceAlias'..."
Get-NetIPAddress -InterfaceAlias $InterfaceAlias -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue

Write-Host "[INFO] Aplicando IP estatico $LocalIP/$PrefixLength na interface '$InterfaceAlias'..."
New-NetIPAddress -InterfaceAlias $InterfaceAlias -IPAddress $LocalIP -PrefixLength $PrefixLength | Out-Null

Write-Host "[OK] Configuracao aplicada."
Get-NetIPConfiguration -InterfaceAlias $InterfaceAlias |
    Format-List InterfaceAlias, IPv4Address, IPv4DefaultGateway

Write-Host "`n[INFO] Testando portas nas cameras..."
$ports = @(80, 443, 554)

foreach ($camera in $CameraIPs) {
    Write-Host "`nCamera: $camera"
    foreach ($port in $ports) {
        $result = Test-NetConnection -ComputerName $camera -Port $port -WarningAction SilentlyContinue
        $status = if ($result.TcpTestSucceeded) { "ABERTA" } else { "fechada/sem resposta" }
        Write-Host ("  Porta {0}: {1}" -f $port, $status)
    }
}

Write-Host "`n[INFO] Tente abrir no navegador:"
foreach ($camera in $CameraIPs) {
    Write-Host "  http://$camera"
    Write-Host "  https://$camera"
}

Write-Host "`n[DICA] Para voltar ao DHCP depois, execute:"
Write-Host "  .\configure_camera_network.ps1 -InterfaceAlias '$InterfaceAlias' -RestoreDhcp"
