$adapter = Get-NetAdapter -Physical |
	Where-Object { $_.Status -eq "Up" -and $_.Name -match "Ethernet" } |
	Select-Object -First 1

if (-not $adapter) {
	$adapter = Get-NetAdapter -Physical |
		Where-Object { $_.Status -eq "Up" } |
		Select-Object -First 1
}

if (-not $adapter) {
	Write-Error "Nenhum adaptador de rede fisico ativo foi encontrado."
	exit 1
}

Get-NetNeighbor -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 |
	Where-Object { $_.State -ne "Unreachable" } |
	Sort-Object IPAddress |
	Format-Table IPAddress, LinkLayerAddress, State -AutoSize