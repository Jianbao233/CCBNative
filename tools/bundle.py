"""Embed only the registered modules. Never touch the game or an installed mod."""
from pathlib import Path
import hashlib
import os
import re
import xml.etree.ElementTree as ET
from uuid import UUID
if __package__:
    from .check_registry import ROOT, read, require, check
else:
    from check_registry import ROOT, read, require, check

SPEC=read(ROOT/'native/packages.json')
BIN=Path('Binaries/Win64')
URL=SPEC['url']
ZH=f'依赖公共DLL Loader，（{URL}）。已随本 MOD 提供，无需另行下载。首次安装或更新后请按提示重启游戏。'
EN=f'Requires the public DLL Loader ({URL}). Included with this mod. Restart the game when prompted after installation or an update.'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def validate_spec(spec=SPEC):
    check()
    ids, modules, used = set(), set(), set()
    for path in spec['modules'].values():
        require(re.fullmatch(r'(Global|GameCore)/[A-Za-z0-9_]+\.dll',path) and
                Path(path).name.lower() not in modules, 'shared plugin name collision')
        modules.add(Path(path).name.lower())
    for name,(key,*plugins) in spec['clients'].items():
        require(str(UUID(key))==key and key not in ids and Path(name).name==name,'invalid package ID')
        ids.add(key)
        require('native' in plugins and len(plugins)==len(set(plugins)), 'missing or duplicate module')
        used.update(plugins)
    require(used==set(spec['modules']), 'unregistered or unused plugin')
    for src in (ROOT/'consumers').glob('*.json'):
        user=read(src)
        for provider in read(ROOT/'native/registry.json').get('extensions',[]):
            if set(user['uses']).intersection(c['id'] for c in provider['capabilities']):
                require(any(user['modId']==key and provider['plugin'] in
                            [Path(spec['modules'][m]).name for m in plugins]
                            for key,*plugins in spec['clients'].values()), 'unbundled extension')
        require(any(user['modId']==key and 'native' in plugins for key,*plugins in spec['clients'].values()),
                'unbound API consumer')

def source_files():
    # Never include unreviewed files from a developer checkout.
    for name in ('LICENSE','README.md','AGENTS.md','native/CCBNative.cpp','native/CCBNative.rc',
                 'native/Trade.h','native/Appeal.h','native/registry.json','native/packages.json',
                 'consumers/expanded.json','consumers/toolbox.json','tools/build.py','tools/check_registry.py',
                 'tools/bundle.py','tools/build_clients.py','tools/candidates.py',
                 'tests/appeal_native.cpp','tests/check_native.py','tests/check_registry.py',
                 'tests/check_packages.py'):
        file=ROOT/name
        require(file.is_file() and not file.is_symlink(),'missing source '+name)
        yield file

def install_loader(dest):
    validate_spec()
    # Accompany the framework binary with its own complete corresponding source.
    for src in source_files():
        output=dest/'CCBNativeSource'/src.relative_to(ROOT)
        output.parent.mkdir(exist_ok=True,parents=True)
        with output.open('xb') as f:
            f.write(src.read_bytes())
    upstream=Path(os.environ.get('CIV6_LOADER_SDK',ROOT/'runs/upstream/sdk155/SDK')).parent
    for name,expected in SPEC['loader'].items():
        p=upstream/BIN/name
        require(sha(p)==expected,'unexpected upstream artifact: '+name)
        target=dest/BIN/name
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as f:
            f.write(p.read_bytes())

def expected(name):
    return {BIN/x for x in SPEC['loader']} | {
        BIN/'Plugins'/SPEC['modules'][x] for x in SPEC['clients'][name][1:]}

def verify(dest,name):
    manifest,=dest.glob('*.modinfo')
    root=ET.parse(manifest).getroot()
    key=SPEC['clients'][name][0]
    require(root.get('id').lower()==key,'manifest mismatch: '+name)
    actual={x.relative_to(dest) for x in dest.rglob('*.dll')}
    require(actual==expected(name),f'unexpected DLL set: {name} {actual}')
    files=[x.text.replace('\\','/') for x in root.findall('Files/File')]
    for rel in actual:
        require(files.count(rel.as_posix())==1,'DLL registration: '+str(rel))
    require({Path(p) for p in files if p.lower().endswith('.dll')}==actual,'stale DLL entry')
    for src in source_files():
        require(sha(dest/'CCBNativeSource'/src.relative_to(ROOT))==sha(src),'source mismatch')
    for file,digest in SPEC['loader'].items():
        require(sha(dest/BIN/file)==digest,'loader mismatch')
    configs=[(dest/f.text).read_text(encoding='utf-8-sig').lower()
             for f in root.findall('FrontEndActions/UpdateDatabase/File')
             if f.text.lower().endswith('.sql') and 'gamecore' in f.text.lower()]
    require(any(key in x and 'gamecore_xp2_shell' in x and 'expansion2' in x for x in configs),
            'no frontend shell registration: '+name)
    require(URL in manifest.read_text(encoding='utf-8-sig'),'missing loader credit')
    return {p.as_posix():sha(dest/p) for p in sorted(actual)}

if __name__=='__main__':
    validate_spec()
    print('PASS package owners and plugins')
