"""Scripts PowerShell fixos da Central de Helpdesk (v2.0).

Regras: compatíveis com Windows PowerShell 5.1; parâmetros chegam somente como
JSON em ``param($json)``; nenhum conteúdo do navegador é interpolado em código;
consultas usam ``-ErrorAction SilentlyContinue`` onde a ausência de dados é
normal; alterações validam novamente o parâmetro dentro do próprio script.
Nenhum script desativa antivírus/EDR, firewall, auditoria ou altera políticas.
"""

# Padrões de serviços que nunca são parados/reiniciados pelo aplicativo.
PROTECTED_SERVICES_REGEX = (
    r'^(WinDefend|Sense|MDCoreSvc|WdNisSvc|WdBoot|WdFilter|SecurityHealthService|wscsvc|mpssvc|BFE|'
    r'EventLog|RpcSs|RpcEptMapper|DcomLaunch|LSM|SamSs|Winmgmt|WinRM|Schedule|CryptSvc|gpsvc|'
    r'CSFalconService|SentinelAgent|SentinelStaticEngine|CylanceSvc|CbDefense|carbonblack|'
    r'xagt|TaniumClient|ekrn|SAVService|Sophos.*|McAfee.*|mfe.*|Symantec.*|SepMasterService|'
    r'ccSvcHst|TmListen|ntrtscan|TMBMServer|ds_agent|elastic-agent|elastic-endpoint|'
    r'MsSense|AATPSensor|HealthService|KeyIso|VaultSvc|Netlogon|NTDS|DNS|DHCPServer)$'
)

COMMON_FUNCTIONS = r'''
function FleuryDate($d){ if($d){ try{ return ([datetime]$d).ToString('yyyy-MM-dd HH:mm:ss') }catch{ return [string]$d } } return '' }
function FleuryGB($b){ if($b){ return [math]::Round([double]$b/1GB,1) } return $null }
'''

