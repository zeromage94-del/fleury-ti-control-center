"""Relatórios técnicos (HTML autocontido e CSV) e comparação de inventários.

Todo conteúdo é escapado. Relatórios são gerados localmente e baixados pelo
navegador do técnico; nada é transmitido para serviços externos.
"""
import csv
import html
import io
import json

STATE_LABEL = {'ok': 'Aprovado', 'atencao': 'Atenção', 'problema': 'Problema', 'info': 'Informativo'}
CSS = ('body{font-family:Segoe UI,Arial,sans-serif;margin:28px;color:#1d2430}h1{font-size:22px;margin:0 0 4px}'
       'h2{font-size:16px;margin:24px 0 8px;border-bottom:1px solid #cfd6df;padding-bottom:4px}'
       '.meta{color:#596475;font-size:12px}table{border-collapse:collapse;width:100%;font-size:12px;margin:6px 0}'
       'th,td{border:1px solid #d5dbe3;padding:5px 7px;text-align:left;vertical-align:top}th{background:#eef2f6}'
       '.ok{color:#15803d;font-weight:600}.atencao{color:#a16207;font-weight:600}.problema{color:#b91c1c;font-weight:600}'
       '.info{color:#475569}pre{white-space:pre-wrap;background:#f6f8fa;border:1px solid #d5dbe3;padding:10px;font-size:11px}'
       'footer{margin-top:30px;color:#8792a2;font-size:11px}')


def e(value):
    return html.escape('' if value is None else str(value))


def _page(title, meta, body):
    return ('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>' + e(title) + '</title><style>' + CSS +
            '</style></head><body><h1>' + e(title) + '</h1><div class="meta">' + meta + '</div>' + body +
            '<footer>Fleury TI Control Center · relatório gerado localmente · criado por Ana Tazinaffo</footer></body></html>')


def _table(rows, columns=None):
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    if not rows:
        return '<p class="info">Sem registros.</p>'
    columns = columns or list(dict.fromkeys(k for r in rows for k in r))[:12]
    head = ''.join('<th>' + e(c) + '</th>' for c in columns)
    body = ''.join('<tr>' + ''.join('<td>' + e(_flat(r.get(c))) + '</td>' for c in columns) + '</tr>' for r in rows)
    return '<table><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table>'


def _flat(value):
    if isinstance(value, list):
        return ', '.join(_flat(v) for v in value)
    if isinstance(value, dict):
        return '; '.join(f'{k}: {_flat(v)}' for k, v in value.items())
    if isinstance(value, bool):
        return 'Sim' if value else 'Não'
    return '' if value is None else str(value)


def operation_html(op):
    result = op.get('result')
    meta = (f'Operação: {e(op.get("label"))} · Computador: {e(op.get("target") or "estação do técnico")} · '
            f'Técnico: {e(op.get("username"))} · Início: {e(op.get("started_at"))} · Fim: {e(op.get("finished_at"))} · '
            f'Estado: {e(op.get("state"))} · ID {e(op.get("id"))}')
    body = ''
    if isinstance(result, dict) and isinstance(result.get('Verificacoes'), list):
        r = result.get('Resumo') or {}
        body += (f'<h2>Resumo</h2><p><span class="ok">{e(r.get("Aprovados"))} aprovados</span> · '
                 f'<span class="atencao">{e(r.get("Atencao"))} atenção</span> · <span class="problema">{e(r.get("Problemas"))} problemas</span></p>')
        groups = (('problema', 'Problemas encontrados'), ('atencao', 'Itens que precisam de atenção'),
                  ('ok', 'Itens aprovados'), ('info', 'Informativos'))
        for state, title in groups:
            items = [c for c in result['Verificacoes'] if c.get('Estado') == state]
            if not items:
                continue
            body += '<h2>' + e(title) + '</h2><table><thead><tr><th>Item</th><th>Detalhe</th><th>Causa provável</th><th>Sugestão</th><th>Comando recomendado</th></tr></thead><tbody>'
            for c in items:
                body += (f'<tr><td class="{e(state)}">{e(c.get("Categoria"))} · {e(c.get("Item"))}</td><td>{e(c.get("Detalhe"))}</td>'
                         f'<td>{e(c.get("CausaProvavel"))}</td><td>{e(c.get("Sugestao"))}</td><td><code>{e(c.get("ComandoRecomendado"))}</code></td></tr>')
            body += '</tbody></table>'
        body += '<p class="info">' + e(result.get('Nota')) + '</p>'
    else:
        body += '<h2>Resultado</h2><pre>' + e(json.dumps(result, ensure_ascii=False, indent=2)) + '</pre>'
    if op.get('error'):
        body += '<h2>Erro</h2><pre>' + e(op['error']) + '</pre>'
    body += '<h2>Parâmetros</h2><pre>' + e(json.dumps(op.get('params') or {}, ensure_ascii=False, indent=2)) + '</pre>'
    return _page('Relatório técnico — ' + str(op.get('label') or ''), meta, body)


