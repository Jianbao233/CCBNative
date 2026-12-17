"""Negative ownership tests with synthetic peer manifests. No game access."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.check_registry import LOCAL, check, read, validate

check()
base = read(LOCAL)
peer = deepcopy(base)
peer.update(modId='330179b0-a3f5-4d08-86c5-67637d80ddf3',owner='Example.Other', namespace='ExampleOther', plugin='ExampleOther.dll')
for cap in peer['capabilities']:
    cap['id'] = 'other.' + cap['id']
    cap['exclusive'] = []
validate([base, peer])
for field in ('owner', 'plugin', 'namespace', 'exclusive', 'id'):
    conflict = deepcopy(peer)
    if field in ('exclusive', 'id'):
        conflict['capabilities'][0][field] = base['capabilities'][0][field]
    else:
        conflict[field] = base[field].upper()
    try:
        validate([base, conflict])
    except ValueError as err:
        assert 'collision' in str(err), err
    else:
        raise AssertionError(field)
print('Registry: local bindings, compatible peer and provider conflict checks passed')

from tools.check_registry import check_clients
one = read(LOCAL.parents[1]/'consumers/expanded.json')
two = deepcopy(one)
two.update(owner="Other", modId="f748a487-d411-43b3-8c62-2813fcfe8499")
two['uses']['trade']['access']='read'
for problem in ('slot', 'version', 'required', 'abi', 'writer'):
    candidate = deepcopy(two)
    if problem != 'slot':
        candidate['uses']['appeal']['source'] = 2
    if problem == 'writer': candidate['uses']['trade']['access']='write'
    if problem == 'version': candidate['uses']['trade']['version']=2
    if problem == 'required': candidate['optional']=False
    if problem == 'abi': candidate['abi']=2
    try: check_clients(base,[one,candidate])
    except ValueError: pass
    else: raise AssertionError(problem)
two['uses']['appeal']['source']=2
check_clients(base,[one,two])
for problem in ('provider-id', 'provider-owner', 'script', 'no-use'):
    candidate = deepcopy(two)
    if problem == 'provider-id': candidate['modId'] = peer['modId']
    if problem == 'provider-owner': candidate['owner'] = peer['owner'].upper()
    if problem == 'script': candidate['uses']['trade']['script'] = '../unregistered.lua'
    if problem == 'no-use': candidate['uses'] = {}
    try: check_clients(base,[one,candidate],[peer])
    except ValueError: pass
    else: raise AssertionError(problem)
ext,=base['extensions']
tc=read(LOCAL.parents[1]/'consumers/toolbox.json')
contract=dict(base,capabilities=base['capabilities']+ext['capabilities'])
check_clients(contract,[one,tc])
for case in ('turnBatch','disconnectHandoff','researchOverflow','owner'):
    other=deepcopy(tc)
    other.update(owner='Test',modId=two['modId'])
    if case!='owner':
        other['uses']={case:dict(other['uses'][case],access='read' if case in ('turnBatch','disconnectHandoff') else 'write')}
    try: check_clients(contract,[tc,other])
    except ValueError: pass
    else: raise AssertionError(case)