# --------------------------------------------------------------------------
# Visão geral do computador (dashboard)
# --------------------------------------------------------------------------
OVERVIEW_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
''' + COMMON_FUNCTIONS + r'''
$os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
$cs=Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
$cpu=@(Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue)
$bios=Get-CimInstance Win32_BIOS -ErrorAction SilentlyContinue
$cpuLoad=$null
try{ $perf=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction Stop; $cpuLoad=[int]$perf.PercentProcessorTime }catch{}
$disp=''
try{ $cv=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction Stop; $disp=[string]$(if($cv.DisplayVersion){$cv.DisplayVersion}else{$cv.ReleaseId}) }catch{}
$nics=@(Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=True' -ErrorAction SilentlyContinue | ForEach-Object {
  [PSCustomObject]@{Adaptador=[string]$_.Description; MAC=[string]$_.MACAddress;
   IPv4=@($_.IPAddress | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' });
   Gateway=@($_.DefaultIPGateway); DNS=@($_.DNSServerSearchOrder); DHCP=[bool]$_.DHCPEnabled }
})
$disks=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' -ErrorAction SilentlyContinue | ForEach-Object {
  $pct=if([double]$_.Size -gt 0){[math]::Round(100*[double]$_.FreeSpace/[double]$_.Size,1)}else{$null}
  [PSCustomObject]@{Unidade=$_.DeviceID; Rotulo=[string]$_.VolumeName; TotalGB=FleuryGB $_.Size; LivreGB=FleuryGB $_.FreeSpace; LivrePct=$pct}
})
$printers=@(Get-CimInstance Win32_Printer -ErrorAction SilentlyContinue)
$printerErrors=@($printers | Where-Object { $_.WorkOffline -or ($_.PrinterStatus -in 1,2,7) -or ($_.DetectedErrorState -notin 0,2,$null) })
$svcNames=@('Spooler','Dnscache','LanmanWorkstation','Winmgmt','WinRM','wuauserv','BITS','EventLog','W32Time','Dhcp')
$services=@(foreach($n in $svcNames){
  $s=Get-CimInstance Win32_Service -Filter "Name='$n'" -ErrorAction SilentlyContinue
  if($s){ [PSCustomObject]@{Nome=$s.Name; Descricao=$s.DisplayName; Estado=[string]$s.State; Inicio=[string]$s.StartMode;
    Alerta=($s.StartMode -eq 'Auto' -and $s.State -ne 'Running')} }
})
$rebootPending=(Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or
 (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired')
$uptime=(Get-Date)-$os.LastBootUpTime
$totalGB=[math]::Round([double]$os.TotalVisibleMemorySize/1MB,1)
$freeGB=[math]::Round([double]$os.FreePhysicalMemory/1MB,1)
$memPct=if($totalGB -gt 0){[math]::Round(100*($totalGB-$freeGB)/$totalGB,0)}else{$null}
$problems=New-Object System.Collections.Generic.List[object]
foreach($d in $disks){ if($d.LivrePct -ne $null -and $d.LivrePct -lt 10){ $problems.Add([PSCustomObject]@{Nivel='problema';Texto=('Pouco espaço em '+$d.Unidade+' ('+$d.LivrePct+'% livre)')}) } elseif($d.LivrePct -ne $null -and $d.LivrePct -lt 20){ $problems.Add([PSCustomObject]@{Nivel='atencao';Texto=('Espaço reduzido em '+$d.Unidade+' ('+$d.LivrePct+'% livre)')}) } }
if($memPct -ge 90){ $problems.Add([PSCustomObject]@{Nivel='atencao';Texto=('Memória em uso: '+$memPct+'%')}) }
if($cpuLoad -ne $null -and $cpuLoad -ge 90){ $problems.Add([PSCustomObject]@{Nivel='atencao';Texto=('CPU em '+$cpuLoad+'% no momento da consulta')}) }
if($uptime.TotalDays -gt 14){ $problems.Add([PSCustomObject]@{Nivel='atencao';Texto=('Ligado há '+[math]::Floor($uptime.TotalDays)+' dias sem reiniciar')}) }
if($rebootPending){ $problems.Add([PSCustomObject]@{Nivel='atencao';Texto='Reinicialização pendente do Windows'}) }
foreach($s in $services){ if($s.Alerta){ $problems.Add([PSCustomObject]@{Nivel='problema';Texto=('Serviço automático parado: '+$s.Descricao)}) } }
if($printerErrors.Count -gt 0){ $problems.Add([PSCustomObject]@{Nivel='atencao';Texto=([string]$printerErrors.Count+' impressora(s) offline ou com erro')}) }
$serial=''
if($cfg.includeSerial -eq $true -and $bios){ $serial=[string]$bios.SerialNumber }
$default=@($printers | Where-Object { $_.Default } | Select-Object -First 1)
[PSCustomObject]@{
 Hostname=$env:COMPUTERNAME; Dominio=[string]$cs.Domain; IngressadoDominio=[bool]$cs.PartOfDomain
 UsuarioConectado=$(if($cs.UserName){[string]$cs.UserName}else{'Nenhum usuário interativo'})
 SistemaOperacional=[string]$os.Caption; VersaoWindows=$disp; Build=[string]$os.BuildNumber; Versao=[string]$os.Version
 Arquitetura=[string]$os.OSArchitecture
 Fabricante=[string]$cs.Manufacturer; Modelo=[string]$cs.Model; NumeroSerie=$serial
 Processador=$(if($cpu.Count){[string]$cpu[0].Name}else{''}); Nucleos=$(if($cpu.Count){[int]($cpu | Measure-Object NumberOfCores -Sum).Sum}else{$null})
 CPUUsoPct=$cpuLoad; MemoriaTotalGB=$totalGB; MemoriaLivreGB=$freeGB; MemoriaUsoPct=$memPct
 Discos=$disks; Rede=$nics
 UltimoBoot=FleuryDate $os.LastBootUpTime; TempoAtividade=('{0}d {1}h {2}min' -f $uptime.Days,$uptime.Hours,$uptime.Minutes); TempoAtividadeDias=[math]::Round($uptime.TotalDays,1)
 Impressoras=[PSCustomObject]@{Total=$printers.Count; ComProblema=$printerErrors.Count; Padrao=$(if($default.Count){[string]$default[0].Name}else{''})}
 Servicos=$services; ReinicioPendente=[bool]$rebootPending
 Problemas=@($problems.ToArray())
 ColetadoEm=(Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
 Nota='Impressora padrão é por usuário; em sessão remota reflete o perfil que executou a consulta.'
}'''

# --------------------------------------------------------------------------
# Diagnóstico completo automático (somente leitura)
# --------------------------------------------------------------------------
FULL_DIAGNOSTIC_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
''' + COMMON_FUNCTIONS + r'''
$started=Get-Date
$checks=New-Object System.Collections.Generic.List[object]
function Add-Check($id,$cat,$item,$estado,$detalhe,$causa,$sugestao,$comando){
  $checks.Add([PSCustomObject]@{Id=$id;Categoria=$cat;Item=$item;Estado=$estado;Detalhe=[string]$detalhe;
   CausaProvavel=[string]$causa;Sugestao=[string]$sugestao;ComandoRecomendado=[string]$comando})
}
function Ping-Host($h){
  $p=New-Object System.Net.NetworkInformation.Ping; $ok=0; $rtt=@()
  for($i=0;$i -lt 2;$i++){ try{ $r=$p.Send($h,1200); if($r.Status -eq 'Success'){ $ok++; $rtt+=$r.RoundtripTime } }catch{} }
  $p.Dispose()
  return [PSCustomObject]@{Ok=$ok;Media=$(if($rtt.Count){[math]::Round(($rtt | Measure-Object -Average).Average,0)}else{$null})}
}
$os=$null; $cs=$null
# 1 Identificação
try{ $cs=Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
  Add-Check 1 'Identificação' 'Computador' 'ok' ($env:COMPUTERNAME+' · '+$cs.Manufacturer+' '+$cs.Model+' · domínio '+$cs.Domain) '' '' 'hostname'
}catch{ Add-Check 1 'Identificação' 'Computador' 'problema' $_.Exception.Message 'WMI indisponível' 'Verificar serviço Winmgmt e repositório WMI.' 'Get-Service Winmgmt' }
# 2 Usuário
if($cs -and $cs.UserName){ Add-Check 2 'Identificação' 'Usuário conectado' 'ok' $cs.UserName '' '' 'query user' }
else{ Add-Check 2 'Identificação' 'Usuário conectado' 'info' 'Nenhum usuário interativo no console' 'Estação bloqueada, sessão RDP ou ninguém conectado' 'Confirmar com o solicitante qual sessão apresenta o problema.' 'query user' }
# 3 Sistema operacional
try{ $os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
  $build=[int]$os.BuildNumber
  $st=if($build -lt 19044){'atencao'}else{'ok'}
  Add-Check 3 'Sistema' 'Sistema operacional' $st ($os.Caption+' build '+$os.BuildNumber) $(if($st -eq 'atencao'){'Versão do Windows possivelmente fora do suporte'}else{''}) $(if($st -eq 'atencao'){'Planejar atualização de versão conforme política da TI.'}else{''}) 'winver'
}catch{ Add-Check 3 'Sistema' 'Sistema operacional' 'problema' $_.Exception.Message '' '' '' }
# 4/5/6/7 Rede
$ipcfg=@(Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=True' -ErrorAction SilentlyContinue)
$ipv4=@($ipcfg | ForEach-Object { $_.IPAddress } | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' })
$valid=@($ipv4 | Where-Object { $_ -notmatch '^169\.254\.' -and $_ -ne '127.0.0.1' })
if($ipcfg.Count -eq 0){ Add-Check 4 'Rede' 'Conectividade' 'problema' 'Nenhum adaptador de rede com IP habilitado' 'Cabo desconectado, Wi-Fi desligado ou driver de rede com falha' 'Verificar cabo/Wi-Fi e o Gerenciador de Dispositivos.' 'ipconfig /all' }
else{ Add-Check 4 'Rede' 'Conectividade' 'ok' ([string]$ipcfg.Count+' adaptador(es) ativo(s): '+(($ipcfg | ForEach-Object { $_.Description }) -join '; ')) '' '' 'ipconfig /all' }
if($valid.Count){ Add-Check 5 'Rede' 'Endereço IP' 'ok' ($valid -join ', ') '' '' 'ipconfig' }
elseif($ipv4 -match '^169\.254\.'){ Add-Check 5 'Rede' 'Endereço IP' 'problema' ($ipv4 -join ', ') 'IP automático (APIPA): servidor DHCP não respondeu' 'Verificar cabo/porta do switch e DHCP; tentar renovar o IP com confirmação.' 'ipconfig /renew' }
else{ Add-Check 5 'Rede' 'Endereço IP' 'problema' 'Sem IPv4' 'Adaptador sem endereço' 'Verificar configuração de rede.' 'ipconfig /all' }
$gws=@($ipcfg | ForEach-Object { $_.DefaultIPGateway } | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' } | Select-Object -Unique)
if($gws.Count){
  $g=Ping-Host $gws[0]
  if($g.Ok -gt 0){ Add-Check 6 'Rede' 'Gateway' 'ok' ($gws[0]+' respondeu ('+$g.Media+' ms)') '' '' ('ping '+$gws[0]) }
  else{ Add-Check 6 'Rede' 'Gateway' 'atencao' ($gws[0]+' não respondeu ao ping') 'Gateway pode bloquear ICMP ou a rede local está indisponível' 'Testar navegação/serviços; verificar switch e VLAN.' ('ping '+$gws[0]) }
}else{ Add-Check 6 'Rede' 'Gateway' 'problema' 'Nenhum gateway padrão configurado' 'Configuração de rede incompleta' 'Verificar DHCP ou configuração estática.' 'ipconfig /all' }
$dnsServers=@($ipcfg | ForEach-Object { $_.DNSServerSearchOrder } | Where-Object { $_ } | Select-Object -Unique)
$dnsTarget=if($cs -and $cs.PartOfDomain){[string]$cs.Domain}else{'www.microsoft.com'}
try{ $res=[System.Net.Dns]::GetHostAddresses($dnsTarget); Add-Check 7 'Rede' 'DNS' 'ok' ('Servidores: '+($dnsServers -join ', ')+' · '+$dnsTarget+' resolvido') '' '' ('nslookup '+$dnsTarget) }
catch{ Add-Check 7 'Rede' 'DNS' 'problema' ('Falha ao resolver '+$dnsTarget+' · servidores: '+($dnsServers -join ', ')) 'Servidor DNS inacessível ou cache inconsistente' 'Limpar cache DNS e verificar servidores configurados.' 'ipconfig /flushdns' }
# 8 Rede corporativa
if($cs -and $cs.PartOfDomain){
  $sc=$null
  try{ $sc=Test-ComputerSecureChannel -ErrorAction Stop }catch{ $sc=$null }
  if($sc -eq $true){ Add-Check 8 'Rede' 'Rede corporativa (domínio)' 'ok' ('Canal seguro com '+$cs.Domain+' válido') '' '' 'nltest /sc_verify:'+$cs.Domain }
  elseif($sc -eq $false){ Add-Check 8 'Rede' 'Rede corporativa (domínio)' 'problema' 'Canal seguro com o domínio falhou' 'Relação de confiança quebrada ou controlador inacessível' 'Escalar para administração AD; não reingressar no domínio sem procedimento aprovado.' ('nltest /sc_verify:'+$cs.Domain) }
  else{ Add-Check 8 'Rede' 'Rede corporativa (domínio)' 'atencao' 'Não foi possível verificar o canal seguro (permissão ou controlador inacessível)' 'Sem privilégio administrativo ou fora da rede corporativa/VPN' 'Confirmar VPN/rede e repetir com conta administrativa.' ('nltest /dsgetdc:'+$cs.Domain) }
}else{ Add-Check 8 'Rede' 'Rede corporativa (domínio)' 'info' 'Computador fora de domínio Active Directory' '' '' '' }
foreach($h in @($cfg.corporateHosts)){
  if(-not $h){ continue }
  $hs=[string]$h
  if($hs -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]{0,126}$'){ continue }
  $r=Ping-Host $hs
  Add-Check 8 'Rede' ('Host corporativo '+$hs) $(if($r.Ok){'ok'}else{'atencao'}) $(if($r.Ok){'Respondeu ('+$r.Media+' ms)'}else{'Sem resposta ICMP'}) '' $(if($r.Ok){''}else{'Verificar se o host bloqueia ICMP; testar a porta do serviço.'}) ('ping '+$hs)
}
# 9/10 Impressoras e Spooler
$sp=Get-Service Spooler -ErrorAction SilentlyContinue
if($sp -and $sp.Status -eq 'Running'){ Add-Check 10 'Impressão' 'Spooler' 'ok' 'Em execução' '' '' 'Get-Service Spooler' }
elseif($sp){ Add-Check 10 'Impressão' 'Spooler' 'problema' ('Estado: '+$sp.Status) 'Serviço de impressão parado' 'Reiniciar o Spooler (com confirmação) e verificar fila travada.' 'Restart-Service Spooler' }
else{ Add-Check 10 'Impressão' 'Spooler' 'info' 'Serviço não encontrado' '' '' '' }
$prs=@(Get-CimInstance Win32_Printer -ErrorAction SilentlyContinue)
$bad=@($prs | Where-Object { $_.WorkOffline -or ($_.PrinterStatus -in 1,2,7) })
$jobs=0; try{ $jobs=@(Get-CimInstance Win32_PrintJob -ErrorAction Stop).Count }catch{}
if($prs.Count -eq 0){ Add-Check 9 'Impressão' 'Impressoras' 'info' 'Nenhuma impressora instalada' '' '' 'Get-Printer' }
elseif($bad.Count){ Add-Check 9 'Impressão' 'Impressoras' 'atencao' ([string]$prs.Count+' instaladas; com problema/offline: '+(($bad | ForEach-Object { $_.Name }) -join ', ')+'; trabalhos na fila: '+$jobs) 'Impressora desligada, sem rede ou fila travada' 'Testar conectividade da porta e limpar fila após confirmação.' 'Get-Printer | Format-Table Name,PrinterStatus,PortName' }
else{ Add-Check 9 'Impressão' 'Impressoras' 'ok' ([string]$prs.Count+' instaladas; trabalhos na fila: '+$jobs) '' '' 'Get-Printer' }
# 11 Espaço em disco
foreach($d in @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' -ErrorAction SilentlyContinue)){
  if([double]$d.Size -le 0){ continue }
  $pct=[math]::Round(100*[double]$d.FreeSpace/[double]$d.Size,1)
  $st=if($pct -lt 10){'problema'}elseif($pct -lt 20){'atencao'}else{'ok'}
  Add-Check 11 'Disco' ('Espaço em '+$d.DeviceID) $st ([string](FleuryGB $d.FreeSpace)+' GB livres de '+[string](FleuryGB $d.Size)+' GB ('+$pct+'%)') $(if($st -ne 'ok'){'Temporários, cache ou dados de usuário ocupando a unidade'}else{''}) $(if($st -ne 'ok'){'Executar análise de limpeza (modo Analisar) antes de remover qualquer arquivo.'}else{''}) 'Módulo Limpeza → Analisar'
}
# 12 CPU
try{ $s1=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction Stop; Start-Sleep -Milliseconds 900; $s2=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction Stop
  $cpu=[math]::Round(([double]$s1.PercentProcessorTime+[double]$s2.PercentProcessorTime)/2,0)
  $top=@(Get-Process -ErrorAction SilentlyContinue | Sort-Object CPU -Descending | Select-Object -First 3 | ForEach-Object { $_.ProcessName }) -join ', '
  $st=if($cpu -ge 90){'problema'}elseif($cpu -ge 70){'atencao'}else{'ok'}
  Add-Check 12 'Desempenho' 'Uso de CPU' $st ([string]$cpu+'% (amostra). Maior tempo acumulado: '+$top) $(if($st -ne 'ok'){'Processo consumindo CPU, atualização ou verificação antivírus em andamento'}else{''}) $(if($st -ne 'ok'){'Identificar o processo no Gerenciador de Tarefas; não encerrar processos de segurança.'}else{''}) 'Get-Process | Sort CPU -Desc | Select -First 10'
}catch{ Add-Check 12 'Desempenho' 'Uso de CPU' 'info' 'Contador indisponível' '' '' '' }
# 13 Memória
if($os){ $t=[double]$os.TotalVisibleMemorySize; $f=[double]$os.FreePhysicalMemory
  $pct=if($t -gt 0){[math]::Round(100*($t-$f)/$t,0)}else{0}
  $st=if($pct -ge 92){'problema'}elseif($pct -ge 80){'atencao'}else{'ok'}
  Add-Check 13 'Desempenho' 'Memória RAM' $st ([string]$pct+'% em uso; '+[math]::Round($f/1MB,1)+' GB livres de '+[math]::Round($t/1MB,1)+' GB') $(if($st -ne 'ok'){'Muitos aplicativos abertos, vazamento de memória ou RAM insuficiente'}else{''}) $(if($st -ne 'ok'){'Verificar processos com maior consumo; avaliar upgrade de memória.'}else{''}) 'Get-Process | Sort WS -Desc | Select -First 10'
}
# 14 Serviços essenciais
$ess=@('Winmgmt','Dnscache','LanmanWorkstation','EventLog','Dhcp','W32Time','BITS','CryptSvc','Spooler')
if($cs -and $cs.PartOfDomain){ $ess+='Netlogon' }
$stopped=@(foreach($n in $ess){ $s=Get-CimInstance Win32_Service -Filter "Name='$n'" -ErrorAction SilentlyContinue; if($s -and $s.StartMode -eq 'Auto' -and $s.State -ne 'Running'){ $s.DisplayName } })
if($stopped.Count){ Add-Check 14 'Serviços' 'Serviços essenciais' 'problema' ('Automáticos parados: '+($stopped -join ', ')) 'Falha de inicialização ou dependência' 'Consultar o log do sistema e iniciar o serviço pelo módulo Serviços.' 'Get-Service | Where Status -ne Running' }
else{ Add-Check 14 'Serviços' 'Serviços essenciais' 'ok' ([string]$ess.Count+' serviços verificados') '' '' '' }
# 15 Drivers
$pnp=@(Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | Where-Object { $_.ConfigManagerErrorCode -and $_.ConfigManagerErrorCode -ne 0 } | Select-Object -First 15)
if($pnp.Count){ Add-Check 15 'Drivers' 'Dispositivos com problema' 'atencao' ((($pnp | ForEach-Object { [string]$_.Name+' (código '+$_.ConfigManagerErrorCode+')' }) -join '; ')) 'Driver ausente, desabilitado ou com erro' 'Abrir o Gerenciador de Dispositivos e instalar o driver homologado do fabricante.' 'devmgmt.msc' }
else{ Add-Check 15 'Drivers' 'Dispositivos com problema' 'ok' 'Nenhum dispositivo com erro' '' '' '' }
# 16 Atualizações
$pending=(Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired')
$last=@(Get-HotFix -ErrorAction SilentlyContinue | Where-Object { $_.InstalledOn } | Sort-Object InstalledOn -Descending | Select-Object -First 1)
$age=if($last.Count){[math]::Floor(((Get-Date)-$last[0].InstalledOn).TotalDays)}else{$null}
$st='ok'; $det='Última atualização: '+$(if($last.Count){$last[0].HotFixID+' em '+$last[0].InstalledOn.ToString('yyyy-MM-dd')+' ('+$age+' dias)'}else{'não identificada'})
if($pending){ $st='atencao'; $det+='; reinicialização pendente' }
if($age -ne $null -and $age -gt 60){ $st='atencao' }
Add-Check 16 'Windows' 'Atualizações' $st $det $(if($st -ne 'ok'){'Reinício pendente ou atualizações atrasadas'}else{''}) $(if($st -ne 'ok'){'Agendar reinício com o usuário e verificar o Windows Update/WSUS.'}else{''}) 'Get-HotFix | Sort InstalledOn -Desc'
# 17 Eventos
$ev=@(); try{ $ev=@(Get-WinEvent -FilterHashtable @{LogName='System','Application';Level=1,2;StartTime=(Get-Date).AddHours(-24)} -MaxEvents 200 -ErrorAction SilentlyContinue) }catch{}
$crit=@($ev | Where-Object { $_.Level -eq 1 })
$topSrc=@($ev | Group-Object ProviderName | Sort-Object Count -Descending | Select-Object -First 4 | ForEach-Object { $_.Name+' ('+$_.Count+')' }) -join ', '
$st=if($crit.Count){'problema'}elseif($ev.Count -ge 25){'atencao'}else{'ok'}
Add-Check 17 'Windows' 'Eventos recentes (24 h)' $st ([string]$ev.Count+' erros, '+$crit.Count+' críticos. Origens: '+$topSrc) $(if($st -ne 'ok'){'Falhas recorrentes de aplicativo, driver ou desligamento inesperado'}else{''}) $(if($st -ne 'ok'){'Consultar os eventos no módulo Windows → Eventos.'}else{''}) 'eventvwr.msc'
$ok=@($checks | Where-Object { $_.Estado -eq 'ok' }).Count
$warn=@($checks | Where-Object { $_.Estado -eq 'atencao' }).Count
$fail=@($checks | Where-Object { $_.Estado -eq 'problema' }).Count
[PSCustomObject]@{
 Computador=$env:COMPUTERNAME; Inicio=$started.ToString('yyyy-MM-dd HH:mm:ss'); Fim=(Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
 Resumo=[PSCustomObject]@{Aprovados=$ok;Atencao=$warn;Problemas=$fail;Total=$checks.Count}
 Verificacoes=@($checks.ToArray())
 Nota='Diagnóstico não destrutivo: nenhuma correção foi aplicada. Comandos recomendados exigem análise do técnico.'
}'''

# --------------------------------------------------------------------------
# Impressoras
# --------------------------------------------------------------------------
PRINTERS_DETAIL_PS = r'''param($json)
$ErrorActionPreference='Stop'
function DrvVersion($v){ if(-not $v){ return '' } try{ $n=[uint64]$v; return ('{0}.{1}.{2}.{3}' -f (($n -shr 48) -band 0xFFFF),(($n -shr 32) -band 0xFFFF),(($n -shr 16) -band 0xFFFF),($n -band 0xFFFF)) }catch{ return [string]$v } }
$drivers=@{}
foreach($d in @(Get-PrinterDriver -ErrorAction SilentlyContinue)){ $drivers[[string]$d.Name]=$d }
$ports=@{}
foreach($p in @(Get-PrinterPort -ErrorAction SilentlyContinue)){ $ports[[string]$p.Name]=$p }
$wmi=@{}
foreach($w in @(Get-CimInstance Win32_Printer -ErrorAction SilentlyContinue)){ $wmi[[string]$w.Name]=$w }
$list=@(foreach($p in @(Get-Printer -ErrorAction Stop)){
  $d=$drivers[[string]$p.DriverName]; $port=$ports[[string]$p.PortName]; $w=$wmi[[string]$p.Name]
  $ip=[string]$port.PrinterHostAddress
  if(-not $ip -and [string]$p.PortName -match '(\d{1,3}(?:\.\d{1,3}){3})'){ $ip=$matches[1] }
  $jobs=@(Get-PrintJob -PrinterName $p.Name -ErrorAction SilentlyContinue)
  $isZebra=([string]$p.Name -match 'Zebra|ZDesigner') -or ([string]$p.DriverName -match 'Zebra|ZDesigner')
  [PSCustomObject]@{
    Nome=[string]$p.Name; Padrao=[bool]$w.Default; Fabricante=[string]$d.Manufacturer; Driver=[string]$p.DriverName
    VersaoDriver=(DrvVersion $d.DriverVersion); Porta=[string]$p.PortName; EnderecoIP=$ip
    NumeroPorta=$(if($port.PortNumber){[int]$port.PortNumber}else{$null})
    Servidor=$(if($p.ComputerName){[string]$p.ComputerName}else{''}); Tipo=[string]$p.Type
    Compartilhada=[bool]$p.Shared; NomeCompartilhamento=[string]$p.ShareName
    Status=[string]$p.PrinterStatus; Offline=[bool]$w.WorkOffline
    TrabalhosNaFila=$jobs.Count; TrabalhosComErro=@($jobs | Where-Object { [string]$_.JobStatus -match 'Error|Erro|Blocked|Deleting' }).Count
    Zebra=$isZebra
  }
})
$sp=Get-Service Spooler -ErrorAction SilentlyContinue
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Spooler=[string]$sp.Status; Quantidade=$list.Count; Impressoras=$list;
 Indisponiveis=@($list | Where-Object { $_.Offline -or $_.Status -match 'Error|Offline|PaperJam|NotAvailable' } | ForEach-Object { $_.Nome })
 Nota='Impressora padrão é definida por usuário; em sessão remota reflete o perfil que executou a consulta. Nomes de documentos não são coletados.'}'''

PRINTER_JOBS_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$p=Get-Printer -Name ([string]$cfg.printer) -ErrorAction Stop
# Nomes de documentos podem conter dados de pacientes: não são coletados.
$jobs=@(Get-PrintJob -PrinterName $p.Name -ErrorAction Stop | ForEach-Object {
 [PSCustomObject]@{Id=$_.Id; Status=[string]$_.JobStatus; Usuario=[string]$_.UserName; Paginas=$_.TotalPages;
  TamanhoKB=[math]::Round([double]$_.Size/1KB,1); Enviado=$(if($_.SubmittedTime){$_.SubmittedTime.ToString('yyyy-MM-dd HH:mm:ss')}else{''})}
})
$spoolDir=Join-Path $env:windir 'System32\spool\PRINTERS'
$spoolFiles=@(); try{ $spoolFiles=@(Get-ChildItem -LiteralPath $spoolDir -File -ErrorAction Stop) }catch{}
$old=@($jobs | Where-Object { $_.Enviado -and ([datetime]$_.Enviado) -lt (Get-Date).AddMinutes(-15) })
$diag=New-Object System.Collections.Generic.List[string]
if(@($jobs | Where-Object { $_.Status -match 'Error|Erro|Blocked|Deleting' }).Count){ $diag.Add('Há trabalhos com erro/bloqueados: provável fila travada. Limpar a fila (com confirmação) e reiniciar o Spooler.') }
if($old.Count){ $diag.Add([string]$old.Count+' trabalho(s) aguardando há mais de 15 minutos.') }
if([string]$p.PrinterStatus -match 'Offline|Error'){ $diag.Add('Impressora reportada como '+[string]$p.PrinterStatus+': verificar energia, cabo/rede e porta.') }
if(-not $diag.Count){ $diag.Add('Nenhum indício de fila travada nesta consulta.') }
[PSCustomObject]@{Impressora=$p.Name; Status=[string]$p.PrinterStatus; Trabalhos=$jobs; ArquivosSpool=$spoolFiles.Count;
 Spooler=[string](Get-Service Spooler).Status; Diagnostico=@($diag.ToArray())}'''

PRINTER_DRIVERS_PS = r'''param($json)
$ErrorActionPreference='Stop'
function DrvVersion($v){ if(-not $v){ return '' } try{ $n=[uint64]$v; return ('{0}.{1}.{2}.{3}' -f (($n -shr 48) -band 0xFFFF),(($n -shr 32) -band 0xFFFF),(($n -shr 16) -band 0xFFFF),($n -band 0xFFFF)) }catch{ return [string]$v } }
$printers=@(Get-Printer -ErrorAction SilentlyContinue)
$list=@(Get-PrinterDriver -ErrorAction Stop | ForEach-Object {
 $n=[string]$_.Name
 [PSCustomObject]@{Nome=$n; Fabricante=[string]$_.Manufacturer; Versao=(DrvVersion $_.DriverVersion); Ambiente=[string]$_.PrinterEnvironment;
  ImpressorasUsando=@($printers | Where-Object { [string]$_.DriverName -eq $n } | ForEach-Object { [string]$_.Name })}
})
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Drivers=$list; Nota='Drivers compartilhados por outras impressoras não são removidos pelo aplicativo.'}'''

PRINTER_SET_DEFAULT_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$name=[string]$cfg.printer
$w=@(Get-CimInstance Win32_Printer -ErrorAction Stop | Where-Object { $_.Name -eq $name })
if($w.Count -ne 1){ throw 'Impressora não encontrada.' }
$r=Invoke-CimMethod -InputObject $w[0] -MethodName SetDefaultPrinter -ErrorAction Stop
if($r.ReturnValue -ne 0){ throw ('Windows recusou definir a impressora padrão. Código '+$r.ReturnValue) }
[PSCustomObject]@{Impressora=$name; Padrao=$true; Usuario=[Environment]::UserName; Reversao='Defina novamente a impressora anterior como padrão.'}'''

PRINTER_ADD_IP_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$ip=[string]$cfg.ip; $name=[string]$cfg.name; $driver=[string]$cfg.driver; $portNumber=[int]$cfg.port
if($ip -notmatch '^\d{1,3}(\.\d{1,3}){3}$'){ throw 'IP inválido.' }
if($name -notmatch '^[\p{L}\p{N} ._()#-]{2,80}$'){ throw 'Nome de impressora inválido.' }
if($portNumber -lt 1 -or $portNumber -gt 65535){ throw 'Porta inválida.' }
if(Get-Printer -Name $name -ErrorAction SilentlyContinue){ throw 'Já existe impressora com este nome.' }
$drv=@(Get-PrinterDriver -ErrorAction Stop | Where-Object { $_.Name -eq $driver })
if($drv.Count -eq 0){ throw 'Driver não instalado neste computador. Instale o driver homologado do fabricante antes de adicionar.' }
$portName='IP_'+$ip
if($portNumber -ne 9100){ $portName=$portName+'_'+$portNumber }
$createdPort=$false
if(-not (Get-PrinterPort -Name $portName -ErrorAction SilentlyContinue)){
 Add-PrinterPort -Name $portName -PrinterHostAddress $ip -PortNumber $portNumber -ErrorAction Stop; $createdPort=$true
}
Add-Printer -Name $name -DriverName $driver -PortName $portName -ErrorAction Stop
$p=Get-Printer -Name $name -ErrorAction Stop
[PSCustomObject]@{Impressora=$p.Name; Driver=$p.DriverName; Porta=$p.PortName; PortaCriada=$createdPort; Status=[string]$p.PrinterStatus;
 Reversao='Remova a impressora pelo módulo Impressoras; o driver é preservado.'}'''

PRINTER_ADD_SHARED_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$path=[string]$cfg.path
if($path -notmatch '^\\\\[a-zA-Z0-9][a-zA-Z0-9.-]{0,126}\\[^\\/:*?"<>|]{1,80}$'){ throw 'Caminho inválido. Use \\servidor\compartilhamento.' }
Add-Printer -ConnectionName $path -ErrorAction Stop
$p=@(Get-Printer -ErrorAction SilentlyContinue | Where-Object { $_.Name -eq $path })
[PSCustomObject]@{Conexao=$path; Adicionada=($p.Count -gt 0); Usuario=[Environment]::UserName;
 Nota='Conexões com impressora compartilhada são por usuário.'; Reversao='Remova a impressora pelo módulo Impressoras.'}'''

PRINTER_REMOVE_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$name=[string]$cfg.printer
$p=Get-Printer -Name $name -ErrorAction Stop
$driver=[string]$p.DriverName; $port=[string]$p.PortName
$jobs=@(Get-PrintJob -PrinterName $p.Name -ErrorAction SilentlyContinue).Count
Remove-Printer -InputObject $p -ErrorAction Stop
$others=@(Get-Printer -ErrorAction SilentlyContinue | Where-Object { [string]$_.DriverName -eq $driver }).Count
[PSCustomObject]@{Removida=$name; DocumentosDescartados=$jobs; Driver=$driver; DriverPreservado=$true; OutrasImpressorasComMesmoDriver=$others; Porta=$port;
 Nota='O driver e a porta não são removidos automaticamente; avalie dependências antes de qualquer limpeza de drivers.'}'''

PRINTER_TEST_PAGE_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$name=[string]$cfg.printer
$w=@(Get-CimInstance Win32_Printer -ErrorAction Stop | Where-Object { $_.Name -eq $name })
if($w.Count -ne 1){ throw 'Impressora não encontrada.' }
$r=Invoke-CimMethod -InputObject $w[0] -MethodName PrintTestPage -ErrorAction Stop
if($r.ReturnValue -ne 0){ throw ('Windows recusou a página de teste. Código '+$r.ReturnValue) }
[PSCustomObject]@{Impressora=$name; PaginaDeTeste='Enviada'; Nota='Página de teste padrão do Windows; não contém dados de usuário.'}'''

PRINTER_PORT_TEST_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$p=Get-Printer -Name ([string]$cfg.printer) -ErrorAction Stop
$port=Get-PrinterPort -Name $p.PortName -ErrorAction SilentlyContinue
$ip=[string]$port.PrinterHostAddress
if(-not $ip -and [string]$p.PortName -match '(\d{1,3}(?:\.\d{1,3}){3})'){ $ip=$matches[1] }
$num=if($port.PortNumber){[int]$port.PortNumber}else{9100}
$ping='Não aplicável'; $tcp='Não aplicável: porta local/USB ou impressora compartilhada'
if($ip){
 $pg=New-Object System.Net.NetworkInformation.Ping
 try{ $r=$pg.Send($ip,1500); $ping=if($r.Status -eq 'Success'){'Respondeu em '+$r.RoundtripTime+' ms'}else{'Sem resposta ('+[string]$r.Status+')'} }catch{ $ping='Falha no ping' } finally{ $pg.Dispose() }
 $c=New-Object System.Net.Sockets.TcpClient
 try{ $a=$c.BeginConnect($ip,$num,$null,$null); if($a.AsyncWaitHandle.WaitOne(2000,$false)){ try{$c.EndConnect($a);$tcp='Porta '+$num+' aberta'}catch{$tcp='Porta '+$num+' recusada'} }else{ $tcp='Tempo limite na porta '+$num } }catch{ $tcp='Falha no teste TCP' } finally{ $c.Close() }
}elseif($p.ComputerName){
 $srv=[string]$p.ComputerName
 $c=New-Object System.Net.Sockets.TcpClient
 try{ $a=$c.BeginConnect($srv,445,$null,$null); if($a.AsyncWaitHandle.WaitOne(2000,$false)){ try{$c.EndConnect($a);$tcp='Servidor '+$srv+' acessível (SMB 445)'}catch{$tcp='Servidor '+$srv+' recusou SMB'} }else{ $tcp='Servidor '+$srv+' sem resposta na porta 445' } }catch{} finally{ $c.Close() }
}
[PSCustomObject]@{Impressora=$p.Name; Porta=$p.PortName; EnderecoIP=$ip; NumeroPorta=$num; Ping=$ping; TCP=$tcp; Origem=$env:COMPUTERNAME;
 Nota='Teste executado a partir do computador-alvo. Nenhum dado é enviado à impressora.'}'''

SPOOLER_DIAG_PS = r'''param($json)
$ErrorActionPreference='Stop'
$s=Get-CimInstance Win32_Service -Filter "Name='Spooler'" -ErrorAction Stop
$dir=Join-Path $env:windir 'System32\spool\PRINTERS'
$files=@(); try{ $files=@(Get-ChildItem -LiteralPath $dir -File -ErrorAction Stop) }catch{}
$old=@($files | Where-Object { $_.LastWriteTime -lt (Get-Date).AddMinutes(-30) })
$events=@(Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Service Control Manager';StartTime=(Get-Date).AddDays(-2)} -MaxEvents 200 -ErrorAction SilentlyContinue |
 Where-Object { $_.Message -match 'Spooler|Print' -and $_.Level -le 3 } | Select-Object -First 10 @{N='Quando';E={$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')}},Id,@{N='Mensagem';E={$m=[string]$_.Message; $m.Substring(0,[math]::Min(240,$m.Length))}})
$jobs=@(); try{ $jobs=@(Get-CimInstance Win32_PrintJob -ErrorAction Stop) }catch{}
$hints=New-Object System.Collections.Generic.List[string]
if($s.State -ne 'Running'){ $hints.Add('Spooler parado: iniciar/reiniciar o serviço (com confirmação).') }
if($old.Count){ $hints.Add([string]$old.Count+' arquivo(s) antigos na pasta de spool: indício de fila travada. Limpar a fila da impressora afetada.') }
if($events.Count){ $hints.Add('Há eventos recentes do Service Control Manager envolvendo impressão.') }
if(-not $hints.Count){ $hints.Add('Spooler sem indícios de travamento nesta consulta.') }
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Estado=[string]$s.State; Inicio=[string]$s.StartMode; PID=$s.ProcessId;
 ArquivosSpool=$files.Count; ArquivosAntigos=$old.Count; TrabalhosNoSistema=$jobs.Count; Eventos=$events; Diagnostico=@($hints.ToArray())}'''

# --------------------------------------------------------------------------
# Zebra e PINPAD (somente leitura)
# --------------------------------------------------------------------------
ZEBRA_LIST_PS = r'''param($json)
$ErrorActionPreference='Stop'
$list=@(Get-Printer -ErrorAction SilentlyContinue | Where-Object { ([string]$_.Name -match 'Zebra|ZDesigner|ZT\d|ZD\d|ZQ\d|GK\d|GX\d|GC\d') -or ([string]$_.DriverName -match 'Zebra|ZDesigner') } | ForEach-Object {
 $port=Get-PrinterPort -Name $_.PortName -ErrorAction SilentlyContinue
 $ip=[string]$port.PrinterHostAddress
 if(-not $ip -and [string]$_.PortName -match '(\d{1,3}(?:\.\d{1,3}){3})'){ $ip=$matches[1] }
 [PSCustomObject]@{Nome=[string]$_.Name; Driver=[string]$_.DriverName; Porta=[string]$_.PortName; EnderecoIP=$ip;
  NumeroPorta=$(if($port.PortNumber){[int]$port.PortNumber}else{$null}); Status=[string]$_.PrinterStatus;
  Conexao=$(if($ip){'Rede'}elseif([string]$_.PortName -match '^USB'){'USB'}elseif([string]$_.PortName -match '^COM'){'Serial'}else{'Outra'});
  Fila=@(Get-PrintJob -PrinterName $_.Name -ErrorAction SilentlyContinue).Count}
})
$usb=@(Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | Where-Object { [string]$_.Name -match 'Zebra|ZDesigner' -or [string]$_.PNPDeviceID -match 'VID_0A5F' } | Select-Object -First 15 @{N='Dispositivo';E={$_.Name}},Status,@{N='Erro';E={$_.ConfigManagerErrorCode}})
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Quantidade=$list.Count; Impressoras=$list; DispositivosUSB=$usb;
 Spooler=[string](Get-Service Spooler -ErrorAction SilentlyContinue).Status
 Nota='Identificação por nome/driver e pelo fabricante USB Zebra (VID 0A5F). Nenhum comando é enviado às impressoras.'}'''

PINPAD_DETAIL_PS = r'''param($json)
$ErrorActionPreference='Stop'
$pattern='PIN\s*PAD|PINPAD|Ingenico|Verifone|Gertec|PAX|USB Serial|Serial Port|Prolific|FTDI|CP210|USB-SERIAL|Elgin|Stone|GetNet|Cielo'
$devices=@(Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | Where-Object { [string]$_.Name -match $pattern -or [string]$_.Manufacturer -match $pattern } | Select-Object -First 30)
$drivers=@{}
foreach($d in @(Get-CimInstance Win32_PnPSignedDriver -ErrorAction SilentlyContinue | Where-Object { [string]$_.DeviceName -match $pattern })){ $drivers[[string]$d.DeviceID]=$d }
$list=@(foreach($e in $devices){
 $drv=$drivers[[string]$e.PNPDeviceID]
 $com=''; if([string]$e.Name -match '\((COM\d+)\)'){ $com=$matches[1] }
 [PSCustomObject]@{Dispositivo=[string]$e.Name; Fabricante=[string]$e.Manufacturer; Status=[string]$e.Status; CodigoErro=$e.ConfigManagerErrorCode;
  Conexao=$(if([string]$e.PNPDeviceID -match '^USB'){'USB'}elseif($com){'Serial/COM'}else{'Outra'}); PortaCOM=$com
  Driver=[string]$drv.DriverProviderName; VersaoDriver=[string]$drv.DriverVersion; DataDriver=$(if($drv.DriverDate){([datetime]$drv.DriverDate).ToString('yyyy-MM-dd')}else{''}); Assinado=$drv.IsSigned}
})
$ports=@([System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object)
$svcRegex='TEF|SiTef|PayGo|PinPad|CliSiTef|VSPague|V-Pague|Cielo|Gertec|Stone|GetNet|Scope|D-TEF|DTEF|SoftwareExpress|Cappta|Elgin'
$services=@(Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $svcRegex -or $_.DisplayName -match $svcRegex } | Select-Object -First 25 Name,DisplayName,@{N='Status';E={[string]$_.Status}},@{N='Inicio';E={[string]$_.StartType}})
$events=@(Get-WinEvent -FilterHashtable @{LogName='System';StartTime=(Get-Date).AddDays(-7)} -MaxEvents 400 -ErrorAction SilentlyContinue |
 Where-Object { $_.Level -le 3 -and ([string]$_.Message -match $pattern -or [string]$_.Message -match $svcRegex) } | Select-Object -First 15 @{N='Quando';E={$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')}},ProviderName,Id,@{N='Mensagem';E={$m=[string]$_.Message; $m.Substring(0,[math]::Min(240,$m.Length))}})
$issues=New-Object System.Collections.Generic.List[string]
if($list.Count -eq 0){ $issues.Add('Nenhum PINPAD/adaptador serial identificado: verificar cabo USB, alimentação e driver do fabricante.') }
foreach($d in $list){ if($d.CodigoErro -and $d.CodigoErro -ne 0){ $issues.Add($d.Dispositivo+': erro de dispositivo código '+$d.CodigoErro+' (driver ausente/desabilitado).') } }
foreach($s in $services){ if($s.Inicio -eq 'Automatic' -and $s.Status -ne 'Running'){ $issues.Add('Serviço TEF automático parado: '+$s.DisplayName) } }
if(-not $issues.Count){ $issues.Add('Nenhum problema evidente no dispositivo, driver ou serviços TEF.') }
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Dispositivos=$list; PortasCOMDisponiveis=$ports; ServicosTEF=$services; EventosRecentes=$events; Diagnostico=@($issues.ToArray());
 Nota='Somente inventário PnP, drivers, serviços e eventos. Nenhum comando ou transação é enviado ao PINPAD; dados de pagamento não são lidos.'}'''

# --------------------------------------------------------------------------
# Rede a partir do computador-alvo
# --------------------------------------------------------------------------
NET_PING_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$h=[string]$cfg.host; $n=[int]$cfg.count
if($h -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}$'){ throw 'Destino inválido.' }
if($n -lt 1 -or $n -gt 50){ throw 'Quantidade inválida.' }
$p=New-Object System.Net.NetworkInformation.Ping
$replies=@(); $ok=0; $times=@()
for($i=1;$i -le $n;$i++){
 try{ $r=$p.Send($h,2000)
  if($r.Status -eq 'Success'){ $ok++; $times+=$r.RoundtripTime }
  $replies+=[PSCustomObject]@{Seq=$i; Status=[string]$r.Status; Endereco=[string]$r.Address; TempoMs=$(if($r.Status -eq 'Success'){$r.RoundtripTime}else{$null}); TTL=$(if($r.Options){$r.Options.Ttl}else{$null})}
 }catch{ $replies+=[PSCustomObject]@{Seq=$i; Status=('Falha: '+$_.Exception.InnerException.Message); Endereco=''; TempoMs=$null; TTL=$null} }
 if($i -lt $n){ Start-Sleep -Milliseconds 400 }
}
$p.Dispose()
[PSCustomObject]@{Origem=$env:COMPUTERNAME; Destino=$h; Enviados=$n; Recebidos=$ok; PerdaPct=[math]::Round(100*($n-$ok)/$n,0)
 MinMs=$(if($times.Count){($times | Measure-Object -Minimum).Minimum}else{$null}); MaxMs=$(if($times.Count){($times | Measure-Object -Maximum).Maximum}else{$null})
 MediaMs=$(if($times.Count){[math]::Round(($times | Measure-Object -Average).Average,1)}else{$null}); Respostas=$replies}'''

NET_DNS_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$h=[string]$cfg.host; $srv=[string]$cfg.server; $type=[string]$cfg.type
if($h -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}$'){ throw 'Nome inválido.' }
if($srv -and $srv -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}$'){ throw 'Servidor DNS inválido.' }
if($type -notin @('A','AAAA','CNAME','MX','PTR','SRV','TXT','NS','ANY')){ $type='A' }
$args=@{Name=$h; Type=$type; DnsOnly=$true; ErrorAction='Stop'}
if($srv){ $args.Server=$srv }
$records=@(); $err=''
try{ $records=@(Resolve-DnsName @args | Select-Object -First 40 Name,@{N='Tipo';E={[string]$_.Type}},TTL,@{N='Valor';E={ if($_.IPAddress){$_.IPAddress}elseif($_.NameHost){$_.NameHost}elseif($_.NameExchange){$_.NameExchange}elseif($_.Strings){($_.Strings -join ' ')}else{''} }}) }
catch{ $err=$_.Exception.Message }
$servers=@(Get-DnsClientServerAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.ServerAddresses } | Select-Object InterfaceAlias,@{N='Servidores';E={@($_.ServerAddresses)}})
[PSCustomObject]@{Origem=$env:COMPUTERNAME; Consulta=$h; Tipo=$type; ServidorConsultado=$(if($srv){$srv}else{'Padrão do sistema'}); Resolvido=($records.Count -gt 0); Registros=$records; Erro=$err; ServidoresConfigurados=$servers}'''

NET_PORT_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$h=[string]$cfg.host
if($h -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}$'){ throw 'Destino inválido.' }
$results=@(foreach($port in @($cfg.ports)){
 $n=[int]$port; if($n -lt 1 -or $n -gt 65535){ continue }
 $c=New-Object System.Net.Sockets.TcpClient; $sw=[Diagnostics.Stopwatch]::StartNew(); $state='Fechada/filtrada'
 try{ $a=$c.BeginConnect($h,$n,$null,$null); if($a.AsyncWaitHandle.WaitOne(2500,$false)){ try{ $c.EndConnect($a); $state='Aberta' }catch{ $state='Recusada' } }else{ $state='Tempo limite' } }catch{ $state='Falha: '+$_.Exception.Message } finally{ $sw.Stop(); $c.Close() }
 [PSCustomObject]@{Porta=$n; Estado=$state; TempoMs=$sw.ElapsedMilliseconds}
})
[PSCustomObject]@{Origem=$env:COMPUTERNAME; Destino=$h; Resultados=$results}'''

NET_LOCAL_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfgs=@(Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=True' -ErrorAction SilentlyContinue | ForEach-Object {
 [PSCustomObject]@{Adaptador=[string]$_.Description; MAC=[string]$_.MACAddress; IPv4=@($_.IPAddress | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' });
  Mascara=@($_.IPSubnet | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' }); Gateway=@($_.DefaultIPGateway); DNS=@($_.DNSServerSearchOrder);
  DHCP=[bool]$_.DHCPEnabled; ServidorDHCP=[string]$_.DHCPServer; SufixoDNS=[string]$_.DNSDomain}
})
$adapters=@(Get-NetAdapter -ErrorAction SilentlyContinue | Select-Object Name,InterfaceDescription,@{N='Status';E={[string]$_.Status}},LinkSpeed,MacAddress,@{N='Tipo';E={ if($_.InterfaceDescription -match 'Wi-?Fi|Wireless|802\.11|WLAN'){'Wi-Fi'}elseif($_.InterfaceDescription -match 'Virtual|Hyper-V|VPN|TAP|Loopback'){'Virtual/VPN'}else{'Ethernet'} }})
$wifi=''
$prev=$ErrorActionPreference; $ErrorActionPreference='Continue'
try{ $wl=@(& netsh.exe wlan show interfaces 2>&1 | ForEach-Object { "$_" }); if($LASTEXITCODE -eq 0){ $wifi=(($wl | Where-Object { $_ -match ':' } | ForEach-Object { $_.Trim() }) -join "`n") } }catch{} finally{ $ErrorActionPreference=$prev }
$arp=@(Get-NetNeighbor -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { [string]$_.State -notin @('Unreachable','Permanent') } | Select-Object -First 80 IPAddress,LinkLayerAddress,@{N='Estado';E={[string]$_.State}},InterfaceAlias)
$conn=@(); try{ $procs=@{}; Get-Process -ErrorAction SilentlyContinue | ForEach-Object { $procs[[int]$_.Id]=$_.ProcessName }
 $conn=@(Get-NetTCPConnection -State Established -ErrorAction Stop | Where-Object { $_.RemoteAddress -notmatch '^(127\.|::1)' } | Select-Object -First 80 LocalPort,RemoteAddress,RemotePort,@{N='Processo';E={$procs[[int]$_.OwningProcess]}}) }catch{}
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Configuracao=$cfgs; Adaptadores=$adapters; WiFi=$wifi; TabelaARP=$arp; ConexoesEstabelecidas=$conn}'''

NATIVE_COMMAND_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$exe=[string]$cfg.exe
$allowed=@('ipconfig.exe','ping.exe','tracert.exe','pathping.exe','nslookup.exe','netstat.exe','arp.exe','route.exe','getmac.exe','hostname.exe','whoami.exe','systeminfo.exe','tasklist.exe','driverquery.exe','gpresult.exe','gpupdate.exe','w32tm.exe','nltest.exe','netsh.exe','sfc.exe','dism.exe','chkdsk.exe','query.exe','klist.exe','powercfg.exe','wmic.exe','net.exe','sc.exe','fsutil.exe','manage-bde.exe','dsregcmd.exe')
if($exe -notin $allowed){ throw 'Executável não permitido.' }
$a=@(@($cfg.args) | Where-Object { $_ -ne $null } | ForEach-Object { [string]$_ })
foreach($x in $a){ if($x -match '[&|<>^`;]' -or $x.Length -gt 200){ throw 'Argumento inválido.' } }
try{ $oem=[Text.Encoding]::GetEncoding([Globalization.CultureInfo]::CurrentCulture.TextInfo.OEMCodePage); [Console]::OutputEncoding=$oem }catch{}
$sw=[Diagnostics.Stopwatch]::StartNew()
$prev=$ErrorActionPreference; $ErrorActionPreference='Continue'
try{ $lines=@(& $exe @a 2>&1 | ForEach-Object { ("$_" -replace '\x00','') }); $code=$LASTEXITCODE }finally{ $ErrorActionPreference=$prev }
$sw.Stop()
$text=(($lines | ForEach-Object { ($_ -split "`r")[-1].TrimEnd() }) -join "`n").Trim()
if($text.Length -gt 60000){ $text=$text.Substring(0,60000)+"`n[saída truncada]" }
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Comando=($exe+' '+($a -join ' ')).Trim(); Codigo=$code; DuracaoMs=$sw.ElapsedMilliseconds; Saida=$text}'''

# --------------------------------------------------------------------------
# Serviços
# --------------------------------------------------------------------------
SERVICES_LIST_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$protected=''' + "'" + PROTECTED_SERVICES_REGEX + "'" + r'''
$list=@(Get-CimInstance Win32_Service -ErrorAction Stop | Sort-Object DisplayName | ForEach-Object {
 $d=[string]$_.Description
 [PSCustomObject]@{Nome=[string]$_.Name; Exibicao=[string]$_.DisplayName; Estado=[string]$_.State; Inicio=[string]$_.StartMode;
  Conta=[string]$_.StartName; PID=$_.ProcessId; Descricao=$d.Substring(0,[math]::Min(260,$d.Length));
  Protegido=([string]$_.Name -match $protected); Alerta=($_.StartMode -eq 'Auto' -and $_.State -ne 'Running')}
})
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Quantidade=$list.Count; Servicos=$list;
 Nota='Serviços de segurança, auditoria e infraestrutura crítica são protegidos: o aplicativo não os interrompe nem altera o tipo de inicialização de nenhum serviço.'}'''

SERVICE_ACTION_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$name=[string]$cfg.service; $action=[string]$cfg.action
if($name -notmatch '^[a-zA-Z0-9_.@ -]{1,120}$'){ throw 'Nome de serviço inválido.' }
if($action -notin @('start','stop','restart')){ throw 'Ação inválida.' }
$protected=''' + "'" + PROTECTED_SERVICES_REGEX + "'" + r'''
$s=Get-Service -Name $name -ErrorAction Stop
if($action -ne 'start' -and ([string]$s.Name -match $protected)){ throw 'Serviço protegido (segurança/infraestrutura crítica). O aplicativo não o interrompe.' }
$w=Get-CimInstance Win32_Service -Filter ("Name='"+$s.Name+"'") -ErrorAction Stop
if($w.StartMode -eq 'Disabled'){ throw 'Serviço desativado (possivelmente por GPO). O aplicativo não altera o tipo de inicialização.' }
$before=[string]$s.Status
switch($action){
 'start' { if($s.Status -ne 'Running'){ Start-Service -InputObject $s -ErrorAction Stop } }
 'stop' { if($s.Status -ne 'Stopped'){ Stop-Service -InputObject $s -ErrorAction Stop } }
 'restart' { Restart-Service -InputObject $s -ErrorAction Stop }
}
$s.Refresh()
[PSCustomObject]@{Servico=$s.Name; Exibicao=$s.DisplayName; Acao=$action; Antes=$before; Depois=[string]$s.Status; Inicio=[string]$w.StartMode;
 Reversao=$(if($action -eq 'stop'){'Inicie o serviço novamente pelo módulo Serviços.'}else{'Não se aplica.'})}'''

# --------------------------------------------------------------------------
# Windows: reparo, eventos, dispositivos, inicialização, proteção do sistema
# --------------------------------------------------------------------------
DISM_SCAN_PS = r'''param($json)
$ErrorActionPreference='Stop'
$prevEAP=$ErrorActionPreference; $ErrorActionPreference='Continue'
try{
 $rawLines=@(& dism.exe /Online /Cleanup-Image /ScanHealth 2>&1 | ForEach-Object { "$_" })
 $exit=$LASTEXITCODE
}finally{ $ErrorActionPreference=$prevEAP }
$txt=(@($rawLines | ForEach-Object { ($_ -split "`r")[-1].Trim() } | Where-Object { $_ }) -join "`n").Trim()
[PSCustomObject]@{Ferramenta='DISM ScanHealth';Codigo=$exit;Resumo=$txt.Substring(0,[math]::Min(2600,$txt.Length));
 Aviso='Verificação completa do repositório de componentes (somente leitura; pode demorar vários minutos).'}'''

EVENTS_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$log=[string]$cfg.log; $hours=[int]$cfg.hours; $max=[int]$cfg.max; $levels=@($cfg.levels | ForEach-Object { [int]$_ })
if($log -notin @('System','Application','Setup','Microsoft-Windows-PrintService/Admin','Microsoft-Windows-PrintService/Operational','Microsoft-Windows-Diagnostics-Performance/Operational')){ throw 'Log não permitido.' }
if($hours -lt 1 -or $hours -gt 720){ throw 'Período inválido.' }
if($max -lt 1 -or $max -gt 300){ $max=100 }
$filter=@{LogName=$log; StartTime=(Get-Date).AddHours(-$hours)}
if($levels.Count){ $filter.Level=$levels }
$events=@(Get-WinEvent -FilterHashtable $filter -MaxEvents $max -ErrorAction SilentlyContinue | ForEach-Object {
 $m=[string]$_.Message
 [PSCustomObject]@{Quando=$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss'); Nivel=[string]$_.LevelDisplayName; Id=$_.Id; Origem=[string]$_.ProviderName; Mensagem=$m.Substring(0,[math]::Min(400,$m.Length))}
})
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Log=$log; Horas=$hours; Quantidade=$events.Count;
 Resumo=@($events | Group-Object Origem | Sort-Object Count -Descending | Select-Object -First 8 @{N='Origem';E={$_.Name}},Count); Eventos=$events}'''

DEVICES_PS = r'''param($json)
$ErrorActionPreference='Stop'
$codes=@{1='Não configurado corretamente';3='Driver corrompido ou memória insuficiente';10='Dispositivo não pode iniciar';12='Recursos insuficientes';14='Reinício necessário';18='Reinstalar drivers';19='Registro com problema';21='Removendo dispositivo';22='Desabilitado';24='Ausente ou sem drivers';28='Drivers não instalados';29='Desabilitado pelo firmware';31='Não funciona corretamente';32='Serviço do driver desabilitado';37='Falha ao inicializar driver';39='Driver corrompido ou ausente';43='Dispositivo relatou falha';45='Não conectado';52='Assinatura do driver não verificada'}
$problem=@(Get-CimInstance Win32_PnPEntity -ErrorAction Stop | Where-Object { $_.ConfigManagerErrorCode -and $_.ConfigManagerErrorCode -ne 0 } | ForEach-Object {
 $c=[int]$_.ConfigManagerErrorCode
 [PSCustomObject]@{Dispositivo=[string]$_.Name; Classe=[string]$_.PNPClass; Fabricante=[string]$_.Manufacturer; Codigo=$c; Significado=$(if($codes.ContainsKey($c)){$codes[$c]}else{'Consulte a documentação Microsoft do código'}); ID=[string]$_.PNPDeviceID}
})
$drivers=@(Get-CimInstance Win32_PnPSignedDriver -ErrorAction SilentlyContinue | Where-Object { $_.DeviceName -and $_.DeviceClass -in @('NET','DISPLAY','PRINTER','PORTS','USB','HDC','SCSIADAPTER','MEDIA','BLUETOOTH','IMAGE','SMARTCARDREADER') } |
 Sort-Object DeviceClass,DeviceName | Select-Object -First 250 @{N='Dispositivo';E={$_.DeviceName}},@{N='Classe';E={$_.DeviceClass}},@{N='Fornecedor';E={$_.DriverProviderName}},@{N='Versao';E={$_.DriverVersion}},@{N='Data';E={if($_.DriverDate){([datetime]$_.DriverDate).ToString('yyyy-MM-dd')}else{''}}},@{N='Assinado';E={$_.IsSigned}})
[PSCustomObject]@{Computador=$env:COMPUTERNAME; ComProblema=$problem; QuantidadeComProblema=$problem.Count; Drivers=$drivers;
 Nota='Somente leitura. Instale drivers apenas do fabricante/pacote homologado pela TI.'}'''

BOOT_PS = r'''param($json)
$ErrorActionPreference='Stop'
$os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
$fast=$null; try{ $fast=[int](Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -Name HiberbootEnabled -ErrorAction Stop).HiberbootEnabled }catch{}
$ev=@(Get-WinEvent -FilterHashtable @{LogName='System';Id=6005,6006,6008,41,1074;StartTime=(Get-Date).AddDays(-30)} -MaxEvents 60 -ErrorAction SilentlyContinue | ForEach-Object {
 $t=switch($_.Id){6005{'Inicialização do log de eventos'}6006{'Desligamento normal'}6008{'Desligamento inesperado'}41{'Reinício sem desligamento limpo (Kernel-Power)'}1074{'Reinício/desligamento solicitado'}}
 [PSCustomObject]@{Quando=$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss'); Id=$_.Id; Evento=$t}
})
$perf=@(Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational';Id=100} -MaxEvents 5 -ErrorAction SilentlyContinue | ForEach-Object {
 $x=[xml]$_.ToXml(); $ms=($x.Event.EventData.Data | Where-Object { $_.Name -eq 'BootTime' }).'#text'
 [PSCustomObject]@{Quando=$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss'); DuracaoBootSeg=$(if($ms){[math]::Round([double]$ms/1000,1)}else{$null})}
})
$startup=@(Get-CimInstance Win32_StartupCommand -ErrorAction SilentlyContinue | Select-Object -First 60 Name,Location,User)
[PSCustomObject]@{Computador=$env:COMPUTERNAME; UltimoBoot=$os.LastBootUpTime.ToString('yyyy-MM-dd HH:mm:ss'); InicializacaoRapida=$(if($fast -eq 1){'Ativada'}elseif($fast -eq 0){'Desativada'}else{'Não identificado'});
 DesligamentosInesperados30d=@($ev | Where-Object { $_.Id -in 6008,41 }).Count; Eventos=$ev; DuracaoBoot=$perf; ProgramasInicializacao=$startup;
 Nota='Somente leitura. Duração do boot depende do log Diagnostics-Performance (requer privilégio administrativo).'}'''

SYSTEM_PROTECTION_PS = r'''param($json)
$ErrorActionPreference='Stop'
$sr=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore' -ErrorAction SilentlyContinue
$pol=Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows NT\SystemRestore' -ErrorAction SilentlyContinue
$points=@(Get-ComputerRestorePoint -ErrorAction SilentlyContinue)
$policyDisabled=($pol -and ($pol.DisableSR -eq 1 -or $pol.DisableConfig -eq 1))
$enabled=($sr -and $sr.RPSessionInterval -ne 0) -or ($points.Count -gt 0)
$prev=$ErrorActionPreference; $ErrorActionPreference='Continue'
$storage=''
try{ $lines=@(& vssadmin.exe list shadowstorage 2>&1 | ForEach-Object { "$_" }); if($LASTEXITCODE -eq 0){ $storage=(($lines | Where-Object { $_ -match ':' } | ForEach-Object { $_.Trim() }) -join "`n") } }catch{} finally{ $ErrorActionPreference=$prev }
[PSCustomObject]@{Computador=$env:COMPUTERNAME; ProtecaoDoSistema=$(if($policyDisabled){'Desativada por política (GPO)'}elseif($enabled){'Ativada'}else{'Desativada ou não configurada'});
 BloqueadaPorPolitica=[bool]$policyDisabled; PontosExistentes=$points.Count; ArmazenamentoSombra=$storage;
 Orientacao=@('Criar ponto antes de manutenção que altere drivers, software ou registro.','A restauração do sistema nunca é executada automaticamente: use rstrui.exe na estação, com o usuário informado, se aprovado.','Pontos de restauração não substituem backup de arquivos.')
 Nota='O aplicativo não habilita a Proteção do Sistema nem altera a cota de armazenamento.'}'''

# --------------------------------------------------------------------------
# Limpeza de disco (analisar / personalizada / completa autorizada)
# --------------------------------------------------------------------------
CLEANUP_CATEGORIES = {
    'temp_usuarios': 'Temporários dos usuários (AppData\\Local\\Temp de cada perfil)',
    'temp_windows': 'Temporários do Windows (C:\\Windows\\Temp)',
    'miniaturas': 'Cache de miniaturas (thumbcache) de cada perfil',
    'relatorios_erro': 'Relatórios de erro do Windows arquivados (WER)',
    'cache_windows_update': 'Downloads do Windows Update (somente análise)',
    'logs_antigos': 'Logs antigos do Windows/CBS (somente análise)',
}
CLEANUP_DELETABLE = ('temp_usuarios', 'temp_windows', 'miniaturas', 'relatorios_erro')

CLEANUP_PLUS_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$days=[int]$cfg.days
if($days -lt 1 -or $days -gt 365){ throw 'Idade mínima entre 1 e 365 dias.' }
$commit=($cfg.commit -eq $true)
$selected=@($cfg.categories | ForEach-Object { [string]$_ })
$deletable=@('temp_usuarios','temp_windows','miniaturas','relatorios_erro')
$cutoff=(Get-Date).AddDays(-$days)
$root=[IO.Path]::GetPathRoot($env:windir)
$before=[math]::Round(([IO.DriveInfo]::new($root)).AvailableFreeSpace/1GB,2)
$profiles=@(Get-CimInstance Win32_UserProfile -ErrorAction Stop | Where-Object { -not $_.Special -and $_.LocalPath -match '^[a-zA-Z]:\\Users\\[^\\]+$' })
function Sweep($paths,$filter,$doDelete,$maxDepth){
 $st=[PSCustomObject]@{Encontrados=0;Bytes=[long]0;Removidos=0;Liberados=[long]0;EmUso=0;AcessoNegado=0;Ignorados=0;Inspecionados=0;Limite=$false}
 foreach($base in $paths){
  if(-not [IO.Directory]::Exists($base)){ continue }
  $q=New-Object 'System.Collections.Generic.Queue[object]'; $q.Enqueue(@{P=$base;D=0})
  while($q.Count -gt 0){
   $e=$q.Dequeue()
   try{ $items=[IO.Directory]::EnumerateFileSystemEntries([string]$e.P) }catch{ $st.AcessoNegado++; continue }
   try{
    foreach($it in $items){
     $st.Inspecionados++
     if($st.Inspecionados -gt 60000){ $st.Limite=$true; break }
     try{
      $at=[IO.File]::GetAttributes($it)
      if(($at -band [IO.FileAttributes]::ReparsePoint) -ne 0){ $st.Ignorados++; continue }
      if(($at -band [IO.FileAttributes]::Directory) -ne 0){ if([int]$e.D -lt $maxDepth){ $q.Enqueue(@{P=$it;D=([int]$e.D+1)}) }; continue }
      $fi=New-Object IO.FileInfo($it)
      if($fi.LastWriteTime -ge $cutoff){ $st.Ignorados++; continue }
      if($filter -and ($fi.Name -notlike $filter)){ $st.Ignorados++; continue }
      $st.Encontrados++; $st.Bytes+=[long]$fi.Length
      if($doDelete){
       try{ $len=[long]$fi.Length; [IO.File]::Delete($it); $st.Removidos++; $st.Liberados+=$len }
       catch [System.UnauthorizedAccessException]{ $st.AcessoNegado++ }
       catch{ $st.EmUso++ }
      }
     }catch{ $st.AcessoNegado++ }
    }
   }catch{ $st.AcessoNegado++ }
   if($st.Limite){ break }
  }
  if($st.Limite){ break }
 }
 return $st
}
$plan=[ordered]@{
 temp_usuarios=@{Paths=@($profiles | ForEach-Object { Join-Path $_.LocalPath 'AppData\Local\Temp' }); Filter=$null; Depth=6}
 temp_windows=@{Paths=@(Join-Path $env:windir 'Temp'); Filter=$null; Depth=6}
 miniaturas=@{Paths=@($profiles | ForEach-Object { Join-Path $_.LocalPath 'AppData\Local\Microsoft\Windows\Explorer' }); Filter='thumbcache_*.db'; Depth=0}
 relatorios_erro=@{Paths=@((Join-Path $env:ProgramData 'Microsoft\Windows\WER\ReportArchive'),(Join-Path $env:ProgramData 'Microsoft\Windows\WER\ReportQueue')); Filter=$null; Depth=4}
 cache_windows_update=@{Paths=@(Join-Path $env:windir 'SoftwareDistribution\Download'); Filter=$null; Depth=6}
 logs_antigos=@{Paths=@((Join-Path $env:windir 'Logs\CBS'),(Join-Path $env:windir 'Logs\DISM'),(Join-Path $env:windir 'Panther')); Filter='*.log'; Depth=2}
}
$results=@(foreach($k in $plan.Keys){
 if($selected.Count -and ($k -notin $selected)){ continue }
 $doDelete=$commit -and ($k -in $deletable)
 $s=Sweep $plan[$k].Paths $plan[$k].Filter $doDelete $plan[$k].Depth
 [PSCustomObject]@{Categoria=$k; Modo=$(if($doDelete){'Limpeza'}else{'Análise'}); Arquivos=$s.Encontrados; TamanhoMB=[math]::Round($s.Bytes/1MB,1);
  Removidos=$s.Removidos; LiberadosMB=[math]::Round($s.Liberados/1MB,1); EmUso=$s.EmUso; AcessoNegado=$s.AcessoNegado; Ignorados=$s.Ignorados; LimiteAtingido=$s.Limite}
})
$big=@()
if(-not $commit){
 $cands=@((Join-Path $env:windir 'Installer'),(Join-Path $env:windir 'WinSxS'),(Join-Path $env:windir 'SoftwareDistribution'),(Join-Path $env:ProgramData 'Package Cache'))
 foreach($p in $profiles){ $cands+=Join-Path $p.LocalPath 'Downloads'; $cands+=Join-Path $p.LocalPath 'AppData\Local\Temp' }
 $big=@(foreach($c in $cands){
  if(-not [IO.Directory]::Exists($c)){ continue }
  $sum=[long]0; $n=0; $cap=$false
  try{ foreach($f in [IO.Directory]::EnumerateFiles($c,'*',[IO.SearchOption]::AllDirectories)){ $n++; if($n -gt 40000){ $cap=$true; break }; try{ $sum+=(New-Object IO.FileInfo($f)).Length }catch{} } }catch{ }
  [PSCustomObject]@{Pasta=$c; TamanhoGB=[math]::Round($sum/1GB,2); Arquivos=$n; Estimado=$cap}
 } | Sort-Object TamanhoGB -Descending | Select-Object -First 12)
}
$after=[math]::Round(([IO.DriveInfo]::new($root)).AvailableFreeSpace/1GB,2)
$fail=@($results | Where-Object { $_.Modo -eq 'Limpeza' -and ($_.EmUso -gt 0 -or $_.AcessoNegado -gt 0 -or $_.LimiteAtingido) }).Count
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Modo=$(if($commit){'Limpeza executada'}else{'Análise; nada foi apagado'}); IdadeMinimaDias=$days;
 Perfis=$profiles.Count; Categorias=$results; EstimativaRecuperavelMB=[math]::Round((($results | Where-Object { $_.Categoria -in $deletable } | Measure-Object TamanhoMB -Sum).Sum),1);
 LiberadoTotalMB=[math]::Round((($results | Measure-Object LiberadosMB -Sum).Sum),1); EspacoLivreAntesGB=$before; EspacoLivreDepoisGB=$after;
 PastasGrandes=$big; Parcial=($fail -gt 0)
 Aviso='Nunca remove documentos, Downloads, Área de Trabalho, perfis, credenciais, dados de aplicativos nem arquivos do Windows. Arquivos em uso são preservados e contabilizados.'}'''

# --------------------------------------------------------------------------
# Inventário completo (hardware + software)
# --------------------------------------------------------------------------
INVENTORY_FULL_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
''' + COMMON_FUNCTIONS + r'''
$os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
$cs=Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
$bios=Get-CimInstance Win32_BIOS -ErrorAction SilentlyContinue
$board=Get-CimInstance Win32_BaseBoard -ErrorAction SilentlyContinue
$cpu=@(Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed)
$ram=@(Get-CimInstance Win32_PhysicalMemory -ErrorAction SilentlyContinue | Select-Object @{N='CapacidadeGB';E={FleuryGB $_.Capacity}},Speed,Manufacturer,PartNumber,DeviceLocator)
$disks=@(Get-CimInstance Win32_DiskDrive -ErrorAction SilentlyContinue | Select-Object Model,@{N='TamanhoGB';E={FleuryGB $_.Size}},InterfaceType,MediaType,Status)
$health=@(Get-PhysicalDisk -ErrorAction SilentlyContinue | Select-Object FriendlyName,@{N='Tipo';E={[string]$_.MediaType}},@{N='Saude';E={[string]$_.HealthStatus}})
$vols=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' -ErrorAction SilentlyContinue | Select-Object DeviceID,@{N='TotalGB';E={FleuryGB $_.Size}},@{N='LivreGB';E={FleuryGB $_.FreeSpace}},FileSystem)
$gpu=@(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Select-Object Name,DriverVersion,@{N='Resolucao';E={if($_.CurrentHorizontalResolution){[string]$_.CurrentHorizontalResolution+'x'+$_.CurrentVerticalResolution}else{''}}})
$nics=@(Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=True' -ErrorAction SilentlyContinue | Select-Object Description,MACAddress,@{N='IPv4';E={@($_.IPAddress | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' })}},DHCPEnabled)
$printers=@(Get-Printer -ErrorAction SilentlyContinue | Select-Object Name,DriverName,PortName,@{N='Status';E={[string]$_.PrinterStatus}})
$paths=@('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*')
$apps=@(Get-ItemProperty -Path $paths -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -and -not $_.SystemComponent -and -not $_.ParentKeyName } |
 Select-Object @{N='Nome';E={[string]$_.DisplayName}},@{N='Versao';E={[string]$_.DisplayVersion}},@{N='Fabricante';E={[string]$_.Publisher}},@{N='InstaladoEm';E={[string]$_.InstallDate}} | Sort-Object Nome -Unique)