def inventory_html(snapshot):
    d = snapshot.get('data') or {}
    meta = f'Computador: {e(snapshot.get("target"))} · Coletado em: {e(snapshot.get("created_at"))}'
    so = d.get('SistemaOperacional') or {}
    general = [{'Campo': k, 'Valor': v} for k, v in (
        ('Computador', d.get('Computador')), ('Usuário', d.get('Usuario')), ('Domínio', d.get('Dominio')),
        ('Fabricante', d.get('Fabricante')), ('Modelo', d.get('Modelo')), ('Número de série', d.get('NumeroSerie') or 'não coletado'),
        ('Sistema', so.get('Nome')), ('Versão/Build', f"{so.get('Versao', '')} / {so.get('Build', '')}"),
        ('Memória (GB)', d.get('MemoriaTotalGB')), ('BIOS', _flat(d.get('BIOS'))), ('Placa-mãe', _flat(d.get('PlacaMae'))))]
    body = '<h2>Identificação</h2>' + _table(general, ['Campo', 'Valor'])
    for title, key in (('Processador', 'CPU'), ('Memória', 'ModulosRAM'), ('Discos', 'Discos'), ('Saúde dos discos', 'SaudeDiscos'),
                       ('Volumes', 'Volumes'), ('Vídeo', 'GPU'), ('Rede', 'Rede'), ('Impressoras', 'Impressoras'),
                       ('Drivers (fornecedores não Microsoft)', 'Drivers'), ('Software instalado', 'Software')):
        value = d.get(key)
        body += '<h2>' + e(title) + '</h2>' + _table(value if isinstance(value, list) else ([value] if isinstance(value, dict) else []))
    return _page('Inventário de hardware e software', meta, body)


def inventory_csv(snapshot):
    d = snapshot.get('data') or {}
    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['secao', 'nome', 'versao', 'fabricante', 'detalhe'])
    so = d.get('SistemaOperacional') or {}
    w.writerow(['equipamento', safe(d.get('Computador')), safe(so.get('Build')), safe(d.get('Fabricante')), safe(d.get('Modelo'))])
    for c in d.get('CPU') or []:
        w.writerow(['cpu', safe(c.get('Name')), '', '', safe(c.get('NumberOfCores'))])
    for x in d.get('Discos') or []:
        w.writerow(['disco', safe(x.get('Model')), '', '', safe(x.get('TamanhoGB'))])
    for x in d.get('Software') or []:
        w.writerow(['software', safe(x.get('Nome')), safe(x.get('Versao')), safe(x.get('Fabricante')), safe(x.get('InstaladoEm'))])
    for x in d.get('Drivers') or []:
        w.writerow(['driver', safe(x.get('Dispositivo')), safe(x.get('Versao')), safe(x.get('Fornecedor')), safe(x.get('Classe'))])
    for x in d.get('Impressoras') or []:
        w.writerow(['impressora', safe(x.get('Name')), '', safe(x.get('DriverName')), safe(x.get('PortName'))])
    return '﻿' + out.getvalue()


