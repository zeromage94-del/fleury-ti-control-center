"""Motor central de operações do Fleury TI Control Center.

Cada operação é definida por uma especificação fechada (``OpSpec``): nome,
categoria, privilégio, necessidade de confirmação, escopo de execução,
tempo-limite e função executora. O navegador só informa a chave da operação,
o computador-alvo e parâmetros que são validados pela própria especificação.

O motor registra no SQLite: identificador, operação, alvo, usuário Windows,
parâmetros sanitizados, privilégio, estado, código de retorno, saída, erros,
horários e duração. Operações rodam em segundo plano (a interface nunca espera
o término), podem ser canceladas e operações de escrita conflitantes no mesmo
alvo são recusadas enquanto outra estiver em andamento.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import os
import subprocess
import threading
import time
import uuid

KINDS = {
    'consulta': 'Consulta',
    'diagnostico': 'Diagnóstico',
    'alteracao': 'Alteração',
    'instalacao': 'Instalação',
    'remocao': 'Remoção',
    'manutencao': 'Manutenção',
}
# Categorias que alteram o computador. Somente uma por alvo de cada vez.
WRITE_KINDS = {'alteracao', 'instalacao', 'remocao', 'manutencao'}
PRIVILEGES = {'usuario': 'Usuário', 'administrador': 'Administrador'}
SCOPES = {
    'target': 'Computador-alvo (local ou remoto via WinRM)',
    'station': 'Estação do técnico (este computador)',
}
FINAL_STATES = {'succeeded', 'failed', 'cancelled', 'timeout', 'interrupted', 'partial'}
MAX_RESULT_CHARS = 250_000
SENSITIVE_KEYS = ('password', 'senha', 'token', 'secret', 'segredo', 'credential', 'credencial', 'zpl', 'pan', 'cartao', 'card')


class OperationCancelled(RuntimeError):
    pass


@dataclass
class OpSpec:
    key: str
    label: str
    kind: str
    run: object
    privilege: str = 'administrador'
    confirm: bool = False
    scope: str = 'target'
    timeout: int = 90
    validate: object = None
    impact: str = 'Somente leitura; não altera o computador.'
    reversible: str = 'Não se aplica.'
    computer_only: bool = True
    remote: bool = True
    group: str = 'Geral'
    description: str = ''
    success: object = None  # função opcional resultado -> (estado, mensagem)

    def public(self):
        return {'key': self.key, 'label': self.label, 'kind': self.kind, 'kind_label': KINDS[self.kind],
                'privilege': self.privilege, 'privilege_label': PRIVILEGES[self.privilege],
                'confirm': self.confirm, 'scope': self.scope, 'scope_label': SCOPES[self.scope],
                'timeout': self.timeout, 'impact': self.impact, 'reversible': self.reversible,
                'remote': self.remote, 'group': self.group, 'description': self.description}


@dataclass
class Context:
    """Estado de uma operação em execução, visível ao executor PowerShell."""
    op_id: str
    deadline: float
    cancel_event: threading.Event = field(default_factory=threading.Event)
    processes: list = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)
    progress: str = ''

    def register(self, process):
        with self.lock:
            self.processes.append(process)
        if self.cancel_event.is_set():
            kill_tree(process)

    def unregister(self, process):
        with self.lock:
            if process in self.processes:
                self.processes.remove(process)

    def check(self):
        if self.cancel_event.is_set():
            raise OperationCancelled('Operação cancelada pelo técnico.')

    def remaining(self):
        return max(0.5, self.deadline - time.monotonic())


_local = threading.local()


def current():
    """Contexto da operação desta thread (ou None fora do motor)."""
    return getattr(_local, 'ctx', None)


def kill_tree(process):
    """Encerra o processo e seus filhos. Nunca deixa PowerShell órfão."""
    if process.poll() is not None:
        return
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if process.poll() is None:
            process.kill()
    except Exception:
        try:
            process.kill()
        except Exception:
            pass


def run_process(args, timeout, encoding='utf-8'):
    """Executa um processo sem shell, respeitando timeout e cancelamento.

    Retorna (returncode, stdout, stderr). Levanta RuntimeError em timeout e
    OperationCancelled em cancelamento, sempre encerrando a árvore do processo.
    """
    ctx = current()
    if ctx is not None:
        timeout = min(timeout, ctx.remaining())
    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                               encoding=encoding, errors='replace',
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if ctx is not None:
        ctx.register(process)
    deadline = time.monotonic() + timeout
    out_parts, err_parts = [], []
    try:
        while True:
            try:
                out, err = process.communicate(timeout=0.4)
                out_parts.append(out or '')
                err_parts.append(err or '')
                break
            except subprocess.TimeoutExpired:
                if ctx is not None and ctx.cancel_event.is_set():
                    kill_tree(process)
                    process.communicate(timeout=10)
                    raise OperationCancelled('Operação cancelada pelo técnico; processo encerrado.')
                if time.monotonic() > deadline:
                    kill_tree(process)
                    process.communicate(timeout=10)
                    raise RuntimeError('Tempo esgotado. Verifique conectividade, WinRM e permissões.')
    finally:
        if ctx is not None:
            ctx.unregister(process)
    return process.returncode, ''.join(out_parts), ''.join(err_parts)


def sanitize(value, depth=0):
    """Remove campos sensíveis e limita tamanho dos parâmetros registrados."""
    if depth > 4:
        return '…'
    if isinstance(value, dict):
        clean = {}
        for k, v in list(value.items())[:40]:
            key = str(k)[:60]
            if any(s in key.lower() for s in SENSITIVE_KEYS):
                clean[key] = '[omitido]'
            else:
                clean[key] = sanitize(v, depth + 1)
        return clean
    if isinstance(value, list):
        return [sanitize(v, depth + 1) for v in value[:40]]
    if isinstance(value, str):
        return value[:300]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:300]


def _json(value):
    text = json.dumps(value, ensure_ascii=False, default=str)
    if len(text) > MAX_RESULT_CHARS:
        text = json.dumps({'truncado': True, 'parcial': text[:MAX_RESULT_CHARS]}, ensure_ascii=False)
    return text


SCHEMA = '''CREATE TABLE IF NOT EXISTS operations(
  id TEXT PRIMARY KEY, op_key TEXT NOT NULL, label TEXT NOT NULL, kind TEXT NOT NULL,
  target TEXT DEFAULT '', username TEXT DEFAULT '', station TEXT DEFAULT '', params TEXT DEFAULT '{}',
  privilege TEXT DEFAULT '', scope TEXT DEFAULT '', state TEXT NOT NULL, exit_code INTEGER,
  result TEXT DEFAULT '', error TEXT DEFAULT '', message TEXT DEFAULT '',
  created_at TEXT NOT NULL, started_at TEXT DEFAULT '', finished_at TEXT DEFAULT '',
  duration_ms INTEGER, ticket_id INTEGER)'''


class Engine:
    def __init__(self, db, audit, now, username, station, workers=4):
        self.db, self.audit, self.now = db, audit, now
        self.username, self.station = username, station
        self.specs = {}
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='operacao')
        self.lock = threading.RLock()
        self.active = {}  # id -> (spec, target, Context)

    # ---------- registro ----------
    def register(self, spec):
        if spec.kind not in KINDS or spec.privilege not in PRIVILEGES or spec.scope not in SCOPES:
            raise ValueError('Especificação inválida: ' + spec.key)
        if spec.kind in WRITE_KINDS and not spec.confirm and spec.kind != 'instalacao':
            raise ValueError('Operação de escrita sem confirmação: ' + spec.key)
        self.specs[spec.key] = spec
        return spec

    def catalog(self):
        return [s.public() for s in self.specs.values()]

    def initialize(self, connection):
        connection.execute(SCHEMA)
        connection.execute('CREATE INDEX IF NOT EXISTS operations_target_idx ON operations(target, created_at)')
        connection.execute('CREATE INDEX IF NOT EXISTS operations_ticket_idx ON operations(ticket_id)')

    def recover(self):
        with self.db() as c:
            c.execute("UPDATE operations SET state='interrupted',finished_at=?,error=CASE WHEN error='' THEN "
                      "'Aplicativo encerrado durante a execução; confira o resultado antes de repetir.' ELSE error END "
                      "WHERE state IN ('queued','running')", (self.now(),))

    # ---------- envio ----------
    def submit(self, key, target='', params=None, confirm=False, ticket_id=None, check_target=None):
        spec = self.specs.get(key)
        if spec is None:
            raise ValueError('Operação não permitida.')
        params = params if isinstance(params, dict) else {}
        if spec.confirm and confirm is not True:
            raise ValueError('Confirmação explícita obrigatória para: ' + spec.label)
        if spec.scope == 'target':
            if check_target is None:
                raise ValueError('Computador-alvo obrigatório.')
            target = check_target(target, spec)
        else:
            target = target if isinstance(target, str) else ''
        clean = spec.validate(params) if spec.validate else {}
        if ticket_id not in (None, ''):
            try:
                ticket_id = int(ticket_id)
            except (TypeError, ValueError):
                raise ValueError('Chamado inválido.')
        else:
            ticket_id = None
        with self.lock:
            busy = [(s, t) for s, t, _ in self.active.values()]
            if spec.kind in WRITE_KINDS and any(t == target and s.kind in WRITE_KINDS for s, t in busy):
                raise ValueError('Já existe uma operação de alteração em andamento neste computador. '
                                 'Aguarde a conclusão ou cancele-a antes de iniciar outra.')
            if any(s.key == spec.key and t == target for s, t in busy):
                raise ValueError('Esta operação já está em andamento para este alvo.')
            if len(self.active) >= 24:
                raise ValueError('Muitas operações simultâneas. Aguarde a conclusão de algumas.')
            ident = uuid.uuid4().hex
            ctx = Context(ident, time.monotonic() + spec.timeout)
            self.active[ident] = (spec, target, ctx)
        with self.db() as c:
            c.execute('INSERT INTO operations(id,op_key,label,kind,target,username,station,params,privilege,scope,'
                      'state,created_at,ticket_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (ident, spec.key, spec.label, spec.kind, target, self.username(), self.station(),
                       _json(sanitize(clean)), spec.privilege, spec.scope, 'queued', self.now(), ticket_id))
        self.pool.submit(self._run, ident, spec, target, clean, ctx)
        return {'id': ident, 'state': 'queued', 'label': spec.label, 'target': target}

    def _run(self, ident, spec, target, params, ctx):
        started = time.monotonic()
        with self.db() as c:
            c.execute("UPDATE operations SET state='running',started_at=? WHERE id=?", (self.now(), ident))
        state, result, error, message, code = 'failed', None, '', '', None
        _local.ctx = ctx
        try:
            ctx.check()
            result = spec.run(target, params)
            if spec.success:
                state, message = spec.success(result)
            else:
                state, message = 'succeeded', 'Concluída.'
            if isinstance(result, dict) and 'Codigo' in result:
                try:
                    code = int(result['Codigo'])
                except (TypeError, ValueError):
                    code = None
        except OperationCancelled as exc:
            state, error = 'cancelled', str(exc)
        except Exception as exc:  # resultado de qualquer falha fica visível e auditado
            text = str(exc) or exc.__class__.__name__
            state = 'timeout' if 'Tempo esgotado' in text else 'failed'
            if ctx.cancel_event.is_set():
                state = 'cancelled'
            error = text[:1500]
        finally:
            _local.ctx = None
            with self.lock:
                self.active.pop(ident, None)
        duration = int((time.monotonic() - started) * 1000)
        with self.db() as c:
            c.execute('UPDATE operations SET state=?,result=?,error=?,message=?,exit_code=?,finished_at=?,duration_ms=? '
                      'WHERE id=?', (state, _json(result) if result is not None else '', error, message, code,
                                     self.now(), duration, ident))
        self.audit('Operação: ' + spec.label, target, state == 'succeeded',
                   f'id={ident}; estado={state}; duração={duration}ms; ' + (error or message)[:400])

    # ---------- consulta ----------
    def cancel(self, ident):
        with self.lock:
            entry = self.active.get(ident)
        if not entry:
            raise ValueError('Operação não está em andamento.')
        spec, target, ctx = entry
        ctx.cancel_event.set()
        with ctx.lock:
            processes = list(ctx.processes)
        for process in processes:
            kill_tree(process)
        self.audit('Cancelar operação: ' + spec.label, target, True, 'id=' + ident)
        return {'id': ident, 'cancel_requested': True,
                'note': 'Processo local encerrado. Em execução remota via WinRM, o comando remoto é interrompido '
                        'quando a sessão cai; confira o estado do computador antes de repetir.'}

    @staticmethod
    def _decode(row, full=True):
        item = dict(row)
        try:
            item['params'] = json.loads(item.get('params') or '{}')
        except ValueError:
            item['params'] = {}
        if full:
            raw = item.get('result') or ''
            try:
                item['result'] = json.loads(raw) if raw else None
            except ValueError:
                item['result'] = raw
        else:
            item.pop('result', None)
        return item

    def get(self, ident):
        with self.db() as c:
            row = c.execute('SELECT * FROM operations WHERE id=?', (ident,)).fetchone()
        if row is None:
            raise ValueError('Operação inexistente.')
        item = self._decode(row)
        with self.lock:
            entry = self.active.get(ident)
        item['cancellable'] = entry is not None
        return item

    def list(self, target='', limit=100, ticket_id=None, query=''):
        sql, args = 'SELECT * FROM operations WHERE 1=1', []
        if target:
            sql += ' AND target=?'
            args.append(target)
        if ticket_id:
            sql += ' AND ticket_id=?'
            args.append(int(ticket_id))
        if query:
            sql += ' AND (label LIKE ? OR target LIKE ? OR username LIKE ?)'
            args += ['%' + query[:80] + '%'] * 3
        sql += ' ORDER BY created_at DESC LIMIT ?'
        args.append(max(1, min(int(limit), 500)))
        with self.db() as c:
            items = [self._decode(r, full=False) for r in c.execute(sql, args)]
        with self.lock:
            running = set(self.active)
        for item in items:
            item['cancellable'] = item['id'] in running
        return items

    def link_ticket(self, ident, ticket_id):
        with self.db() as c:
            if not c.execute('SELECT id FROM tickets WHERE id=?', (ticket_id,)).fetchone():
                raise ValueError('Chamado não encontrado.')
            x = c.execute('UPDATE operations SET ticket_id=? WHERE id=?', (ticket_id, ident))
            if not x.rowcount:
                raise ValueError('Operação inexistente.')
        return {'ok': True}

    def running_count(self):
        with self.lock:
            return len(self.active)
