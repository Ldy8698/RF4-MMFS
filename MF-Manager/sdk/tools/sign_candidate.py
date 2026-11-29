"""Explicit reviewed offline signing; never imported by runtime."""
from pathlib import Path
import sys,json,hashlib,time,difflib
C=Path(__file__).resolve().parents[1];M=C.parent;F=M.parent;ROOT=F.parents[1];MF2=F/'mf1h4e14/mf2/integrated-candidate'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before=json.loads((C/'evidence/FROZEN_BEFORE.json').read_text())
for name,pin in before.items():
 if sha(Path(name))!=pin:raise RuntimeError('FROZEN_CHANGED:'+name)
frozen={}
for folder in [M/'candidate',MF2]:
 for p in folder.rglob('*'):
  if p.is_file() and not any(x in p.parts for x in ['__pycache__','runs','tmp']):frozen[str(p)]=sha(p)
m2=json.loads((MF2/'CANDIDATE_MANIFEST.json').read_text())
for key in ['protected_sources','historical_locks']:
 for name,pin in m2[key].items():frozen[str(ROOT/name)]=pin
for name,pin in m2['runtime']['files'].items():frozen[name]=pin
for p in F.rglob('*.attempt.json'):frozen[str(p)]=sha(p)
extra=[M/'MANIFEST.json',F/'mf1h4e2/src/framework/config_store.cpp',F/'mf1h4e2/include/rf4_mod/v1/config_store.hpp',F/'mf1h4e7/self_owned_broker_probe.py',F/'mf1h4e14/mf2/lifecycle-core/build/owned_target.dll',Path(sys.base_prefix)/'python39.dll']
for p in extra:frozen[str(p)]=sha(p)
for p in (Path(sys.prefix)/'Lib/site-packages/frida').rglob('*'):
 if p.is_file() and p.suffix in ('.py','.pyd') and '__pycache__' not in p.parts:frozen[str(p)]=sha(p)
crt=json.loads((C/'evidence/NATIVE_DEPENDENCIES.json').read_text())['required_crt']
for name,pin in crt.items():
 if sha(Path(name))!=pin:raise RuntimeError('CRT_CHANGED:'+name)
 frozen[name]=pin
files={}
for p in list(C.glob('*.py'))+[C/'CMakeLists.txt']+[p for folder in ['include','src','tests','tools'] for p in (C/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]+[C/'build/Release/mf3_multimod_runtime.exe']:
 files[p.relative_to(C).as_posix()]=sha(p)
manifest=dict(candidate='MF3_RF4_READONLY_MULTIMOD',files=files,frozen_dependencies=frozen,mf2_manifest_sha256=sha(MF2/'CANDIDATE_MANIFEST.json'),
 hooks=[0x6330c0,0x504cf1],seconds=10,worker_watchdog_seconds=35,native_write=False,gameplay_enabled=False,OS_DETACH_ATTESTED=False,
 require_target_created_after_ticks=str(time.time_ns()//100+116444736000000000),production_identity_pass=False)
p=C/'CANDIDATE_MANIFEST.json'
if p.exists():
 previous=C/'evidence'/('CANDIDATE_MANIFEST.'+sha(p)+'.json')
 if not previous.exists():previous.write_bytes(p.read_bytes())
p.write_text(json.dumps(manifest,indent=2)+'\n')
(C/'evidence/CANDIDATE_SEAL.json').write_text(json.dumps(dict(manifest_sha256=sha(p),native_sha256=files['build/Release/mf3_multimod_runtime.exe'],broker_sha256=sha(M/'candidate/shared_hook_broker.js'),mf2_manifest_sha256=manifest['mf2_manifest_sha256']),indent=2))
for name,original,candidate in [('data_bus.hpp',M/'candidate/include/rf4_mod/v1/data_bus.hpp',C/'include/rf4_mod/v1/data_bus.hpp'),('data_bus.cpp',M/'candidate/src/data_bus.cpp',C/'src/data_bus.cpp'),('census_guard.py',MF2/'diagnostic_once_1d.py',C/'census_guard.py')]:
 (C/'evidence'/(name+'.diff')).write_text(''.join(difflib.unified_diff(original.read_text(encoding='utf-8-sig').splitlines(True),candidate.read_text(encoding='utf-8-sig').splitlines(True),fromfile=str(original),tofile=str(candidate))),encoding='utf-8')
print(sha(p))
