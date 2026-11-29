"""Descoberta limitada a segmentos privados autorizados; sem autenticação ou mudanças."""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import socket

PORTS = (5985, 5986, 3389, 445, 9100, 631, 443, 80)


def classify(ports):
    ports = set(ports)
    if ports & {5985, 5986, 3389, 445}:
        return 'computer', 'Serviço de computador detectado; confirmar no inventário Windows.'
    if ports & {9100, 631}:
        return 'printer', 'Serviço de impressão detectado; classificação provável.'
    return 'unknown', 'Tipo não confirmado; classifique após verificar o equipamento.'


def _check_port(target, port):
    try:
        with socket.create_connection((target, port), timeout=0.5):
            return port
    except OSError:
        return None


def probe(target, ping):
    with ThreadPoolExecutor(max_workers=len(PORTS)) as pool:
        opened = [port for port in pool.map(lambda p: _check_port(target, p), PORTS) if port is not None]
    alive = bool(opened) or ping(target)
    kind, evidence = classify(opened)
    return {'alive': alive, 'device_type': kind, 'evidence': evidence,
            'ports': opened}


def validate_segments(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 8:
        raise ValueError('Informe de 1 a 8 segmentos privados, com até 4096 endereços no total.')
    result = []
    blocks = [ipaddress.ip_network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')]
    for value in values:
        try:
            subnet = ipaddress.ip_network(value, strict=False)
        except (TypeError, ValueError) as exc:
            raise ValueError('Segmento inválido.') from exc
        if subnet.version != 4 or subnet.num_addresses > 4096 or not any(subnet.subnet_of(b) for b in blocks):
            raise ValueError('Use segmentos IPv4 privados de /20 ou menores, até 4096 endereços no total.')
        if str(subnet) not in result:
            result.append(str(subnet))
    collapsed=list(ipaddress.collapse_addresses(ipaddress.ip_network(x) for x in result))
    if sum(n.num_addresses for n in collapsed)>4096:
        raise ValueError('Limite de 4096 endereços por descoberta. Divida a rede em segmentos.')
    return [str(n) for n in collapsed]
