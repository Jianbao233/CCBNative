"""Check GameCore interface ownership before building or combining manifests."""
from pathlib import Path
import json
import re
import sys
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / 'native/registry.json'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'duplicate JSON key {key}')
        result[key] = value
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique)


def validate(manifests):
    claimed = {}
    for entry in manifests:
        owner = entry['owner']
        def claim(kind, key):
            require(isinstance(key, str) and key.strip(), f'empty {kind}')
            token = (kind, key.casefold())
            require(token not in claimed, f'{kind} collision {key}: {claimed.get(token)} / {owner}')
            claimed[token] = owner
        require(entry['schema'] == 1 and entry['abi'] > 0, 'unsupported contract')
        if 'modId' in entry:
            claim('modId', str(UUID(entry['modId'])))
        for key in ('owner', 'plugin', 'namespace'):
            claim(key, entry[key])
        for cap in entry['capabilities']:
            require(cap['version'] > 0 and cap['methods'], 'missing capability contract')
            claim('capability', cap['id'])
            for site in cap['exclusive']:
                claim('exclusive', site)
            for method, spec in cap['methods'].items():
                claim('method', entry['namespace'] + '.' + method)
                require(spec['access'] in ('read','write') and isinstance(spec['args'],list)
                        and isinstance(spec['returns'],list), 'incomplete signature')


def check_clients(entry, clients, peers=()):
    sources, ids, owners = set(), set(), {entry['owner'].casefold()}
    for other in peers:
        if 'modId' in other:
            ids.add(str(UUID(other['modId'])))
        owners.add(other['owner'].casefold())
    route_writer = None
    writers = set()
    caps = {c['id']:c for c in entry['capabilities']}
    for c in clients:
        key = str(UUID(c['modId']))
        require(key not in ids and c['owner'].casefold() not in owners, 'duplicate consumer')
        ids.add(key)
        owners.add(c['owner'].casefold())
        require(c['optional'] is True and c['abi']==entry['abi'], 'client ABI or dependency')
        require(c['uses'] and c['owner'].strip(), 'empty consumer')
        for name, use in c['uses'].items():
            path = use.get('script', '')
            require(isinstance(path, str) and path.endswith('.lua') and ':' not in path
                    and '\\' not in path and all(part not in ('', '.', '..') for part in path.split('/')),
                    'expected a relative Lua source path')
            require(name in caps and use['version']==caps[name]['version'], 'capability version')
            if name in ('turnBatch','disconnectHandoff'):
                require(use.get('access')=='write' and name not in writers,f'{name} ownership')
                writers.add(name)
            if name=='researchOverflow':
                require(use.get('access')=='read','overflow is read-only')
            if name=='trade':
                require(use.get('access') in ('read','write'), 'trade access')
                if use['access']=='write':
                    require(route_writer is None, f'trade completion has two owners: {route_writer}, {key}')
                    route_writer = key
            if name=='appeal':
                slot = use['source']
                require(type(slot) is int and 1 <= slot <= 16 and slot not in sources, 'appeal slot')
                sources.add(slot)


def check(extra=()):
    entry = read(LOCAL)
    peers = [read(path) for path in extra]
    extensions = entry.get('extensions', [])
    validate([entry, *extensions, *peers])
    contracts = dict(entry, capabilities=entry['capabilities'] +
                     [cap for extension in extensions for cap in extension['capabilities']])
    check_clients(contracts, [read(p) for p in sorted((ROOT/'consumers').glob('*.json'))], peers)
    require('modId' not in entry and not list(ROOT.glob('*.modinfo')), 'framework cannot be a mod')
    require((entry['domain'],entry['scope'],entry['abi']) ==
            ('GameCore.Gameplay','embedded',1), 'review scope or ABI change')
    src = ROOT/'native'
    unit = (src/'CCBNative.cpp').read_text(encoding='utf8')
    require(re.findall(r'LuaNewGlobalTable\(L, "([^"]+)"', unit)==[entry['namespace']], 'namespace drift')
    require(entry['plugin'] in (src/'CCBNative.rc').read_text(encoding='utf8'), 'plugin drift')
    code = unit + ''.join(path.read_text(encoding='utf8') for path in src.glob('*.h'))
    registered = re.findall(r'bindMethod<[^>]+>\(L, "(\w+)", "CCBNative\.\1"\)', code)
    expected, sites = [], []
    for cap in entry['capabilities']:
        expected.extend(cap['methods'])
        sites.extend(cap['exclusive'])
        require(cap['version']==1 and '"'+cap['id'].capitalize()+'Version"' in unit, 'capability drift')
    require(sorted(registered)==sorted(expected), 'unregistered or missing Lua methods')
    require(code.count('->InstallHook(') == len(sites) and all(site in code for site in sites),
            'exclusive ownership mismatch')


if __name__ == '__main__':
    check(sys.argv[1:])
    print('PASS: provider, clients and supplied peer manifests')
