"""Render private, review-only package copies without updating Workshop workspaces."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil
from bundle import BIN, SPEC, URL, ZH, EN, ROOT, install_loader, expected, verify, read, require, sha

BETA='CCB拓展2.0_Beta'
GHOST='GhostFix'
ZH_RULE='威尔士商路缩时和城堡额外魅力需要对应 DLL 组件。联机需全员成功加载兼容组件，否则全房沿用对应基础规则。'
EN_RULE='Welsh route duration and bonus Castle Appeal require their DLL components. In multiplayer, each component requires compatible copies on all players or the room keeps the base rule.'
GHOST_ZH='修复联机踢出断线玩家后仍占用席位的问题。使用风云变幻规则集，房主与客机应启用相同版本。CCB 工具箱已包含同一修复。'
GHOST_EN='Removes the lingering seat when a disconnected player is kicked in LAN play. Use Gathering Storm and the same version on all peers. Included in CCB Toolbox.'

def write(p,s):
    p.write_bytes(s.encode('utf8'))

def jsonfile(p,obj):
    write(p,json.dumps(obj,ensure_ascii=False,indent=2)+'\n')

def describe(text,name,cn):
    line=ZH if cn else EN
    text=re.sub(r'Civ6DllLoader 1\.0\.[67]','Civ6DllLoader '+SPEC['release'],text)
    if name==GHOST:
        return (GHOST_ZH if cn else GHOST_EN)+'[NEWLINE]'+line
    if URL not in text:
        text=text.rstrip()+'[NEWLINE]'+line
    return text

def listing(text,name,cn):
    line=ZH if cn else EN
    text=text.replace('Civ6DllLoader 1.0.7','Civ6DllLoader '+SPEC['release'])
    if name==GHOST:
        text=re.sub(r'(?m)^\[\*\](?:只替换|不修改任何|Replaces the|Does not modify).*?\n','',text)
        text=re.sub(r'(?m)^\[\*\](?:与其他替换|Exclusive with).*$', '[*]'+(GHOST_ZH if cn else GHOST_EN),text)
    if name=='CCBToolbox':
        text=re.sub(r'(?m)^(?:为适配本次游戏更新，暂随包|For this game update, the toolkit temporarily).*$',line,text)
    if name==BETA:
        text=text.replace('，无需安装 DLL 或额外加载器','').replace(' No DLL or extra loader required.','')
        text=re.sub(r'(?m)^\[\*\](?:本版商路按原有|Trade Routes retain normal).*$', '[*]'+(ZH_RULE if cn else EN_RULE),text)
    return text if URL in text else line+'\n\n'+text

def edit_manifest(dest,name):
    f,=dest.glob('*.modinfo')
    s=f.read_text(encoding='utf-8-sig')
    if name==GHOST:
        s=re.sub(r'<!--.*?-->','',s,flags=re.S)
        cfg=dest/'Config/GhostFix_GameCores.sql'
        write(cfg,"UPDATE GameCores SET PackageId='"+SPEC['clients'][name][0]+"', DllPrefix='GameCore_XP2_Shell' WHERE GameCore='Expansion2';\n")
        t=dest/'Text/GhostFix_Text.xml'
        write(t,re.sub(r'(<Replace Tag="LOC_GHOSTFIX_MOD_DESC" Language="([^"]+)">\s*<Text>).*?(</Text>)',
             lambda m:m[1]+describe('',name,m[2]=='zh_Hans_CN')+m[3],t.read_text(encoding='utf-8-sig'),flags=re.S))
    s=re.sub(r'(?im)^[ \t]*<File>Binaries/Win64/[^<>]+\.dll</File>[ \t]*\n','',s)
    s=s.replace('</Files>','\n'.join('    <File>'+p.as_posix()+'</File>' for p in sorted(expected(name)))+'\n  </Files>')
    tag=re.search(r'<Description>(.*?)</Description>',s,re.S)[1].strip()
    if tag.startswith('LOC_'):
        def patch(m):
            return re.sub(r'<(en_US|zh_Hans_CN)>(.*?)</\1>',lambda x:'<'+x[1]+'>'+describe(x[2],name,x[1]=='zh_Hans_CN')+'</'+x[1]+'>',m[0],flags=re.S)
        s=re.sub(r'<Text id="'+re.escape(tag)+'">.*?</Text>',patch,s,flags=re.S)
    else:
        s=s.replace('</Description>','[NEWLINE]'+ZH+'[NEWLINE]'+EN+'</Description>',1)
    write(f,s)

def refresh_classic(dest):
    # Both Gameplay and InGame check the same full identity. Normalize only
    # the self-referential build token before hashing the finished package.
    paths=[dest/'founder'/x for x in ('CSF_Gameplay.lua','CCB_NativeRulesView.lua')]
    plugin=dest/BIN/'Plugins/GameCore'
    identity='ccb140qa2:'+':'.join(['4de40abf7c739f53c1f3f825863ace84dc220e5a42d87620e56fceaf3fbd4dc8',
         sha(dest/BIN/'Civ6DllLoader.runtime.dll'),sha(plugin/'CityStateFounder.dll'),sha(plugin/'CCB140TeoWarProbe.dll')])
    for p in paths:
        s=p.read_text(encoding='utf-8-sig')
        for key,value in [('BUILD','0'*32),('NATIVE',identity),('MISSION',sha(plugin/'CCB140MissionProbe.dll'))]:
            s,n=re.subn(r'(local CCB140_MANUAL_'+key+'=")[^"]+(")',lambda m:m[1]+value+m[2],s)
            require(n==1,'unknown rules prelude')
        write(p,s)
    digest=hashlib.sha256(b'\n'.join(x.relative_to(dest).as_posix().encode()+b':'+sha(x).encode()
         for x in sorted(dest.rglob('*')) if x.is_file())).hexdigest()[:32]
    for p in paths:
        write(p,p.read_text(encoding='utf8').replace('CCB140_MANUAL_BUILD="'+'0'*32,'CCB140_MANUAL_BUILD="'+digest))

def refresh_founder(dest):
    p=dest/'BUILD_MANIFEST.json'
    data=read(p)
    data.update(runtime='Civ6DllLoader/'+SPEC['release'],native_plugin_version='1.1.4.1',
                runtime_status='CANDIDATE_UNTIL_RUNTIME_ACCEPTANCE')
    data.pop('loader_report_sha256',None)
    data['files']=[dict(path=f.relative_to(dest).as_posix(),bytes=f.stat().st_size,sha256=sha(f))
        for f in sorted(dest.rglob('*')) if f.is_file() and f!=p]
    jsonfile(p,data)

def generate(workspaces,plugins,beta,stamp,toolbox):
    # Old templates do not contain the matching scripts or component identity.
    verify(toolbox,'CCBToolbox')
    rules=(toolbox/'InGame/TurnAccelerator/CCBRoom.lua').read_text(encoding='utf8')
    for mod in ('native','toolboxXP2'):
        require(sha(toolbox/BIN/'Plugins'/SPEC['modules'][mod]) in rules,'stale toolbox build identity')
    root=(ROOT/'torelease'/stamp).resolve()
    require(root.parent==(ROOT/'torelease').resolve(),'use a fresh candidate name')
    root.mkdir(parents=True,exist_ok=False)
    seen={}
    for name,(guid,*modules) in SPEC['clients'].items():
        ws=workspaces/name
        dest=root/name/'content'
        source={BETA:beta,'CCBToolbox':toolbox}.get(name,ws/'content')
        require(not any(p.is_symlink() or p.is_junction() for p in source.rglob('*')),'linked workspace')
        shutil.copytree(source,dest,ignore=None if name in (BETA,'CCBToolbox') else shutil.ignore_patterns('*.dll'))
        if name not in (BETA,'CCBToolbox'):
            install_loader(dest)
            for mod in modules:
                rel=BIN/'Plugins'/SPEC['modules'][mod]
                (dest/rel).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile((beta if mod=='native' else plugins)/rel,dest/rel)
            edit_manifest(dest,name)
            if name=='CCB经典版': refresh_classic(dest)
            if name=='CityStateFounder': refresh_founder(dest)
        listing_data=read(ws/'workshop.json')
        for item,cn in [(listing_data,False)]+[(x,x['language']=='schinese') for x in listing_data['localizations']]:
            item['description']=listing(item['description'],name,cn)
            require(item['description'].count(URL)==1,'missing or duplicate URL')
        jsonfile(dest.parent/'workshop.json',listing_data)
        hashes=verify(dest,name)
        for path,digest in hashes.items():
            require(seen.setdefault(path,digest)==digest,'conflicting copies '+path)
        print('PASS', name,len(hashes),'DLLs')
    jsonfile(root/'verified-modules.json',seen)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('workspaces','plugins','beta'): p.add_argument(key,type=Path)
    p.add_argument('stamp')
    p.add_argument('--toolbox',required=True,type=Path)
    generate(**vars(p.parse_args()))
