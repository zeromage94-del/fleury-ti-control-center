"""Ferramentas de rede executadas na estação do técnico (este computador).

Executáveis nativos do Windows chamados com lista de argumentos (sem shell e
sem concatenação de texto). O destino é validado como hostname/IPv4. Também
inclui consulta de estado Zebra (~HS / ~HI), que não imprime nada e só é
enviada após o técnico confirmar que o equipamento é compatível com ZPL.
"""
import ipaddress
import os
import re
import socket
import time

import operations

HOST_RE = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}$')
WIN = os.name == 'nt'
CONSOLE_ENCODING = 'oem' if WIN else 'utf-8'


def validate_host(value):
    if not isinstance(value, str):
        raise ValueError('Informe um hostname ou IPv4.')
    value = value.strip()
    if not HOST_RE.fullmatch(value) or '..' in value or value.endswith('-'):
        raise ValueError('Destino inválido: use hostname, FQDN ou IPv4.')
    if all(c in '0123456789.' for c in value):
        try:
            ipaddress.IPv4Address(value)
        except ValueError:
            raise ValueError('Endereço IPv4 inválido.')
    return value


def validate_count(value, low=1, high=50, default=4):
    if value in (None, ''):
        return default
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError('Quantidade inválida.')
    if not low <= value <= high:
        raise ValueError(f'Quantidade entre {low} e {high}.')
    return value


def validate_ports(value):
    if isinstance(value, (int, str)):
        value = [x for x in re.split(r'[,\s]+', str(value)) if x]
    if not isinstance(value, list) or not 1 <= len(value) <= 20:
        raise ValueError('Informe de 1 a 20 portas TCP.')
    ports = []
    for item in value:
        try:
            port = int(item)
        except (TypeError, ValueError):
            raise ValueError('Porta inválida.')
        if not 1 <= port <= 65535:
            raise ValueError('Porta fora do intervalo 1-65535.')
        ports.append(port)
    return list(dict.fromkeys(ports))


def _native(args, timeout):
    if not WIN:
        raise RuntimeError('Ferramenta de rede da estação requer Windows.')
    started = time.monotonic()
    code, out, err = operations.run_process(args, timeout, encoding=CONSOLE_ENCODING)
    text = ((out or '') + ('\n' + err if err else '')).replace('\r', '').strip()
    if len(text) > 60000:
        text = text[:60000] + '\n[saída truncada]'
    return {'Origem': socket.gethostname(), 'Comando': ' '.join(args), 'Codigo': code,
            'DuracaoMs': int((time.monotonic() - started) * 1000), 'Saida': text}


def ping(host, count=4):
    host, count = validate_host(host), validate_count(count)
    result = _native(['ping.exe', '-n', str(count), '-w', '2000', host], 10 + count * 3)
    m = re.search(r'(\d+)%', result['Saida'])
    result['PerdaPct'] = int(m.group(1)) if m else None
    times = [int(x) for x in re.findall(r'[=<](\d+)\s*ms', result['Saida'])]
    result['MediaMs'] = round(sum(times) / len(times), 1) if times else None
    return result


def tracert(host, hops=30):
    host, hops = validate_host(host), validate_count(hops, 1, 30, 30)
    result = _native(['tracert.exe', '-d', '-h', str(hops), '-w', '1500', host], 30 + hops * 8)
    result['Saltos'] = [l.strip() for l in result['Saida'].splitlines() if re.match(r'^\s*\d+\s', l)]
    return result


def nslookup(host, server=''):
    host = validate_host(host)
    args = ['nslookup.exe', host]
    if server:
        args.append(validate_host(server))
    return _native(args, 25)


def ipconfig(action='all'):
    allowed = {'all': '/all', 'flushdns': '/flushdns', 'displaydns': '/displaydns', 'release': '/release', 'renew': '/renew'}
    if action not in allowed:
        raise ValueError('Ação ipconfig não permitida.')
    return _native(['ipconfig.exe', allowed[action]], 90 if action in ('release', 'renew') else 30)


def arp_table():
    return _native(['arp.exe', '-a'], 20)


def netstat():
    return _native(['netstat.exe', '-ano'], 30)


