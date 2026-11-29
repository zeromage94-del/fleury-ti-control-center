"""Catálogo fechado Winget: nenhuma URL, comando ou script é aceito do cliente.
As permissões efetivas e bloqueios corporativos do Windows são respeitados.
"""
import re

CATALOG = (
    ('7zip', '7-Zip', '7zip.7zip', 'Arquivos e PDF', 'Arquivos compactados'),
    ('notepadpp', 'Notepad++', 'Notepad++.Notepad++', 'Produtividade', 'Editor de texto'),
    ('firefox', 'Mozilla Firefox', 'Mozilla.Firefox', 'Navegadores', 'Navegador'),
    ('chrome', 'Google Chrome', 'Google.Chrome', 'Navegadores', 'Navegador'),
    ('vscode', 'Visual Studio Code', 'Microsoft.VisualStudioCode', 'TI e desenvolvimento', 'Editor de código'),
    ('git', 'Git for Windows', 'Git.Git', 'TI e desenvolvimento', 'Controle de versão'),
    ('powertoys', 'Microsoft PowerToys', 'Microsoft.PowerToys', 'Utilitários', 'Ferramentas Microsoft'),
    ('sumatra', 'Sumatra PDF', 'SumatraPDF.SumatraPDF', 'Arquivos e PDF', 'Leitor de PDF'),
    ('vlc', 'VLC Media Player', 'VideoLAN.VLC', 'Produtividade', 'Reprodutor de mídia'),
    ('terminal', 'Windows Terminal', 'Microsoft.WindowsTerminal', 'TI e desenvolvimento', 'Terminal Microsoft'),
    ('libreoffice', 'LibreOffice', 'TheDocumentFoundation.LibreOffice', 'Produtividade', 'Suíte de escritório'),
    ('keepass', 'KeePass', 'DominikReichl.KeePass', 'Utilitários', 'Cofre local de senhas'),
    ('brave', 'Brave', 'Brave.Brave', 'Navegadores', 'Navegador'),
    ('edge', 'Microsoft Edge', 'Microsoft.Edge', 'Navegadores', 'Navegador Microsoft'),
    ('firefoxesr', 'Firefox ESR', 'Mozilla.Firefox.ESR', 'Navegadores', 'Versão de suporte estendido'),
    ('vivaldi', 'Vivaldi', 'Vivaldi.Vivaldi', 'Navegadores', 'Navegador'),
    ('opera', 'Opera', 'Opera.Opera', 'Navegadores', 'Navegador'),
    ('chromium', 'Chromium', 'Hibbiki.Chromium', 'Navegadores', 'Navegador livre'),
    ('teams', 'Microsoft Teams', 'Microsoft.Teams', 'Comunicação', 'Comunicação corporativa'),
    ('zoom', 'Zoom', 'Zoom.Zoom', 'Comunicação', 'Videoconferência'),
    ('discord', 'Discord', 'Discord.Discord', 'Comunicação', 'Mensagens e chamadas'),
    ('slack', 'Slack', 'SlackTechnologies.Slack', 'Comunicação', 'Mensageria corporativa'),
    ('thunderbird', 'Thunderbird', 'Mozilla.Thunderbird', 'Comunicação', 'E-mail desktop'),
    ('telegram', 'Telegram Desktop', 'Telegram.TelegramDesktop', 'Comunicação', 'Mensageria'),
    ('python', 'Python 3', 'Python.Python.3.13', 'Desenvolvimento', 'Ambiente Python'),
    ('node', 'Node.js LTS', 'OpenJS.NodeJS.LTS', 'Desenvolvimento', 'JavaScript'),
    ('githubdesktop', 'GitHub Desktop', 'GitHub.GitHubDesktop', 'Desenvolvimento', 'Cliente Git'),
    ('githubcli', 'GitHub CLI', 'GitHub.cli', 'Desenvolvimento', 'CLI GitHub'),
    ('docker', 'Docker Desktop', 'Docker.DockerDesktop', 'Desenvolvimento', 'Contêineres'),
    ('postman', 'Postman', 'Postman.Postman', 'Desenvolvimento', 'Cliente API'),
    ('powershell', 'PowerShell 7', 'Microsoft.PowerShell', 'Desenvolvimento', 'Shell moderna'),
    ('cmake', 'CMake', 'Kitware.CMake', 'Desenvolvimento', 'Ferramentas de build'),
    ('neovim', 'Neovim', 'Neovim.Neovim', 'Desenvolvimento', 'Editor terminal'),
    ('obsidian', 'Obsidian', 'Obsidian.Obsidian', 'Documentos', 'Notas locais'),
    ('acrobat', 'Adobe Acrobat Reader', 'Adobe.Acrobat.Reader.64-bit', 'Documentos', 'Leitor PDF'),
    ('foxit', 'Foxit PDF Reader', 'Foxit.FoxitReader', 'Documentos', 'Leitor PDF'),
    ('pdf24', 'PDF24 Creator', 'geeksoftwareGmbH.PDF24Creator', 'Documentos', 'Ferramentas PDF'),
    ('joplin', 'Joplin', 'Joplin.Joplin', 'Documentos', 'Notas'),
    ('everything', 'Everything Search', 'voidtools.Everything', 'Ferramentas Microsoft e TI', 'Localizar arquivos'),
    ('process-explorer', 'Process Explorer', 'Microsoft.Sysinternals.ProcessExplorer', 'Ferramentas Microsoft e TI', 'Análise de processos'),
    ('autoruns', 'Autoruns', 'Microsoft.Sysinternals.Autoruns', 'Ferramentas Microsoft e TI', 'Itens de inicialização'),
    ('procmon', 'Process Monitor', 'Microsoft.Sysinternals.ProcessMonitor', 'Ferramentas Microsoft e TI', 'Diagnóstico avançado'),
    ('winscp', 'WinSCP', 'WinSCP.WinSCP', 'Ferramentas Microsoft e TI', 'Transferência segura'),
    ('putty', 'PuTTY', 'PuTTY.PuTTY', 'Ferramentas Microsoft e TI', 'Cliente SSH'),
    ('wireshark', 'Wireshark', 'WiresharkFoundation.Wireshark', 'Ferramentas Microsoft e TI', 'Analisador de rede'),
    ('audacity', 'Audacity', 'Audacity.Audacity', 'Multimídia', 'Editor de áudio'),
    ('obs', 'OBS Studio', 'OBSProject.OBSStudio', 'Multimídia', 'Captura e gravação'),

)
_BY_KEY = {x[0]: x for x in CATALOG}


