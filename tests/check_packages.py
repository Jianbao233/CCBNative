"""Standalone checks for manifest conflicts and shared runtime ownership."""
import sys
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from bundle import validate_spec, SPEC, source_files, ROOT
validate_spec()
names=list(SPEC['clients'])
for case in ('id','plugin','module','missing','path','extension'):
    item=deepcopy(SPEC)
    one,two=(item['clients'][k] for k in names[:2])
    if case=='id': two[0]=one[0]
    if case=='plugin': two.append(two[-1])
    if case=='module': item['modules']['native']=item['modules']['founder']
    if case=='missing': two.remove('native')
    if case=='extension':
        item['clients']['CCBToolbox'].remove('toolboxXP2')
        item['clients'][next(k for k in names if k!='CCBToolbox')].append('toolboxXP2')
    if case=='path': item['modules']['native']='../escape.dll'
    try:
        validate_spec(item)
    except ValueError:
        continue
    raise AssertionError(case)
assert not list(ROOT.glob('*.modinfo'))
assert all(src.suffix not in ('.dll','.zip','.exe') for src in source_files())
print('PASS package conflicts, mandatory shared plugin and source distribution')
