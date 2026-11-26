"""Build a portable archive using the staged Git runtime and Bootstrap stylesheet."""

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NAME = 'Git Deck Manager'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('target', help='Release asset suffix, e.g. macos-arm64')
    args = parser.parse_args()
    staging = ROOT / 'build' / 'desktop'
    git_runtime = staging / 'git-runtime'
    theme = staging / '00-bootstrap.min.css'
    if not git_runtime.is_dir() or not theme.is_file():
        parser.error('Stage git-runtime and 00-bootstrap.min.css in build/desktop first.')
    with theme.open('rb') as file:
        if hashlib.file_digest(file, 'sha256').hexdigest() != '162cf5a911d0c1d8f1b16f903bbf2f5cdd423cefacfe3fe4ca340445cd6b0eb1':
            parser.error('The staged Bootstrap theme does not match the release checksum.')
    subprocess.run([sys.executable, '-c', 'import tkinter'], check=True)

    dist = staging / 'dist'
    command = [
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
        '--name', NAME, '--onedir', '--distpath', str(dist),
        '--workpath', str(staging / 'work'), '--specpath', str(staging),
        '--paths', str(ROOT), '--collect-data', 'dash',
        '--collect-data', 'dash_bootstrap_components', '--copy-metadata', 'dash',
        '--hidden-import', 'tzdata',
        '--add-data', f'{ROOT / "assets"}:assets',
        '--add-data', f'{theme}:assets',
        '--add-data', f'{git_runtime}:git-runtime',
    ]
    if sys.platform in ('darwin', 'win32'):
        command.append('--windowed')
    if sys.platform == 'darwin':
        command += ['--osx-bundle-identifier', 'com.github.bberger94.git-deck-manager']
    subprocess.run([*command, str(ROOT / 'desktop.py')], cwd=ROOT, check=True)

    if sys.platform == 'darwin':
        bundle = dist / f'{NAME}.app'
        executable = bundle / 'Contents' / 'MacOS' / NAME
    else:
        bundle = dist / NAME
        executable = bundle / (NAME + '.exe' if sys.platform == 'win32' else NAME)
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
    check_log = staging / 'desktop-check.log'
    check_log.unlink(missing_ok=True)
    try:
        subprocess.run([str(executable), '--check', str(check_log)],
                       cwd=staging, check=True, timeout=90, **flags)
    finally:
        if check_log.is_file():
            print(check_log.read_text(encoding='utf-8', errors='replace'), end='', flush=True)
        else:
            print('The packaged executable did not reach the smoke check.', flush=True)

    output = ROOT / 'release'
    output.mkdir(exist_ok=True)
    base = output / f'Git-Deck-Manager-{args.target}'
    if sys.platform == 'darwin':
        archive = base.with_suffix('.zip')
        subprocess.run(['ditto', '-c', '-k', '--keepParent', str(bundle), str(archive)], check=True)
    else:
        kind = 'zip' if sys.platform == 'win32' else 'gztar'
        archive = Path(shutil.make_archive(str(base), kind, root_dir=dist, base_dir=bundle.name))
    with archive.open('rb') as file:
        checksum = hashlib.file_digest(file, 'sha256').hexdigest()
    (output / (archive.name + '.sha256')).write_text(f'{checksum}  {archive.name}\n', encoding='ascii')


if __name__ == '__main__':
    main()