$drivers=@(Get-CimInstance Win32_PnPSignedDriver -ErrorAction SilentlyContinue | Where-Object { $_.DeviceName -and $_.DriverProviderName -and $_.DriverProviderName -ne 'Microsoft' } |
 Sort-Object DeviceName -Unique | Select-Object -First 300 @{N='Dispositivo';E={$_.DeviceName}},@{N='Fornecedor';E={$_.DriverProviderName}},@{N='Versao';E={$_.DriverVersion}},@{N='Classe';E={$_.DeviceClass}})
$serial=''; if($cfg.includeSerial -eq $true -and $bios){ $serial=[string]$bios.SerialNumber }
[PSCustomObject]@{
 Computador=$env:COMPUTERNAME; Usuario=$(if($cs.UserName){[string]$cs.UserName}else{''}); Dominio=[string]$cs.Domain
 Fabricante=[string]$cs.Manufacturer; Modelo=[string]$cs.Model; NumeroSerie=$serial
 SistemaOperacional=[PSCustomObject]@{Nome=[string]$os.Caption; Versao=[string]$os.Version; Build=[string]$os.BuildNumber; Arquitetura=[string]$os.OSArchitecture; InstaladoEm=FleuryDate $os.InstallDate}
 BIOS=[PSCustomObject]@{Fabricante=[string]$bios.Manufacturer; Versao=[string]$bios.SMBIOSBIOSVersion; Data=FleuryDate $bios.ReleaseDate}
 PlacaMae=[PSCustomObject]@{Fabricante=[string]$board.Manufacturer; Produto=[string]$board.Product}
 CPU=$cpu; MemoriaTotalGB=[math]::Round([double]$cs.TotalPhysicalMemory/1GB,1); ModulosRAM=$ram
 Discos=$disks; SaudeDiscos=$health; Volumes=$vols; GPU=$gpu; Rede=$nics; Impressoras=$printers
 Drivers=$drivers; Software=$apps; QuantidadeSoftware=$apps.Count
 ColetadoEm=(Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
 Nota='Inventário local do computador-alvo. Nenhum dado é enviado a serviços externos.'
}'''

# Lista de programas instalados para o Software Center (por máquina e por perfil carregado).
INSTALLED_PROGRAMS_PS = r'''param($json)
$ErrorActionPreference='Stop'
$paths=@('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*')
$apps=@(Get-ItemProperty -Path $paths -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -and -not $_.SystemComponent -and -not $_.ParentKeyName } | ForEach-Object {
 $u=[string]$_.UninstallString
 [PSCustomObject]@{Nome=[string]$_.DisplayName; Versao=[string]$_.DisplayVersion; Fabricante=[string]$_.Publisher; InstaladoEm=[string]$_.InstallDate;
  TamanhoMB=$(if($_.EstimatedSize){[math]::Round([double]$_.EstimatedSize/1024,1)}else{$null}); Tipo=$(if($u -match 'msiexec'){'MSI'}elseif($u){'EXE'}else{'Desconhecido'}); Escopo='Máquina'}
} | Sort-Object Nome -Unique)
$winget=$false; try{ $winget=[bool](Get-Command winget.exe -ErrorAction Stop) }catch{ $c=Get-ChildItem -Path "$env:ProgramFiles\WindowsApps\Microsoft.DesktopAppInstaller_*__8wekyb3d8bbwe\winget.exe" -ErrorAction SilentlyContinue; $winget=[bool]$c }
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Quantidade=$apps.Count; Programas=$apps; WinGetDisponivel=$winget;
 Nota='Programas instalados por máquina (HKLM). Instalações individuais em perfis e apps MSIX podem não aparecer.'}'''

# Instalação a partir de pacote corporativo aprovado (MSI/EXE em compartilhamento interno),
# com verificação de SHA256 e, quando exigido, de assinatura Authenticode antes de executar.
INTERNAL_PACKAGE_PS = r'''param($json)
$ErrorActionPreference='Stop'
$cfg=$json | ConvertFrom-Json
$path=[string]$cfg.path; $sha=[string]$cfg.sha256; $kind=[string]$cfg.kind; $requireSig=($cfg.requireSignature -eq $true)
$argsList=@(@($cfg.args) | ForEach-Object { [string]$_ })
if($path -notmatch '^(\\\\[a-zA-Z0-9][a-zA-Z0-9.-]{0,126}\\|[a-zA-Z]:\\)[^*?"<>|]{1,240}\.(msi|exe)$'){ throw 'Caminho do instalador inválido.' }
if($sha -notmatch '^[a-fA-F0-9]{64}$'){ throw 'SHA256 obrigatório no catálogo.' }
foreach($x in $argsList){ if($x -match '[&|<>^`;]' -or $x.Length -gt 200){ throw 'Parâmetro de instalação inválido.' } }
$principal=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if(-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){ throw 'Requer privilégios administrativos no computador-alvo. Não há elevação automática.' }
if(-not (Test-Path -LiteralPath $path)){ throw 'Instalador inacessível a partir do computador-alvo (verifique permissões do compartilhamento).' }
$actual=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
if($actual -ne $sha.ToUpperInvariant()){ throw ('SHA256 divergente; instalação bloqueada. Esperado '+$sha+' obtido '+$actual) }
$sig=Get-AuthenticodeSignature -LiteralPath $path
if($requireSig -and $sig.Status -ne 'Valid'){ throw ('Assinatura digital exigida e inválida: '+[string]$sig.Status) }
$sw=[Diagnostics.Stopwatch]::StartNew()
if($kind -eq 'msi'){ $p=Start-Process -FilePath (Join-Path $env:windir 'System32\msiexec.exe') -ArgumentList (@('/i',('"'+$path+'"'))+$argsList) -Wait -PassThru -NoNewWindow }
else{ $p=Start-Process -FilePath $path -ArgumentList $argsList -Wait -PassThru -NoNewWindow }
$sw.Stop()
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Instalador=$path; SHA256=$actual; Assinatura=[string]$sig.Status; Assinante=$(if($sig.SignerCertificate){[string]$sig.SignerCertificate.Subject}else{''});
 Codigo=$p.ExitCode; DuracaoSeg=[math]::Round($sw.Elapsed.TotalSeconds,0); ReinicioNecessario=($p.ExitCode -eq 3010)}'''

WINGET_UPGRADE_LIST_PS = r'''param($json)
$ErrorActionPreference='Stop'
$winget=$null
$candidate=Get-ChildItem -Path "$env:ProgramFiles\WindowsApps\Microsoft.DesktopAppInstaller_*__8wekyb3d8bbwe\winget.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
if($candidate -and $candidate.Length -gt 0){ $winget=$candidate.FullName }
if(-not $winget){ $w=Get-Command winget.exe -ErrorAction SilentlyContinue; if($w -and $w.Source){ $winget=$w.Source } }
if(-not $winget){ throw 'WinGet indisponível neste computador/contexto.' }
$prev=$ErrorActionPreference; $ErrorActionPreference='Continue'
try{ $raw=@(& $winget upgrade --source winget --accept-source-agreements --disable-interactivity 2>&1 | ForEach-Object { "$_" }); $code=$LASTEXITCODE }finally{ $ErrorActionPreference=$prev }
$lines=@($raw | ForEach-Object { (($_ -replace '\x1b\[[0-9;]*[A-Za-z]','') -split "`r")[-1].TrimEnd() } | Where-Object { $_ -and $_ -notmatch '^[\\|/ -]+$' })
$text=($lines -join "`n"); if($text.Length -gt 20000){ $text=$text.Substring(0,20000) }
[PSCustomObject]@{Computador=$env:COMPUTERNAME; Codigo=$code; Saida=$text; Nota='Somente consulta. Atualize pelo catálogo aprovado (instalação via WinGet atualiza a versão).'}'''

ALL = {k: v for k, v in dict(globals()).items() if k.endswith('_PS') and isinstance(v, str)}