def catalog():
    return [dict(key=key, name=name, winget_id=app_id, category=cat, description=desc, scope='machine', scope_note='Requer instalador com suporte por máquina')
            for key, name, app_id, cat, desc in CATALOG]


def validate_packages(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 20:
        raise ValueError('Selecione de 1 a 20 programas por vez.')
    if any(not isinstance(x, str) or not re.fullmatch(r'[a-z0-9_-]{1,40}', x) for x in items):
        raise ValueError('Identificador de programa inválido.')
    if len(set(items)) != len(items) or any(k not in _BY_KEY for k in items):
        raise ValueError('Um ou mais programas não pertencem ao catálogo autorizado.')
    return [_BY_KEY[x][2] for x in items]


# Execução silenciosa com privilégios existentes; escopo obrigatório por máquina.
INSTALL_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$packages=@($cfg.packages)
if($packages.Count -lt 1 -or $packages.Count -gt 20){throw 'Quantidade não permitida.'}
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if(-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'A identidade WinRM não possui privilégios administrativos. Não haverá elevação automática.'}
$winget=$null
$candidate=Get-ChildItem -Path "$env:ProgramFiles\WindowsApps\Microsoft.DesktopAppInstaller_*__8wekyb3d8bbwe\winget.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
if($candidate -and $candidate.Length -gt 0){$winget=$candidate.FullName}
if(-not $winget){
 $w=Get-Command winget.exe -ErrorAction SilentlyContinue
 if($w -and $w.Source){$winget=$w.Source}
}
if(-not $winget){throw 'WinGet indisponível no contexto WinRM. Instale o App Installer (DesktopAppInstaller) compatível; nenhum bypass será aplicado.'}
$done=@()
foreach($id in $packages){
 if([string]$id -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]{2,100}$'){throw 'ID inválido.'}
 $prevEAP=$ErrorActionPreference
 $ErrorActionPreference='Continue'
 try{
  $rawLines=@(& $winget install --id ([string]$id) --exact --source winget --scope machine --silent --disable-interactivity --accept-source-agreements --accept-package-agreements 2>&1 | ForEach-Object { "$_" })
  $code=$LASTEXITCODE
 }finally{
  $ErrorActionPreference=$prevEAP
 }
 $cleanLines=@($rawLines | ForEach-Object { (($_ -replace '\x1b\[[0-9;]*[A-Za-z]','') -split "`r")[-1].Trim() } | Where-Object { $_ -and $_ -notmatch '^[\\|/-]$' })
 $message=($cleanLines -join "`n").Trim()
 if($message.Length -gt 1000){$message=$message.Substring($message.Length-1000)}
 $desc=switch($code){
  0 {'Instalado com sucesso'}
  3010 {'Instalado; reinicialização necessária'}
  -1978335189 {'Já instalado e atualizado na máquina'}
  -1978335135 {'Já instalado na máquina'}
  -1978335215 {'Pacote sem instalador compatível com escopo machine'}
  -1978335212 {'Pacote não encontrado na fonte WinGet'}
  default {'Consulte Código de Saída e Resultado'}
 }
 $done+=[PSCustomObject]@{Pacote=[string]$id;CodigoSaida=$code;StatusDescricao=$desc;Escopo='machine';ReinicioNecessario=($code -eq 3010);Resultado=$message}
}
[PSCustomObject]@{Computador=$env:COMPUTERNAME;Escopo='machine';Instalacoes=$done;Observacao='Sem fallback para usuário. Pacotes sem instalador por máquina falham explicitamente. Não configura preferências individuais nem reinicia a estação.'}
'''

# Leitura técnica baseada em dados: nunca desabilita SysMain, Search, antivírus ou Update.
DISK_GUIDED_PS = r'''param($json)
$ErrorActionPreference='Stop'
$os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
$vol=Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$env:SystemDrive'" -ErrorAction Stop
$rawDrives=@(Get-PhysicalDisk -ErrorAction SilentlyContinue)
$drives=@($rawDrives | Select-Object FriendlyName,@{N='MediaType';E={[string]$_.MediaType}},@{N='HealthStatus';E={[string]$_.HealthStatus}},@{N='OperationalStatus';E={[string]$_.OperationalStatus}})
$measure=@(Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -ErrorAction SilentlyContinue | Where-Object {$_.Name -ne '_Total'} | Select-Object -First 6 Name,PercentIdleTime,AvgDiskQueueLength,DiskBytesPersec)
$errors=@(Get-WinEvent -FilterHashtable @{LogName='System';Level=2;StartTime=(Get-Date).AddDays(-3)} -MaxEvents 100 -ErrorAction SilentlyContinue | Where-Object {$_.ProviderName -match 'disk|stor|nvme|ntfs|volmgr'} | Select-Object -First 8 @{N='TimeCreated';E={if($_.TimeCreated){$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')}else{''}}},ProviderName,Id,Message)
$recommend=New-Object 'System.Collections.Generic.List[string]'
$free=if([double]$vol.Size -gt 0){[math]::Round(([double]$vol.FreeSpace/[double]$vol.Size)*100,1)}else{0}
if($free -lt 12){ $recommend.Add('Espaço livre baixo: limpar TEMP antigo e investigar capacidade; não apagar dados do laboratório.') }
if(@($rawDrives | Where-Object {$_.HealthStatus -and [string]$_.HealthStatus -ne 'Healthy'}).Count -gt 0 -or $errors.Count -gt 0){$recommend.Add('Possível problema físico ou de I/O: abrir chamado de hardware e garantir backup antes de reparos.')}
if(@($rawDrives | Where-Object {[string]$_.MediaType -eq 'HDD'}).Count -gt 0){$recommend.Add('Disco mecânico identificado: avaliar migração para SSD conforme política da TI.')}
if($recommend.Count -eq 0){$recommend.Add('Correlacionar os processos e o monitor de recursos com o horário da lentidão; evite alterar serviços sem evidências.')}
[PSCustomObject]@{Computador=$env:COMPUTERNAME; SO=$os.Caption; EspacoLivrePorcento=$free; Armazenamento=$drives; Amostras=$measure; EventosDisco=$errors; Recomendacoes=@($recommend.ToArray()); Nota='Diagnóstico somente leitura; não é reparo universal para disco 100%.'}
'''


UNINSTALL_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$packages=@($cfg.packages)
if($packages.Count -lt 1 -or $packages.Count -gt 20){throw 'Quantidade não permitida.'}
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if(-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'A identidade WinRM não possui privilégios administrativos. Não haverá elevação automática.'}
$winget=$null
$candidate=Get-ChildItem -Path "$env:ProgramFiles\WindowsApps\Microsoft.DesktopAppInstaller_*__8wekyb3d8bbwe\winget.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
if($candidate -and $candidate.Length -gt 0){$winget=$candidate.FullName}
if(-not $winget){
 $w=Get-Command winget.exe -ErrorAction SilentlyContinue
 if($w -and $w.Source){$winget=$w.Source}
}
if(-not $winget){throw 'WinGet indisponível no contexto WinRM. Instale o App Installer (DesktopAppInstaller) compatível; nenhum bypass será aplicado.'}
$done=@()
foreach($id in $packages){
 if([string]$id -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]{2,100}$'){throw 'ID inválido.'}
 $prevEAP=$ErrorActionPreference
 $ErrorActionPreference='Continue'
 try{
  $rawLines=@(& $winget uninstall --id ([string]$id) --exact --source winget --scope machine --all-versions --silent --disable-interactivity --accept-source-agreements 2>&1 | ForEach-Object { "$_" })
  $code=$LASTEXITCODE
 }finally{
  $ErrorActionPreference=$prevEAP
 }
 $cleanLines=@($rawLines | ForEach-Object { (($_ -replace '\x1b\[[0-9;]*[A-Za-z]','') -split "`r")[-1].Trim() } | Where-Object { $_ -and $_ -notmatch '^[\\|/-]$' })
 $message=($cleanLines -join "`n").Trim()
 if($message.Length -gt 1000){$message=$message.Substring($message.Length-1000)}
 $desc=switch($code){
  0 {'Desinstalado com sucesso'}
  3010 {'Desinstalado; reinicialização necessária'}
  -1978335212 {'Pacote não encontrado no escopo machine'}
  default {'Consulte Código de Saída e Resultado'}
 }
 $done+=[PSCustomObject]@{Pacote=[string]$id;CodigoSaida=$code;StatusDescricao=$desc;Escopo='machine';ReinicioNecessario=($code -eq 3010);Resultado=$message}
}
[PSCustomObject]@{Computador=$env:COMPUTERNAME;Escopo='machine';Desinstalacoes=$done;Observacao='Remove instalações por máquina. Instalações individuais em outros perfis permanecem; não executa como outros usuários nem apaga seus arquivos.'}
'''

INVENTORY_PS = r"""
$ErrorActionPreference='Stop'
$machine=@('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*')
$apps=@(Get-ItemProperty $machine -ErrorAction SilentlyContinue | Where-Object {$_.DisplayName} | Sort-Object DisplayName -Unique | Select-Object DisplayName,DisplayVersion,Publisher,@{N='Escopo';E={'machine'}})
$profiles=@(Get-CimInstance Win32_UserProfile | Where-Object {-not $_.Special} | Select-Object SID,Loaded)
[PSCustomObject]@{Computador=$env:COMPUTERNAME;AplicativosPorMaquina=$apps;Perfis=$profiles;Nota='Inventário por máquina; apps instalados individualmente em perfis não são alterados. Não carrega hives nem acessa arquivos pessoais.'}
"""
