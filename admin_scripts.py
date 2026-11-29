"""Consultas de suporte inspiradas nas categorias do artigo Vicarius.
Implementação própria; não importa nem executa código de páginas externas.
"""
SCRIPTS = {
    'accounts': ('Contas locais', r"Get-LocalUser | Select-Object Name,Enabled,@{N='LastLogon';E={if($_.LastLogon){$_.LastLogon.ToString('yyyy-MM-dd HH:mm:ss')}else{''}}},PasswordRequired"),
    'security': ('Proteções do Windows', r"$mp=$null; try{ $mp=Get-MpComputerStatus -ErrorAction Stop | Select-Object AntivirusEnabled,RealTimeProtectionEnabled,@{N='AntivirusSignatureLastUpdated';E={if($_.AntivirusSignatureLastUpdated){$_.AntivirusSignatureLastUpdated.ToString('yyyy-MM-dd HH:mm:ss')}else{''}}} }catch{}; if($mp){$mp}else{ $av=@(Get-CimInstance -Namespace root\SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue | Select-Object displayName,productState); [PSCustomObject]@{DefenderAtivo=$false;Aviso='Windows Defender indisponível; verifique antivírus/EDR corporativo.';ProdutosSeguranca=$av} }"),
    'firewall': ('Perfis de firewall', r"Get-NetFirewallProfile -ErrorAction Stop | Select-Object Name,@{N='Enabled';E={[bool]$_.Enabled}},@{N='DefaultInboundAction';E={[string]$_.DefaultInboundAction}},@{N='DefaultOutboundAction';E={[string]$_.DefaultOutboundAction}}"),
    'events': ('Erros recentes do sistema', r"@(Get-WinEvent -FilterHashtable @{LogName='System';Level=2;StartTime=(Get-Date).AddDays(-2)} -MaxEvents 30 -ErrorAction SilentlyContinue | Select-Object @{N='TimeCreated';E={if($_.TimeCreated){$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')}else{''}}},ProviderName,Id,Message)"),
    'backup': ('Histórico Windows Backup', r"@(Get-WinEvent -LogName 'Microsoft-Windows-Backup' -MaxEvents 15 -ErrorAction SilentlyContinue | Select-Object @{N='TimeCreated';E={if($_.TimeCreated){$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')}else{''}}},Id,LevelDisplayName,Message)"),
    'reboot': ('Estado de reinicialização', r"$os=Get-CimInstance Win32_OperatingSystem; [PSCustomObject]@{UltimoBoot=($os.LastBootUpTime.ToString('yyyy-MM-dd HH:mm:ss'));ReinicioPendente=((Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'))}"),
}


def catalog():
    return [{'key': key, 'name': value[0], 'read_only': True} for key, value in SCRIPTS.items()]


def body(key):
    if not isinstance(key, str) or key not in SCRIPTS:
        raise ValueError('Script não permitido.')
    return "$ErrorActionPreference='Stop'; " + SCRIPTS[key][1]
