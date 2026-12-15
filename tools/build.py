"""Build the XP2 gameplay extension with the shared Civ6DllLoader SDK."""
from pathlib import Path
import hashlib
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / 'runs/upstream/sdk155/SDK'
HEADER_SHA = 'e1c74f2e8800b07c107e499a3d6ce1c6ed8f7fd94d319995619b354b016ae8f5'
PAYLOAD = 'Binaries/Win64/Plugins/GameCore/CCBNative.dll'


def build():
    if __package__:
        from .check_registry import check
    else:
        from check_registry import check
    check()
    sdk = Path(os.environ.get('CIV6_LOADER_SDK', SDK))
    if hashlib.sha256((sdk / 'HookAPI.h').read_bytes()).hexdigest() != HEADER_SHA:
        raise ValueError('Civ6DllLoader SDK mismatch')
    pf = Path(os.environ['ProgramFiles(x86)'])
    vc = pf / 'Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.44.35207'
    kits = pf / 'Windows Kits/10'
    win = '10.0.26100.0'
    rc = kits / 'bin' / win / 'x64/rc.exe'
    cc = vc / 'bin/Hostx64/x64/cl.exe'
    includes = [sdk, vc/'include'] + [kits/'Include'/win/i for i in ('ucrt','um','shared')]
    libs = [vc/'lib/x64'] + [kits/'Lib'/win/i/'x64' for i in ('ucrt','um')]
    src = ROOT / 'native'
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([rc, '/nologo', '/fo', 'core.res', src/'CCBNative.rc'], cwd=tmp, check=True)
        subprocess.run([cc, '/nologo', '/std:c++17', '/utf-8', '/O2', '/MT', '/LD', '/EHsc', '/W4',
                        *('/I'+str(p) for p in includes), src/'CCBNative.cpp', '/Fe:CCBNative.dll',
                        '/link', '/INCREMENTAL:NO', '/Brepro', 'core.res', 'kernel32.lib', 'bcrypt.lib',
                        *('/LIBPATH:'+str(p) for p in libs)], cwd=tmp, check=True)
        return (Path(tmp)/'CCBNative.dll').read_bytes()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', help='Fresh package name beneath torelease')
    args = parser.parse_args()
    dll = build()
    if args.stage:
        out = (ROOT/'torelease'/args.stage).resolve()
        if out.parent != (ROOT/'torelease').resolve():
            parser.error('expected one fresh directory name')
        out.mkdir(parents=True,exist_ok=False)
        (out/PAYLOAD).parent.mkdir(parents=True)
        (out/PAYLOAD).write_bytes(dll)
        from bundle import install_loader
        install_loader(out)
    print('CCBNative', hashlib.sha256(dll).hexdigest())
