"""Biblioteca de comandos do Terminal integrado.

Não existe campo de comando livre: cada entrada é um comando documentado
(nome, sintaxe, finalidade, privilégio, impacto e reversão) com parâmetros
tipados. Os argumentos são montados como lista e entregues ao executável via
``& $exe @args`` no computador-alvo, sem concatenação de texto. A linha de
comando exibida na interface é exatamente a executada.
Para trabalho livre e interativo, use "Abrir console visível" (janela real do
Windows, registrada pelo próprio Windows/EDR).
"""
import re

from network_tools import validate_count, validate_host

SERVICE_RE = re.compile(r'^[A-Za-z0-9_.@-]{1,120}$')
DOMAIN_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$')


def _param(kind, value, spec):
    if value in (None, '') and not spec.get('required'):
        return spec.get('default')
    if kind == 'host':
        return validate_host(value)
    if kind == 'int':
        return str(validate_count(value, spec.get('min', 1), spec.get('max', 100), spec.get('default')))
    if kind == 'port':
        return str(validate_count(value, 1, 65535, spec.get('default')))
    if kind == 'service':
        if not isinstance(value, str) or not SERVICE_RE.fullmatch(value.strip()):
            raise ValueError('Nome de serviço inválido.')
        return value.strip()
    if kind == 'domain':
        if not isinstance(value, str) or not DOMAIN_RE.fullmatch(value.strip()):
            raise ValueError('Domínio inválido.')
        return value.strip()
    if kind == 'choice':
        if value not in spec['choices']:
            raise ValueError('Opção inválida.')
        return value
    raise ValueError('Tipo de parâmetro desconhecido.')


