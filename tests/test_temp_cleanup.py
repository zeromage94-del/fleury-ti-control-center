"""Testes da limpeza de TEMP em Python puro (temp_cleanup)."""
import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import temp_cleanup


class ValidateDaysTests(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(temp_cleanup.validate_days(14), 14)
        self.assertEqual(temp_cleanup.validate_days('30'), 30)
        for bad in (6, 0, -1, 366, 'abc', None):
            with self.assertRaises(ValueError):
                temp_cleanup.validate_days(bad)


class ScanRootsTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='fleury_temp_')
        self.addCleanup(self._cleanup)
        old = time.time() - 40 * 86400
        new = time.time()
        # Candidatos a remoção: .tmp/.temp antigos.
        self.old_tmp = os.path.join(self.dir, 'cache.tmp')
        self.old_temp = os.path.join(self.dir, 'build.temp')
        # Preservar: extensão não permitida, mesmo antigos.
        self.old_log = os.path.join(self.dir, 'erro.log')
        self.old_jpg = os.path.join(self.dir, 'foto.jpg')
        self.old_noext = os.path.join(self.dir, 'semext')
        # Preservar: .tmp recente.
        self.new_tmp = os.path.join(self.dir, 'recente.tmp')
        for p in (self.old_tmp, self.old_temp, self.old_log, self.old_jpg, self.old_noext):
            Path(p).write_text('x' * 2048)
            os.utime(p, (old, old))
        Path(self.new_tmp).write_text('x' * 1024)
        os.utime(self.new_tmp, (new, new))
        # Subpasta com .tmp antigo (varredura recursiva).
        self.sub = os.path.join(self.dir, 'sub')
        os.mkdir(self.sub)
        self.sub_tmp = os.path.join(self.sub, 'nested.tmp')
        Path(self.sub_tmp).write_text('x' * 512)
        os.utime(self.sub_tmp, (old, old))
        self.cutoff = time.time() - 14 * 86400

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_simulation_counts_only_old_allowed_and_deletes_nothing(self):
        stats = temp_cleanup.scan_roots([self.dir], self.cutoff, commit=False)
        self.assertEqual(stats['found'], 3)          # old_tmp, old_temp, sub_tmp
        self.assertEqual(stats['deleted'], 0)
        self.assertTrue(os.path.exists(self.old_tmp))
        self.assertGreater(stats['skipped'], 0)

    def test_commit_removes_only_old_allowed_preserves_rest(self):
        stats = temp_cleanup.scan_roots([self.dir], self.cutoff, commit=True)
        self.assertEqual(stats['deleted'], 3)
        self.assertFalse(os.path.exists(self.old_tmp))
        self.assertFalse(os.path.exists(self.old_temp))
        self.assertFalse(os.path.exists(self.sub_tmp))
        # Nunca remove documentos, imagens, logs, sem extensão ou recentes.
        for keep in (self.old_log, self.old_jpg, self.old_noext, self.new_tmp):
            self.assertTrue(os.path.exists(keep), keep)

    def test_symlink_is_skipped_not_deleted(self):
        if not hasattr(os, 'symlink'):
            self.skipTest('sem symlink')
        external = tempfile.mkdtemp(prefix='fleury_ext_')
        self.addCleanup(lambda: __import__('shutil').rmtree(external, ignore_errors=True))
        target = os.path.join(external, 'real.tmp')
        Path(target).write_text('x' * 4096)
        os.utime(target, (time.time() - 40 * 86400,) * 2)
        link = os.path.join(self.dir, 'link.tmp')
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            self.skipTest('symlink indisponível')
        temp_cleanup.scan_roots([self.dir], self.cutoff, commit=True)
        # O link em si não é apagado como arquivo e o alvo externo é preservado.
        self.assertTrue(os.path.lexists(link))
        self.assertTrue(os.path.exists(target))

    def test_depth_limit_stops_recursion(self):
        deep = self.dir
        for i in range(8):
            deep = os.path.join(deep, f'n{i}')
            os.mkdir(deep)
        deep_tmp = os.path.join(deep, 'muito_fundo.tmp')
        Path(deep_tmp).write_text('x')
        os.utime(deep_tmp, (time.time() - 40 * 86400,) * 2)
        stats = temp_cleanup.scan_roots([self.dir], self.cutoff, commit=True)
        # Além de MAX_DEPTH não removeu o arquivo muito fundo.
        self.assertTrue(os.path.exists(deep_tmp))


class PublicApiTests(unittest.TestCase):
    def test_cleanup_local_temps_keys(self):
        r = temp_cleanup.cleanup_local_temps(14, commit=False)
        for k in ('Modo', 'Motor', 'IdadeMinimaDias', 'PerfisInspecionados',
                  'PastasTemporarias', 'ArquivosElegiveis', 'ArquivosRemovidos',
                  'Falhas', 'Ignorados', 'LimiteAtingido', 'Aviso'):
            self.assertIn(k, r)
        self.assertIn('sem PowerShell', r['Motor'])
        self.assertEqual(r['ArquivosRemovidos'], 0)  # simulação

    def test_is_local_target(self):
        self.assertTrue(temp_cleanup.is_local_target('localhost'))
        self.assertTrue(temp_cleanup.is_local_target('127.0.0.1'))
        self.assertTrue(temp_cleanup.is_local_target(socket.gethostname()))
        self.assertFalse(temp_cleanup.is_local_target('10.20.30.40'))
        self.assertFalse(temp_cleanup.is_local_target(''))
        self.assertFalse(temp_cleanup.is_local_target(None))


if __name__ == '__main__':
    unittest.main()
