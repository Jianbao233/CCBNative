"""Compile registered clients from explicitly supplied local checkouts, in a scratch tree."""
from pathlib import Path
import argparse
import shutil
import hashlib
import importlib.util
import re
from build import SDK, HEADER_SHA

def bump(path, old, new):
    raw = path.read_bytes()
    for sep in (',','.'):
        tag = old.replace('.',sep).encode()
        if tag not in raw:
            raise ValueError(f'wrong source version {path}: {old}')
        raw = raw.replace(tag,new.replace('.',sep).encode())
    path.write_bytes(raw)

def compile_all(toolkit, founder, rules, work):
    if hashlib.sha256((SDK/'HookAPI.h').read_bytes()).hexdigest()!=HEADER_SHA:
        raise ValueError('review SDK')
    work.mkdir(parents=True,exist_ok=False)
    out=work/'out'
    spec=importlib.util.spec_from_file_location('toolkit',toolkit/'tools/build_native.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.ROOT=work/'native'
    m.LOADER=work/'sdk'
    (m.LOADER/'common').mkdir(parents=True)
    shutil.copyfile(SDK/'HookAPI.h',m.LOADER/'common/HookAPI.h')
    for folder in ('third_party/civ6-performance','src/turn_accelerator','src/ghostfix','src/ccb_modcheck','src/runtime_integrity','tests/ccb_modcheck'):
        shutil.copytree(toolkit/'native'/folder,m.ROOT/folder)
    if '/Brepro' not in m.COMMON: m.COMMON.append('/Brepro')
    ghost=m.ROOT/'src/ghostfix/ghostfix_core_plugin.cpp'
    text=ghost.read_text(encoding='utf8')
    if 'RegisterRequirement,&HookAPI::ResolveByRvaEx,' not in text:
        if text.count(',12,kSectionImage)')!=1 or text.count('&HookAPI::ResolveByRvaEx,')!=1:
            raise ValueError('review GhostFix SDK migration')
        text=text.replace(',12,kSectionImage)',',kSectionImage)').replace('&HookAPI::ResolveByRvaEx,','&HookAPI::RegisterRequirement,&HookAPI::ResolveByRvaEx,')
        text=text.replace('|| !info.base)', '|| !info.base || info.imageSize < 0x383E0 + 12)')
        ghost.write_bytes(text.encode())
        bump(ghost.parent/'ghostfix_plugin.rc','1.0.10.0','1.0.10.1')
        bump(m.ROOT/'src/ccb_modcheck/ccb_modcheck.rc','0.1.10.0','0.1.10.1')
        bump(m.ROOT/'src/runtime_integrity/runtime_integrity.rc','0.1.0.0','0.1.0.1')
    m.build_other_plugins(work/'plugins',out)
    core=out/m.BIN/'Plugins/GameCore'
    for path,old,new in ((founder/'native/csf_plugin.rc','1.1.4.0','1.1.4.1'),
                         (rules/'native_probe_version.rc','1.4.0.1','1.4.0.2')):
        shutil.copyfile(path, work/path.name)
        bump(work/path.name,old,new)
    flags=['/DCIV6_PLUGIN_GAMECORE']
    m.build_plugin(work/'founder',core/'CityStateFounder.dll',
                   [founder/'native'/p for p in ('csf_plugin.cpp','csf_bridge.cpp')],
                   flags+['/DC6FW_VARIANT=2','/Gy'],work/'csf_plugin.rc',['bcrypt.lib'])
    for name,file in [('TeoWar','teo_war'),('Mission','mission')]:
        m.build_plugin(work/name,core/('CCB140'+name+'Probe.dll'),
                       [rules/('native_'+file+'_probe.cpp')],flags,work/'native_probe_version.rc',['bcrypt.lib'])
    m.build_scanner(work/'scanner',out)
    print('PASS: x64 clients and scanner smoke',out)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('toolkit','founder','rules','work'):
        p.add_argument(name,type=lambda x:Path(x).resolve())
    compile_all(**vars(p.parse_args()))
