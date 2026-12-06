"""Limpeza de TEMP em Python puro, sem PowerShell, para a máquina local.

Replica as regras conservadoras de ``maintenance.CLEANUP_PS``: remove apenas
arquivos ``.tmp``/``.temp`` antigos nas pastas Temp dos perfis locais e em
``Windows\\Temp``. Nunca toca em fotos, documentos, logs, etiquetas, dados
ZPL/TEF, exportações, instaladores ou arquivos sem extensão. Pontos de
reparo (links/junctions) são ignorados; arquivos em uso ou protegidos falham
na remoção e são apenas contados, nunca forçados.

Pensado para as estações fracas de recepção (muitos perfis logados, disco
cheio de TEMP): como não cria processo ``powershell.exe``, reduz alertas do
EDR/Trellix e roda bem mais rápido do que a via remota. A varredura remota
(outra máquina) continua pelo PowerShell/WinRM em ``maintenance.CLEANUP_PS``.
"""
import os
import socket
import stat
import time

ALLOWED_EXT = ('.tmp', '.temp')
# Perfis de sistema que nunca são varridos (equivalente a Win32_UserProfile.Special).
SPECIAL_PROFILES = {'public', 'default', 'default user', 'all users',
                    'defaultuser0', 'wdagutilityaccount'}
MAX_DEPTH = 5
VISIT_LIMIT = 12000
_REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)

AVISO = ('Somente arquivos .tmp/.temp antigos em TEMP. Preserva logs, imagens, '
         'documentos, etiquetas e demais formatos. Arquivos em uso são ignorados.')


def validate_days(days):
    try:
        days = int(days)
    except (TypeError, ValueError):
        raise ValueError('Informe idade mínima válida para temporários.')
    if not 7 <= days <= 365:
        raise ValueError('Idade mínima de 7 a 365 dias.')
    return days


def user_profile_roots():
    """Retorna (lista de pastas Temp a inspecionar, número de perfis de usuário).

    Inclui ``Windows\\Temp`` e ``AppData\\Local\\Temp`` de cada perfil local em
    ``C:\\Users`` (inclusive usuários desconectados), exceto perfis de sistema.
    """
    roots = []
    windir = os.environ.get('windir') or os.environ.get('SystemRoot') or r'C:\Windows'
    roots.append(os.path.join(windir, 'Temp'))
    system_drive = os.environ.get('SystemDrive') or 'C:'
    if not system_drive.endswith('\\'):
        system_drive += '\\'
    users_dir = os.path.join(system_drive, 'Users')
    profiles = 0
    try:
        for entry in os.scandir(users_dir):
            name = entry.name
            if name.lower() in SPECIAL_PROFILES or name.startswith('.'):
                continue
            try:
                if not entry.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            profiles += 1
            roots.append(os.path.join(entry.path, 'AppData', 'Local', 'Temp'))
    except OSError:
        pass
    return roots, profiles


def _is_reparse(entry):
    try:
        if entry.is_symlink():
            return True
    except OSError:
        return True
    try:
        attrs = entry.stat(follow_symlinks=False).st_file_attributes
    except (OSError, AttributeError):
        return False
    return bool(attrs & _REPARSE)


def scan_roots(roots, cutoff_ts, commit=False):
    """Varredura conservadora com limite de profundidade e de itens inspecionados."""
    found = deleted = failures = skipped = visited = 0
    potential = freed = 0
    capped = False
    for root in roots:
        if capped:
            break
        if not os.path.isdir(root):
            continue
        queue = [(root, 0)]
        while queue:
            path, depth = queue.pop(0)
            try:
                entries = list(os.scandir(path))
            except OSError:
                failures += 1
                continue
            for entry in entries:
                visited += 1
                if visited > VISIT_LIMIT:
                    capped = True
                    break
                try:
                    if _is_reparse(entry):
                        skipped += 1
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if depth < MAX_DEPTH:
                            queue.append((entry.path, depth + 1))
                        continue
                    info = entry.stat(follow_symlinks=False)
                    if info.st_mtime >= cutoff_ts:
                        skipped += 1
                        continue
                    if os.path.splitext(entry.name)[1].lower() not in ALLOWED_EXT:
                        skipped += 1
                        continue
                    size = info.st_size
                    found += 1
                    potential += size
                    if commit:
                        try:
                            os.remove(entry.path)
                            deleted += 1
                            freed += size
                        except OSError:
                            # Arquivo em uso/protegido: nunca forçar.
                            failures += 1
                except OSError:
                    failures += 1
            if capped:
                break
    return {'found': found, 'potential': potential, 'deleted': deleted,
            'freed': freed, 'failures': failures, 'skipped': skipped,
            'visited': visited, 'capped': capped}


def _mb(value):
    return round(value / (1024 * 1024), 1)


def cleanup_local_temps(days=14, commit=False):
    """Executa (ou simula) a limpeza de TEMP da própria máquina em Python puro.

    Retorna as mesmas chaves de ``maintenance.CLEANUP_PS`` para a interface
    existente, acrescentando ``Motor`` para deixar claro que não houve
    PowerShell.
    """
    days = validate_days(days)
    roots, profiles = user_profile_roots()
    cutoff_ts = time.time() - days * 86400
    stats = scan_roots(roots, cutoff_ts, bool(commit))
    return {
        'Modo': 'Limpeza executada' if commit else 'Simulação; nada foi apagado',
        'Motor': 'Python local (sem PowerShell)',
        'IdadeMinimaDias': days,
        'PerfisInspecionados': profiles,
        'PastasTemporarias': len(roots),
        'ArquivosElegiveis': stats['found'],
        'PotencialMB': _mb(stats['potential']),
        'ArquivosRemovidos': stats['deleted'],
        'LiberadosMB': _mb(stats['freed']),
        'Falhas': stats['failures'],
        'Ignorados': stats['skipped'],
        'ItensInspecionados': stats['visited'],
        'LimiteAtingido': stats['capped'],
        'Aviso': AVISO,
    }


def local_identifiers():
    """Nomes e IPs que identificam esta máquina, em minúsculas (sem PowerShell)."""
    ids = {'localhost', '127.0.0.1', '::1'}
    try:
        host = socket.gethostname()
        if host:
            ids.add(host.lower())
    except OSError:
        host = ''
    try:
        fqdn = socket.getfqdn()
        if fqdn:
            ids.add(fqdn.lower())
    except OSError:
        pass
    for name in (host, ''):
        try:
            _, _, addrs = socket.gethostbyname_ex(name or socket.gethostname())
            ids.update(a.lower() for a in addrs)
        except OSError:
            pass
    return ids


def is_local_target(target):
    """True se o alvo é a própria estação (decisão feita em Python puro)."""
    if not isinstance(target, str):
        return False
    t = target.strip().lower()
    if not t:
        return False
    return t in local_identifiers()
