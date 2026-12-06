"""Testes de regressão para operação em ambiente corporativo Windows."""
import base64
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import admin_scripts
import device_discovery
import maintenance
import software_catalog


class CorporateFixesTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.temp = tempfile.TemporaryDirectory()
        self.stack.enter_context(self.temp)
        self.stack.enter_context(patch.object(app, 'DB', Path(self.temp.name) / 'test.db'))
        self.stack.enter_context(patch.object(app, 'IMAGE_DIR', Path(self.temp.name) / 'images'))
        app.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        self.stack.enter_context(patch.object(app, 'WIN', True))
        app.initialize()
        self.h = object.__new__(app.Handler)
        self.h.send = MagicMock()
        self.h.error = MagicMock()
        self.h.local_host = lambda: True
        self.h.authorized = lambda: True
        self.h.server = SimpleNamespace(restore_previews={}, shutdown=MagicMock(), server_port=8765)

    def test_powershell_avoids_encodedcommand_and_cleans_temp_script(self):
        captured = {}

        def fake_run(args, **kwargs):
            captured['args'] = args
            captured['input'] = kwargs.get('input')
            captured['env'] = kwargs.get('env') or {}
            path = captured['env'].get('FLEURY_PS_FILE')
            captured['script'] = Path(path).read_text('utf-8-sig') if path and Path(path).is_file() else None
            return SimpleNamespace(returncode=0, stdout='[]', stderr='')

        with patch.object(app, 'PS_TMP', Path(self.temp.name) / 'ps_tmp'), \
             patch.object(app.subprocess, 'run', side_effect=fake_run):
            app.PS_TMP.mkdir(parents=True, exist_ok=True)
            out = app.powershell("Get-Date | ConvertTo-Json")
        self.assertEqual(out, '[]')
        # Sem base64 na linha de comando: o padrão -EncodedCommand/-enc dispara alertas de EDR.
        self.assertNotIn('-EncodedCommand', captured['args'])
        self.assertNotIn('-enc', captured['args'])
        self.assertIn('-Command', captured['args'])
        # O script real é gravado em texto legível e executado via bootstrap em memória.
        self.assertIn('scriptblock', captured['input'].lower())
        self.assertIn('FLEURY_PS_FILE', captured['env'])
        self.assertIn('Get-Date | ConvertTo-Json', captured['script'])
        # O arquivo temporário é removido após a execução.
        self.assertFalse(any(app.PS_TMP.iterdir()))

    def test_zebra_host_status_interpretation(self):
        import network_tools
        # ~HS sintético: papel acabou (string1 campo1=1) e cabeçote aberto (string2 campo2=1).
        frames = ['030,1,0,1234,000,0,0,0,000,0,0,0', '001,0,1,0,0,0,0,0,00000000,0,000', '1234,0']
        flags, problems = network_tools.parse_host_status(frames)
        self.assertTrue(flags['SemPapel'])
        self.assertTrue(flags['CabecoteAberto'])
        self.assertIn('Sem mídia/papel', problems)
        self.assertIn('Cabeçote aberto', problems)
        # Impressora saudável: nenhum problema.
        ok_frames = ['030,0,0,1234,000,0,0,0,000,0,0,0', '001,0,0,0,0,0,0,0,00000000,0,000', '1234,0']
        _, none = network_tools.parse_host_status(ok_frames)
        self.assertEqual(none, [])

    def test_corporate_hosts_filter_and_cap(self):
        valid = app._corporate_hosts(['dc01.corp', 'bad host!', '', '1.2.3.4', 'srv_x'])
        self.assertIn('dc01.corp', valid)
        self.assertIn('1.2.3.4', valid)
        self.assertNotIn('bad host!', valid)   # espaço não permitido
        self.assertNotIn('', valid)
        self.assertNotIn('srv_x', valid)       # sublinhado não permitido
        # Limite de 6 hosts, aplicado antes da validação.
        capped = app._corporate_hosts(['h%d.corp' % i for i in range(10)])
        self.assertLessEqual(len(capped), 6)
        self.assertEqual(app._corporate_hosts(None), [])

    def test_full_diagnostic_uses_fixed_readonly_script(self):
        import helpdesk_ps
        captured = {}
        def fake_remote(target, body, timeout, argument):
            captured.update(target=target, body=body, timeout=timeout, argument=argument)
            return {'ok': 1}
        with patch.object(app, 'remote_script', side_effect=fake_remote):
            app.full_diagnostic('10.0.0.5', ['dc01.corp', 'bad host!'])
        self.assertIs(captured['body'], helpdesk_ps.FULL_DIAGNOSTIC_PS)
        self.assertEqual(captured['timeout'], 95)
        cfg = json.loads(captured['argument'])
        self.assertEqual(cfg['corporateHosts'], ['dc01.corp'])
        # Diagnóstico é somente leitura: nenhuma remoção/alteração no script.
        for bad in ('Remove-Item', 'Set-MpPreference', 'Stop-Service', 'Disable-'):
            self.assertNotIn(bad, helpdesk_ps.FULL_DIAGNOSTIC_PS)

    def test_overview_uses_fixed_script_without_serial(self):
        import helpdesk_ps
        captured = {}
        def fake_remote(target, body, timeout, argument):
            captured.update(body=body, argument=argument)
            return {'ok': 1}
        with patch.object(app, 'remote_script', side_effect=fake_remote):
            app.overview('10.0.0.5')
        self.assertIs(captured['body'], helpdesk_ps.OVERVIEW_PS)
        self.assertEqual(json.loads(captured['argument'])['includeSerial'], False)

    def test_zebra_live_status_rejects_non_internal_ip(self):
        import network_tools
        for bad in ('8.8.8.8', 'nao-ip', ''):
            with self.assertRaises((ValueError, RuntimeError)):
                network_tools.zebra_status(bad, 9100)
        with self.assertRaises(ValueError):
            network_tools.zebra_status('10.0.0.5', 80)  # porta não permitida

    def test_zebra_live_status_route_reads_only_and_audits_without_label_content(self):
        fake = {'Impressora': '10.0.0.50', 'Porta': 9100, 'Pronta': False,
                'Problemas': ['Sem mídia/papel', 'Cabeçote aberto'],
                'Identificacao': {'Modelo': 'ZD420'}, 'Estado': {'SemPapel': True}}
        with patch.object(app.network_tools, 'zebra_status', return_value=fake) as probe:
            self.h.send.reset_mock()
            self.h.handle_post('/api/zebra/live-status', {'ip': '10.0.0.50', 'port': 9100})
        probe.assert_called_once_with('10.0.0.50', 9100)
        obj = self.h.send.call_args.kwargs.get('obj') or self.h.send.call_args.args[1]
        self.assertTrue(obj['ok'])
        self.assertEqual(obj['result']['Problemas'], ['Sem mídia/papel', 'Cabeçote aberto'])
        row = app.rows('SELECT * FROM audit ORDER BY id DESC LIMIT 1')[0]
        self.assertEqual(row['action'], 'Diagnóstico Zebra (rede)')
        self.assertEqual(row['target'], '10.0.0.50')
        self.assertEqual(row['success'], 0)
        self.assertNotIn('^', row['details'])  # nunca registra ZPL/conteúdo de etiqueta
        self.assertIn('problemas=2', row['details'])
        with patch.object(app.network_tools, 'zebra_status', side_effect=RuntimeError('Sem comunicação com 10.0.0.50:9100')):
            with self.assertRaises(RuntimeError):
                self.h.handle_post('/api/zebra/live-status', {'ip': '10.0.0.50', 'port': 9100})
        self.assertEqual(app.rows('SELECT success FROM audit ORDER BY id DESC LIMIT 1')[0]['success'], 0)

    def test_clixml_error_cleanup_and_corporate_hints(self):
        clixml = (
            '#< CLIXML\n'
            '<Objs Version="1.1.0.1" xmlns="http://schemas.microsoft.com/powershell/2004/04">'
            '<Obj S="progress" RefId="0"><MS><PR N="Record"><AV>Preparando modulos</AV></PR></MS></Obj>'
            '<S S="Error">Connecting to remote server 10.0.0.5 failed: TrustedHosts or different from Kerberos._x000D__x000A_</S>'
            '</Objs>'
        )
        cleaned = app._clean_ps_error(clixml, '10.0.0.5')
        self.assertNotIn('<Objs', cleaned)
        self.assertNotIn('Preparando modulos', cleaned)
        self.assertIn('Kerberos', cleaned)
        self.assertIn('10.0.0.5', cleaned)

        denied = app._clean_ps_error('Access is denied (0x80070005)', 'PC-CORP-01')
        self.assertIn('Acesso negado', denied)
        self.assertIn('PC-CORP-01', denied)

    def test_strip_winrm_metadata(self):
        raw = {
            'Host': 'PC-CORP-01',
            'PSComputerName': 'PC-CORP-01.corp.local',
            'RunspaceId': 'abc-123',
            'PSShowComputerName': True,
            'Discos': [{'DeviceID': 'C:', 'PSComputerName': 'PC-CORP-01'}],
        }
        cleaned = app._strip_winrm_meta(raw)
        self.assertEqual(cleaned['Host'], 'PC-CORP-01')
        self.assertNotIn('PSComputerName', cleaned)
        self.assertNotIn('RunspaceId', cleaned)
        self.assertNotIn('PSComputerName', cleaned['Discos'][0])

    def test_remote_script_uses_hostname_hint_and_ssl_fallback_without_skip_ca(self):
        app.save_machine('10.10.20.30', name='PC-SALA01.corp.local', origin='Descoberta autorizada')
        with app.db() as c:
            c.execute("UPDATE machines SET device_type='computer' WHERE target='10.10.20.30'")
        captured = {}

        def fake_ps_json(script, timeout=28, target=''):
            captured['script'] = script
            return {'Host': 'PC-SALA01', 'PSComputerName': 'PC-SALA01.corp.local'}

        with patch.object(app, 'ps_json', side_effect=fake_ps_json):
            res = app.remote_script('10.10.20.30', 'Get-Date')
        self.assertEqual(res, {'Host': 'PC-SALA01'})
        self.assertIn(base64.b64encode(b'PC-SALA01.corp.local').decode(), captured['script'])
        self.assertIn('-UseSSL', captured['script'])
        self.assertNotIn('SkipCACheck', captured['script'])
        self.assertNotIn('TrustedHosts', captured['script'])

    def test_discover_neighbors_filters_int_states_and_broadcast_macs(self):
        sample = [
            {'IPAddress': '10.10.1.1', 'LinkLayerAddress': '00-11-22-33-44-55', 'State': 5},
            {'IPAddress': '10.10.1.2', 'LinkLayerAddress': 'AA-BB-CC-DD-EE-FF', 'State': 'Reachable'},
            {'IPAddress': '10.10.1.3', 'LinkLayerAddress': '00-00-00-00-00-00', 'State': 0},
            {'IPAddress': '10.10.1.4', 'LinkLayerAddress': '11-22-33-44-55-66', 'State': 1},
            {'IPAddress': '10.10.1.255', 'LinkLayerAddress': 'FF-FF-FF-FF-FF-FF', 'State': 'Permanent'},
        ]
        with patch.object(app, 'ps_json', return_value=sample):
            neighbors = app.discover_neighbors()
        self.assertEqual(neighbors, [
            ('10.10.1.1', '00-11-22-33-44-55'),
            ('10.10.1.2', 'AA-BB-CC-DD-EE-FF'),
        ])

    def test_scan_targets_resolves_hostname_and_preserves_manual_name(self):
        with patch.object(device_discovery, 'probe', return_value={'alive': True, 'device_type': 'computer', 'evidence': '5985'}), \
             patch.object(app, 'resolve_hostname', return_value='PC-LAB01.corp.local'):
            found = app.scan_targets(['10.20.30.40'])
        self.assertEqual(found, 1)
        row = app.rows("SELECT name, origin FROM machines WHERE target='10.20.30.40'")[0]
        self.assertEqual(row['name'], 'PC-LAB01.corp.local')

        # Nome manual não deve ser sobrescrito por varredura posterior
        app.save_machine('10.20.30.40', name='Recepcao 01', origin='Manual')
        with patch.object(device_discovery, 'probe', return_value={'alive': True, 'device_type': 'computer', 'evidence': '5985'}), \
             patch.object(app, 'resolve_hostname', return_value='OUTRO-HOST.corp.local'):
            app.scan_targets(['10.20.30.40'])
        row = app.rows("SELECT name, origin FROM machines WHERE target='10.20.30.40'")[0]
        self.assertEqual(row['name'], 'Recepcao 01')
        self.assertEqual(row['origin'], 'Manual')

    def test_verify_falls_back_to_tcp_when_icmp_blocked(self):
        app.save_machine('10.10.10.50')
        with patch.object(app, 'ping_one', return_value=False), \
             patch.object(device_discovery, 'probe', return_value={'alive': True, 'device_type': 'computer', 'evidence': 'WinRM', 'ports': [5985]}):
            self.h.handle_post('/api/machines/verify', {'target': '10.10.10.50'})
        out = self.h.send.call_args.kwargs['obj']
        self.assertTrue(out['online'])
        self.assertEqual(out['tcp_ports'], [5985])
        row = app.rows("SELECT status FROM machines WHERE target='10.10.10.50'")[0]
        self.assertEqual(row['status'], 'Online')

    def test_add_machine_trims_target_and_loads_env_safely(self):
        self.h.handle_post('/api/machines/add', {'target': '  10.10.10.60  ', 'name': ' Estacao 60 '})
        self.assertEqual(len(app.rows("SELECT target FROM machines WHERE target='10.10.10.60'")), 1)

        env_file = Path(self.temp.name) / '.env'
        env_file.write_text('FLEURY_ZPL_REST_URL="https://zpl.corp.local"\nIGNORED_VAR=secret\n', encoding='utf-8')
        with patch.object(app, 'ENV_PATH', env_file), patch.dict(os.environ, {}, clear=True):
            app.load_local_env()
            self.assertEqual(os.environ.get('FLEURY_ZPL_REST_URL'), 'https://zpl.corp.local')
            self.assertIsNone(os.environ.get('IGNORED_VAR'))

    def test_jpeg_padding_and_missing_image_404(self):
        jpeg = bytes.fromhex('ffd8ff') + b'IMG' + bytes.fromhex('ffd9') + b'\x00\x00'
        self.assertEqual(app.detect_image_format(jpeg), ('image/jpeg', '.jpg'))

        app.save_machine('PC-IMG')
        app.add_image('PC-IMG', {'data': base64.b64encode(jpeg).decode(), 'name': 'foto.jpg'})
        img_id = app.list_asset_images('PC-IMG')[0]['id']
        for p in app.IMAGE_DIR.iterdir():
            p.unlink()
        self.h.path = f'/api/assets/image?id={img_id}'
        self.h.handle_get()
        self.h.error.assert_called_with(404, 'Arquivo de imagem ausente.')

    def test_csv_import_mappings_and_export_formula_safety(self):
        csv_text = 'numero;titulo;prioridade;status\nCH-1;=CMD|calc;High;Closed\nCH-2;Normal;critica;em andamento\n'
        res = app.ticket_import(csv_text)
        self.assertEqual(res['created'], 2)
        tickets = app.rows('SELECT external_id, priority, status FROM tickets ORDER BY id')
        self.assertEqual((tickets[0]['priority'], tickets[0]['status']), ('Alta', 'Resolvido'))
        self.assertEqual((tickets[1]['priority'], tickets[1]['status']), ('Crítica', 'Em andamento'))

        self.h.path = '/api/tickets/export'
        self.h.handle_get()
        payload = self.h.send.call_args.kwargs['payload'].decode('utf-8')
        self.assertIn("'=CMD|calc", payload)

    def test_native_commands_do_not_abort_on_stderr_in_powershell(self):
        for name, script in [
            ('INSTALL_PS', software_catalog.INSTALL_PS),
            ('UNINSTALL_PS', software_catalog.UNINSTALL_PS),
            ('DISM_CHECK_PS', maintenance.DISM_CHECK_PS),
            ('DISM_REPAIR_PS', maintenance.DISM_REPAIR_PS),
            ('DISK_SCAN_PS', maintenance.DISK_SCAN_PS),
            ('SFC_SCAN_PS', maintenance.SFC_SCAN_PS),
        ]:
            with self.subTest(script=name):
                self.assertIn("$ErrorActionPreference='Continue'", script)
                self.assertIn('$LASTEXITCODE', script)

    def test_admin_scripts_handle_zero_events_and_enums(self):
        for key in ('events', 'backup'):
            script = admin_scripts.body(key)
            self.assertNotIn('-ErrorAction Stop', script)
            self.assertIn('-ErrorAction SilentlyContinue', script)
        self.assertIn('[string]$_.DefaultInboundAction', admin_scripts.body('firewall'))
        self.assertIn('AntiVirusProduct', admin_scripts.body('security'))

    @unittest.skipUnless(os.name == 'nt', 'Requires Windows PowerShell')
    def test_real_powershell_utf8_and_stderr_capture(self):
        with patch.object(app, 'WIN', True):
            data = app.ps_json("[PSCustomObject]@{ Texto='Manutenção São Paulo - Impressão' } | ConvertTo-Json -Compress")
            self.assertEqual(data['Texto'], 'Manutenção São Paulo - Impressão')
            # Verify native stderr + non-zero exit code pattern works under $ErrorActionPreference='Stop'
            out = app.ps_json(
                "$prev=$ErrorActionPreference; $ErrorActionPreference='Continue'; "
                "try { $lines=@(& cmd.exe /c \"echo erro_simulado 1>&2 & exit 3\" 2>&1 | ForEach-Object { \"$_\" }); $c=$LASTEXITCODE } "
                "finally { $ErrorActionPreference=$prev }; "
                "[PSCustomObject]@{ Codigo=$c; Texto=($lines -join '') } | ConvertTo-Json -Compress"
            )
            self.assertEqual(out['Codigo'], 3)
            self.assertIn('erro_simulado', out['Texto'])

    def test_frontend_actions_and_script_order(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / 'static' / 'index.html').read_text('utf-8')
        scripts = re.findall(r'src="/static/([^"]+\.js)"', html)
        self.assertEqual(scripts[0], 'app.js')
        self.assertEqual(scripts[-1], 'fleet.js')
        texts = '\n'.join((root / 'static' / f).read_text('utf-8') for f in scripts)
        actions = set(re.findall(r'data-act="([a-z][a-z0-9-]*)"', texts))
        for action in actions:
            self.assertTrue(f"action==='{action}'" in texts or f"'{action}'" in texts, f'Missing handler for {action}')

    def test_source_only_portable_bundle_is_clean_and_self_contained(self):
        import zipfile
        import build_windows
        with tempfile.TemporaryDirectory() as out_dir:
            bundle, archive = build_windows.build_source_only(Path(out_dir))
            self.assertTrue((bundle / 'app.py').is_file())
            self.assertTrue((bundle / 'static' / 'index.html').is_file())
            self.assertTrue((bundle / 'INICIAR_FLEURY_TI.bat').is_file())
            self.assertTrue((bundle / 'data').is_dir())
            self.assertFalse((bundle / '.git').exists())
            self.assertFalse((bundle / 'tests').exists())
            self.assertFalse(any((bundle / 'data').iterdir()))
            self.assertTrue((Path(out_dir) / 'SHA256_FONTE.txt').is_file())
            with zipfile.ZipFile(archive) as z:
                names = z.namelist()
            self.assertTrue(any(n.endswith('/app.py') for n in names))
            self.assertTrue(any(n.endswith('/static/fleet.js') for n in names))
            self.assertFalse(any('.db' in n or '.exe' in n or '/tests/' in n for n in names))


if __name__ == '__main__':
    unittest.main()
