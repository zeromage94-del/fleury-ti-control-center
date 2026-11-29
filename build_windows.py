"""Gera portátil com .exe e instalador Inno Setup no Windows 10/11 x64.
Executar GERAR_EXE_WINDOWS.cmd. Não cria binários Windows em Linux.
"""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import venv
import zipfile

ROOT = Path(__file__).resolve().parent
VERSION = '1.3.2'
BIN = 'FleuryTIControlCenter.exe'
NAME = 'FleuryTIControlCenter'
OUT = ROOT / 'entrega_windows'
SOURCE_FILES = (
    'app.py',
    'maintenance.py',
    'software_catalog.py',
    'software_jobs.py',
    'admin_scripts.py',
    'integrations.py',
    'device_discovery.py',
    'insights.py',
    'video_insights.py',
    'INICIAR_FLEURY_TI.bat',
    'EXECUTAR_PORTATIL_COM_PYTHON.cmd',
    '.env.example',
    'LEIA_PRIMEIRO.txt',
)


def run(args):
    print('>', ' '.join(map(str, args)), flush=True)
    subprocess.run([str(x) for x in args], cwd=ROOT, check=True)


def inno_compiler():
    candidates = [os.environ.get('INNO_SETUP_ISCC', ''),
                  r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
                  r'C:\Program Files\Inno Setup 6\ISCC.exe']
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def hashfile(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for part in iter(lambda: f.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def build_source_only(out_dir=OUT):
    """Gera pasta e ZIP enxutos apenas com código-fonte legível (sem .exe, .git ou dados locais)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = out_dir / f'Fleury_TI_Fonte_Portatil_v{VERSION}'
    if bundle.exists():
        if bundle.resolve().parent != out_dir.resolve() or bundle.is_symlink():
            raise SystemExit('Diretório portátil fora da pasta de entrega. Operação cancelada.')
        shutil.rmtree(bundle)
    bundle.mkdir()
    for rel in SOURCE_FILES:
        src = ROOT / rel
        if src.is_file():
            shutil.copy2(src, bundle / rel)
    static_dst = bundle / 'static'
    shutil.copytree(ROOT / 'static', static_dst)
    (bundle / 'data').mkdir(exist_ok=True)
    archive = out_dir / f'Fleury_TI_Fonte_Portatil_v{VERSION}.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(bundle.rglob('*')):
            if f.is_file():
                z.write(f, f.relative_to(out_dir))
    checksum = f'{hashfile(archive)}  {archive.name}'
    (out_dir / 'SHA256_FONTE.txt').write_text(checksum + '\n', encoding='utf-8')
    print('FONTE PORTÁTIL GERADA:', bundle)
    print('ZIP FONTE GERADO:', archive)
    print(checksum)
    return bundle, archive


def main():
    if '--source-only' in sys.argv:
        build_source_only()
        return
    if sys.platform != 'win32':
        raise SystemExit('A compilação de .exe para Windows requer executar este script em Windows 10/11 x64.')
    if '--require-installer' in sys.argv and not inno_compiler():
        raise SystemExit('Inno Setup 6 obrigatório neste build. Configure INNO_SETUP_ISCC.')
    OUT.mkdir(exist_ok=True)
    venv_dir = ROOT / '_venv_build'
    if not (venv_dir / 'Scripts' / 'python.exe').exists():
        print('Preparando ambiente de compilação, sem alterar o Python do sistema...')
        venv.EnvBuilder(with_pip=True).create(str(venv_dir))
    py = venv_dir / 'Scripts' / 'python.exe'
    run([py, '-m', 'pip', 'install', '-r', ROOT / 'requirements-build.txt'])

    run([py, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed',
         '--name', NAME, '--add-data', f'{ROOT / "static"};static',
         '--paths', ROOT, str(ROOT / 'launcher.py')])
    built = ROOT / 'dist' / NAME
    exe = built / BIN
    if not exe.is_file():
        raise SystemExit('PyInstaller não gerou o executável esperado.')

    portable = OUT / f'Fleury_TI_Portatil_v{VERSION}'
    if portable.exists():
        if portable.resolve().parent != OUT.resolve() or portable.is_symlink():
            raise SystemExit('Diretório portátil fora da pasta de entrega. Operação cancelada.')
        shutil.rmtree(portable)
    shutil.copytree(built, portable)
    (portable / 'PORTABLE_MODE').write_text('Mantém os dados no diretório data, ao lado do executável.\n', encoding='utf-8')
    (portable / 'data').mkdir(exist_ok=True)
    shutil.copy2(ROOT / 'LEIA_PRIMEIRO.txt', portable / 'LEIA_PRIMEIRO.txt')
    archive = OUT / f'Fleury_TI_Portatil_v{VERSION}_Windows_x64.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in portable.rglob('*'):
            if f.is_file():
                z.write(f, f.relative_to(OUT))
    print('PORTÁTIL GERADO:', archive)

    iscc = inno_compiler()
    if iscc:
        run([iscc, ROOT / 'instalador.iss'])
    else:
        print('INNO SETUP NÃO ENCONTRADO. O portátil já está pronto.')
        print('Instale Inno Setup 6 oficial e execute novamente para gerar o Setup.exe.')
        print('https://jrsoftware.org/isinfo.php')
    artifacts = [archive] + sorted(OUT.glob('Fleury_TI_Instalador_*.exe'))
    with (OUT / 'SHA256.txt').open('w', encoding='utf-8') as sums:
        for f in artifacts:
            line = f'{hashfile(f)}  {f.name}'
            print(line)
            sums.write(line + '\n')
    print('Arquivos finais:', OUT)


if __name__ == '__main__':
    main()