def port_test(host, ports):
    host, ports = validate_host(host), validate_ports(ports)
    results = []
    for port in ports:
        ctx = operations.current()
        if ctx:
            ctx.check()
        started = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=2.5):
                state = 'Aberta'
        except socket.timeout:
            state = 'Tempo limite'
        except ConnectionRefusedError:
            state = 'Recusada'
        except OSError as exc:
            state = 'Falha: ' + (exc.strerror or str(exc))[:120]
        results.append({'Porta': port, 'Estado': state, 'TempoMs': int((time.monotonic() - started) * 1000)})
    return {'Origem': socket.gethostname(), 'Destino': host, 'Resultados': results}


# ---------------- Zebra: ~HS (status) e ~HI (identificação) -----------------
ZEBRA_PORTS = (9100, 6101)


def _zebra_query(ip, port, command, frames):
    with socket.create_connection((ip, port), timeout=3) as sock:
        sock.settimeout(3)
        sock.sendall(command)
        data = b''
        deadline = time.monotonic() + 4
        while data.count(b'\x03') < frames and time.monotonic() < deadline and len(data) < 4096:
            try:
                chunk = sock.recv(1024)
            except socket.timeout:
                break
            if not chunk:
                break
            data += chunk
    return [part.split(b'\x02')[-1].decode('ascii', 'replace').strip()
            for part in data.split(b'\x03') if part.strip()]


def parse_host_status(frames):
    """Interpreta a resposta ~HS (Manual de programação ZPL II, seção ~HS)."""
    flags = {}
    if len(frames) >= 1:
        a = frames[0].split(',')
        if len(a) >= 12:
            flags.update({'SemPapel': a[1] == '1', 'Pausada': a[2] == '1', 'ComprimentoEtiquetaDots': a[3],
                          'FormatosNoBuffer': a[4], 'BufferCheio': a[5] == '1', 'RAMCorrompida': a[9] == '1',
                          'TemperaturaBaixa': a[10] == '1', 'TemperaturaAlta': a[11] == '1'})
    if len(frames) >= 2:
        b = frames[1].split(',')
        if len(b) >= 9:
            flags.update({'CabecoteAberto': b[2] == '1', 'SemRibbon': b[3] == '1',
                          'TransferenciaTermica': b[4] == '1', 'ModoImpressao': b[5],
                          'EtiquetaAguardandoRetirada': b[7] == '1', 'EtiquetasRestantesLote': b[8]})
    problems = [label for key, label in (
        ('SemPapel', 'Sem mídia/papel'), ('Pausada', 'Impressora pausada'), ('BufferCheio', 'Buffer cheio'),
        ('RAMCorrompida', 'RAM corrompida'), ('TemperaturaBaixa', 'Temperatura abaixo do limite'),
        ('TemperaturaAlta', 'Temperatura acima do limite'), ('CabecoteAberto', 'Cabeçote aberto'),
        ('SemRibbon', 'Sem ribbon (modo transferência térmica)')) if flags.get(key)]
    return flags, problems


def zebra_status(ip, port=9100):
    try:
        address = ipaddress.IPv4Address(str(ip).strip())
    except ValueError:
        raise ValueError('Informe o IPv4 da impressora Zebra.')
    if not address.is_private:
        raise ValueError('Somente impressoras em endereços IPv4 internos.')
    port = int(port or 9100)
    if port not in ZEBRA_PORTS:
        raise ValueError('Porta permitida: 9100 (RAW) ou 6101.')
    ip = str(address)
    try:
        identity = _zebra_query(ip, port, b'~HI', 1)
        status = _zebra_query(ip, port, b'~HS', 3)
    except OSError as exc:
        raise RuntimeError(f'Sem comunicação com {ip}:{port} ({exc.strerror or exc}).')
    if not status:
        raise RuntimeError('A impressora aceitou a conexão mas não respondeu ao ~HS. '
                           'Verifique se o modelo usa linguagem ZPL e se a porta está correta.')
    flags, problems = parse_host_status(status)
    ident = identity[0].split(',') if identity else []
    return {'Origem': socket.gethostname(), 'Impressora': ip, 'Porta': port,
            'Identificacao': {'Modelo': ident[0] if ident else '', 'Firmware': ident[1] if len(ident) > 1 else '',
                              'DotsPorMm': ident[2] if len(ident) > 2 else '', 'MemoriaKB': ident[3] if len(ident) > 3 else ''},
            'Estado': flags, 'Problemas': problems, 'Pronta': not problems, 'RespostaBruta': status,
            'Nota': 'Consultas ~HI/~HS são somente leitura: não imprimem, não calibram e não alteram configuração.'}
