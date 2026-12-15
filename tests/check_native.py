"""Replay the castle adjustment in Gameplay. Does not assert that a DLL loaded."""
from pathlib import Path
import sys




ROOT = Path(__file__).resolve().parents[1]



def check_native():
    """On the Windows build host, verify the game file and run a standalone DLL logic fixture."""
    import hashlib
    import os
    import re
    import struct
    import subprocess
    import tempfile

    import pefile

    sys.path.insert(0, str(ROOT / 'tools'))
    from build import SDK, HEADER_SHA
    sdk = Path(os.environ.get('CIV6_LOADER_SDK', SDK))
    assert hashlib.sha256((sdk / 'HookAPI.h').read_bytes()).hexdigest() == HEADER_SHA
    game = Path(os.environ.get('CIV6_ROOT', r"C:\Program Files (x86)\Steam\steamapps\common\Sid Meier's Civilization VI"))
    module = game / 'DLC/Expansion2/Binaries/Win64/GameCore_XP2_FinalRelease.dll'
    image = module.read_bytes()
    assert hashlib.sha256(image).hexdigest() == '4de40abf7c739f53c1f3f825863ace84dc220e5a42d87620e56fceaf3fbd4dc8'
    pe = pefile.PE(data=image, fast_load=True)
    code = next(s for s in pe.sections if s.Name.rstrip(b'\0') == b'.text').get_data()
    header = (ROOT / 'native/Appeal.h').read_text(encoding='utf-8')
    entries = re.findall(r'(0x[0-9a-f]+), "([0-9A-F ]+)"', header)
    assert len(entries) == 5
    for rva, sample in entries:
        prefix = bytes.fromhex(sample)
        assert code.count(prefix) == 1 and pe.get_data(int(rva, 16), len(prefix)) == prefix
    # The game's own UpdateOnly calls the calculator before reading its cache.
    for offset, expected in ((0x361CF2, 0x3616F0), (0x361CFC, 0x5F080), (0x361D0A, 0x61270)):
        op, rel = struct.unpack('<Bi', pe.get_data(offset, 5))
        assert op == 0xE8 and offset + 5 + rel == expected
    pf = Path(os.environ['ProgramFiles(x86)'])
    vc = pf / 'Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.44.35207'
    kits = pf / 'Windows Kits/10'
    win = '10.0.26100.0'
    includes = [sdk, vc / 'include'] + [kits / 'Include' / win / i for i in ('ucrt', 'um', 'shared')]
    libs = [vc / 'lib/x64'] + [kits / 'Lib' / win / i / 'x64' for i in ('ucrt', 'um')]
    source = ROOT / 'tests/appeal_native.cpp'
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'appeal_native.exe'
        subprocess.run([vc / 'bin/Hostx64/x64/cl.exe', '/nologo', '/std:c++17', '/utf-8', '/EHsc', '/W4',
                        *('/I' + str(p) for p in includes), source, '/Fe:' + str(exe),
                        '/link', *('/LIBPATH:' + str(p) for p in libs)], cwd=tmp, check=True)
        subprocess.run([exe], cwd=tmp, check=True, timeout=10)
    print('PASS: installed XP2 call sites and standalone C++ castle adjustment')

if __name__ == '__main__':
    check_native()