def safe(value):
    """Neutraliza fórmulas ao abrir CSV no Excel."""
    s = '' if value is None else str(value)
    if s and s[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + s
    return s


def _software_map(data):
    return {str(x.get('Nome')): str(x.get('Versao') or '') for x in (data.get('Software') or []) if isinstance(x, dict) and x.get('Nome')}


def compare(old, new):
    a, b = old.get('data') or {}, new.get('data') or {}
    sa, sb = _software_map(a), _software_map(b)
    changes = []
    for label, getter in (('Memória total (GB)', lambda d: d.get('MemoriaTotalGB')),
                          ('Processador', lambda d: _flat([c.get('Name') for c in d.get('CPU') or []])),
                          ('Sistema/Build', lambda d: _flat((d.get('SistemaOperacional') or {}).get('Build'))),
                          ('BIOS', lambda d: _flat((d.get('BIOS') or {}).get('Versao'))),
                          ('Discos', lambda d: _flat([f"{x.get('Model')} {x.get('TamanhoGB')}GB" for x in d.get('Discos') or []])),
                          ('Modelo', lambda d: d.get('Modelo'))):
        va, vb = getter(a), getter(b)
        if va != vb:
            changes.append({'Item': label, 'Antes': va, 'Depois': vb})
    return {'De': {'id': old.get('id'), 'em': old.get('created_at')}, 'Para': {'id': new.get('id'), 'em': new.get('created_at')},
            'Computador': new.get('target'), 'Hardware': changes,
            'SoftwareAdicionado': sorted(f'{k} {sb[k]}'.strip() for k in sb.keys() - sa.keys()),
            'SoftwareRemovido': sorted(f'{k} {sa[k]}'.strip() for k in sa.keys() - sb.keys()),
            'SoftwareAtualizado': sorted(f'{k}: {sa[k]} → {sb[k]}' for k in sa.keys() & sb.keys() if sa[k] != sb[k])}


def ticket_html(ticket, operations):
    meta = (f'Chamado #{e(ticket.get("id"))} {("· nº externo " + e(ticket.get("external_id"))) if ticket.get("external_id") else ""} · '
            f'Status: {e(ticket.get("status"))} · Prioridade: {e(ticket.get("priority"))}')
    fields = [('Título', 'title'), ('Solicitante', 'requester'), ('Computador', 'target'), ('Técnico responsável', 'assigned'),
              ('Data de abertura', 'created_at'), ('Categoria', 'category'), ('Descrição', 'description'),
              ('Diagnóstico', 'diagnosis'), ('Procedimentos executados', 'procedures'), ('Comandos utilizados', 'commands_used'),
              ('Resultado', 'result'), ('Observações', 'observations'), ('Notas de resolução', 'resolution_notes'),
              ('Resolvido em', 'resolved_at')]
    body = _table([{'Campo': label, 'Valor': ticket.get(key)} for label, key in fields], ['Campo', 'Valor'])
    body += '<h2>Operações executadas pelo aplicativo</h2>' + _table(
        [{'Quando': o.get('created_at'), 'Operação': o.get('label'), 'Computador': o.get('target'), 'Estado': o.get('state'),
          'Duração (ms)': o.get('duration_ms'), 'Erro': o.get('error')} for o in operations])
    return _page('Relatório de atendimento', meta, body)


def ticket_summary(ticket, operations):
    lines = [f"Chamado #{ticket.get('id')}{' / ' + ticket['external_id'] if ticket.get('external_id') else ''}: {ticket.get('title')}",
             f"Solicitante: {ticket.get('requester') or '-'} | Computador: {ticket.get('target') or '-'} | Técnico: {ticket.get('assigned') or '-'}",
             f"Status: {ticket.get('status')} | Categoria: {ticket.get('category')}"]
    for label, key in (('Diagnóstico', 'diagnosis'), ('Procedimentos', 'procedures'), ('Comandos', 'commands_used'),
                       ('Resultado', 'result'), ('Observações', 'observations')):
        if ticket.get(key):
            lines.append(f'{label}: {ticket[key]}')
    if operations:
        lines.append('Operações registradas:')
        lines += [f"- {o.get('created_at')} {o.get('label')} em {o.get('target') or 'estação'}: {o.get('state')}" for o in operations[:30]]
    return '\n'.join(lines)