# (key, categoria, nome, exe, args (com {param}), params, privilégio, tipo, impacto, reversão, finalidade)
COMMANDS = [
    ('ipconfig-all', 'Rede', 'ipconfig /all', 'ipconfig.exe', ['/all'], [], 'usuario', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Exibe adaptadores, IP, máscara, gateway, DNS, DHCP e MAC.'),
    ('ipconfig-flushdns', 'Rede', 'ipconfig /flushdns', 'ipconfig.exe', ['/flushdns'], [], 'usuario', 'alteracao',
     'Limpa o cache do resolvedor DNS; nomes são consultados novamente.', 'Não precisa de reversão; o cache é reconstruído.',
     'Corrige resolução com registros antigos em cache.'),
    ('ipconfig-renew', 'Rede', 'ipconfig /renew', 'ipconfig.exe', ['/renew'], [], 'administrador', 'alteracao',
     'Renova a concessão DHCP; a conexão pode oscilar e o IP pode mudar (sessão remota pode cair).', 'Nova renovação ou reinício do adaptador.',
     'Recupera IP quando o DHCP falhou (APIPA 169.254.x.x).'),
    ('ipconfig-displaydns', 'Rede', 'ipconfig /displaydns', 'ipconfig.exe', ['/displaydns'], [], 'usuario', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Mostra o cache DNS local.'),
    ('ping', 'Rede', 'ping', 'ping.exe', ['-n', '{count}', '{host}'],
     [{'name': 'host', 'type': 'host', 'label': 'Destino', 'required': True},
      {'name': 'count', 'type': 'int', 'label': 'Quantidade', 'min': 1, 'max': 50, 'default': 4}],
     'usuario', 'diagnostico', 'Somente leitura (ICMP).', 'Não se aplica.', 'Mede latência e perda de pacotes a partir do computador-alvo.'),
    ('tracert', 'Rede', 'tracert -d', 'tracert.exe', ['-d', '-h', '{hops}', '{host}'],
     [{'name': 'host', 'type': 'host', 'label': 'Destino', 'required': True},
      {'name': 'hops', 'type': 'int', 'label': 'Saltos máximos', 'min': 1, 'max': 30, 'default': 20}],
     'usuario', 'diagnostico', 'Somente leitura.', 'Não se aplica.', 'Rastreia a rota até o destino.'),
    ('pathping', 'Rede', 'pathping -n', 'pathping.exe', ['-n', '-q', '10', '-h', '15', '{host}'],
     [{'name': 'host', 'type': 'host', 'label': 'Destino', 'required': True}],
     'usuario', 'diagnostico', 'Somente leitura; demora alguns minutos.', 'Não se aplica.', 'Rota com estatística de perda por salto.'),
    ('nslookup', 'Rede', 'nslookup', 'nslookup.exe', ['{host}'],
     [{'name': 'host', 'type': 'host', 'label': 'Nome ou IP', 'required': True}],
     'usuario', 'diagnostico', 'Somente leitura.', 'Não se aplica.', 'Consulta DNS pelo servidor configurado.'),
    ('netstat', 'Rede', 'netstat -ano', 'netstat.exe', ['-ano'], [], 'usuario', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Lista conexões e portas com PID.'),
    ('arp', 'Rede', 'arp -a', 'arp.exe', ['-a'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.', 'Tabela ARP (IP x MAC) da rede local.'),
    ('route-print', 'Rede', 'route print', 'route.exe', ['print'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.', 'Tabela de rotas.'),
    ('getmac', 'Rede', 'getmac /v', 'getmac.exe', ['/v'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.', 'Endereços MAC por adaptador.'),
    ('wlan', 'Rede', 'netsh wlan show interfaces', 'netsh.exe', ['wlan', 'show', 'interfaces'], [], 'usuario', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Sinal, SSID e canal do Wi-Fi.'),
    ('proxy', 'Rede', 'netsh winhttp show proxy', 'netsh.exe', ['winhttp', 'show', 'proxy'], [], 'usuario', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Proxy WinHTTP do sistema.'),
    ('hostname', 'Sistema', 'hostname', 'hostname.exe', [], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.', 'Nome do computador.'),
    ('whoami', 'Sistema', 'whoami /all', 'whoami.exe', ['/all'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'Identidade, grupos e privilégios da sessão que executa o comando.'),
    ('systeminfo', 'Sistema', 'systeminfo', 'systeminfo.exe', [], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'Resumo do sistema, hotfixes e memória.'),
    ('query-user', 'Sistema', 'query user', 'query.exe', ['user'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'Sessões de usuários conectados (console/RDP).'),
    ('tasklist', 'Sistema', 'tasklist /v', 'tasklist.exe', ['/v', '/fo', 'table'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'Processos em execução.'),
    ('driverquery', 'Drivers', 'driverquery /v', 'driverquery.exe', ['/v', '/fo', 'table'], [], 'usuario', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Drivers instalados e estado.'),
    ('gpresult', 'Políticas', 'gpresult /r', 'gpresult.exe', ['/r'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'GPOs aplicadas ao computador e usuário.'),
    ('gpupdate', 'Políticas', 'gpupdate /force', 'gpupdate.exe', ['/force'], [], 'administrador', 'alteracao',
     'Reaplica políticas de grupo; pode solicitar logoff/reinício para algumas políticas.', 'Não há reversão; as políticas do domínio prevalecem.',
     'Aplica imediatamente políticas recém-publicadas.'),
    ('w32tm', 'Sistema', 'w32tm /query /status', 'w32tm.exe', ['/query', '/status'], [], 'usuario', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Sincronização de horário (Kerberos falha com relógio errado).'),
    ('nltest-dc', 'Domínio', 'nltest /dsgetdc', 'nltest.exe', ['/dsgetdc:{domain}'],
     [{'name': 'domain', 'type': 'domain', 'label': 'Domínio AD', 'required': True}],
     'usuario', 'diagnostico', 'Somente leitura.', 'Não se aplica.', 'Localiza controlador de domínio.'),
    ('dsregcmd', 'Domínio', 'dsregcmd /status', 'dsregcmd.exe', ['/status'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'Estado de ingresso no Entra ID/AD.'),
    ('klist', 'Domínio', 'klist', 'klist.exe', [], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.', 'Tíquetes Kerberos da sessão.'),
    ('sc-query', 'Serviços', 'sc query', 'sc.exe', ['query', '{service}'],
     [{'name': 'service', 'type': 'service', 'label': 'Serviço', 'required': True}],
     'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.', 'Estado detalhado de um serviço.'),
    ('sc-qc', 'Serviços', 'sc qc', 'sc.exe', ['qc', '{service}'],
     [{'name': 'service', 'type': 'service', 'label': 'Serviço', 'required': True}],
     'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.', 'Configuração (caminho, conta, dependências) de um serviço.'),
    ('powercfg', 'Energia', 'powercfg /list', 'powercfg.exe', ['/list'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'Planos de energia.'),
    ('sfc-verify', 'Reparo', 'sfc /verifyonly', 'sfc.exe', ['/verifyonly'], [], 'administrador', 'diagnostico',
     'Somente verificação; não altera arquivos.', 'Não se aplica.', 'Verifica integridade de arquivos protegidos do Windows.'),
    ('dism-check', 'Reparo', 'DISM /CheckHealth', 'dism.exe', ['/Online', '/Cleanup-Image', '/CheckHealth'], [], 'administrador', 'diagnostico',
     'Somente leitura.', 'Não se aplica.', 'Verificação rápida do repositório de componentes.'),
    ('chkdsk-scan', 'Disco', 'chkdsk C: /scan', 'chkdsk.exe', ['C:', '/scan'], [], 'administrador', 'diagnostico',
     'Verificação online; aumenta I/O durante a execução.', 'Não se aplica.', 'Verifica o sistema de arquivos sem desmontar o volume.'),
    ('fsutil-dirty', 'Disco', 'fsutil dirty query C:', 'fsutil.exe', ['dirty', 'query', 'C:'], [], 'administrador', 'consulta',
     'Somente leitura.', 'Não se aplica.', 'Indica se o volume está marcado para verificação.'),
    ('bitlocker', 'Disco', 'manage-bde -status', 'manage-bde.exe', ['-status'], [], 'administrador', 'consulta',
     'Somente leitura; não exibe chaves de recuperação.', 'Não se aplica.', 'Estado de criptografia BitLocker.'),
    ('net-use', 'Rede', 'net use', 'net.exe', ['use'], [], 'usuario', 'consulta', 'Somente leitura.', 'Não se aplica.',
     'Unidades de rede mapeadas na sessão que executa o comando.'),
]

_BY_KEY = {c[0]: c for c in COMMANDS}


def catalog():
    items = []
    for key, cat, name, exe, args, params, priv, kind, impact, rev, purpose in COMMANDS:
        items.append({'key': key, 'category': cat, 'shell': 'CMD', 'name': name, 'syntax': ' '.join([exe] + args),
                      'params': params, 'privilege': priv, 'kind': kind, 'impact': impact, 'reversible': rev,
                      'purpose': purpose, 'confirm': kind == 'alteracao'})
    return items


def build(key, values):
    """Valida parâmetros e devolve (exe, lista_de_argumentos, linha_exibida)."""
    entry = _BY_KEY.get(key)
    if entry is None:
        raise ValueError('Comando não pertence à biblioteca aprovada.')
    _, _, _, exe, args, params, *_ = entry
    values = values if isinstance(values, dict) else {}
    resolved = {}
    for spec in params:
        resolved[spec['name']] = _param(spec['type'], values.get(spec['name']), spec)
    final = []
    for token in args:
        out = token
        for name, val in resolved.items():
            out = out.replace('{' + name + '}', str(val))
        if '{' in out:
            raise ValueError('Parâmetro obrigatório ausente.')
        final.append(out)
    return exe, final, ' '.join([exe] + final)


def entry(key):
    if key not in _BY_KEY:
        raise ValueError('Comando não pertence à biblioteca aprovada.')
    return _BY_KEY[key]
