"""Focused rejection/assessment tests using preserved owned evidence; NO Attach."""
from pathlib import Path
import copy,json,sys,ctypes
C=Path(__file__).resolve().parents[1];sys.path.insert(0,str(C));sys.path.insert(1,str(C.parents[1]/'mf1h4e14/mf2/integrated-candidate'))
import integrity
from process_census_mf2 import evaluate,LAUNCHER,LAUNCHER_SHA
latest=json.loads((C/'evidence/LATEST.json').read_text());folder=Path(latest['folder'])
actual=json.loads((folder/'MULTIMOD_WORKER_RESULT.json').read_text());w=json.loads((folder/'OFFLINE_RESULT.json').read_text())['worker']
checks=[]
def case(name,condition):
 if not condition:raise AssertionError(name)
 checks.append(dict(name=name,status='PASS'))
case('actual_owned_wiring_still_passes',integrity.assess(actual,w,'OWNED_CONTROLLED')=='PASS')
case('owned_never_passes_as_rf4',integrity.assess(actual,w,'RF4_READONLY')=='BLOCKED')
a=copy.deepcopy(actual);a['deliveries']=[r for r in a['deliveries'] if r['phase']!=1]
case('no_independent_stop_activity_is_not_exercised',integrity.assess(a,w,'OWNED_CONTROLLED')=='NOT_EXERCISED')
a=copy.deepcopy(actual);row=next(copy.deepcopy(r) for r in a['deliveries'] if r['owner']=='reel');row['phase']=1;a['deliveries'].append(row)
case('stopped_module_delivery_is_blocked',integrity.assess(a,w,'OWNED_CONTROLLED')=='BLOCKED')
a=copy.deepcopy(actual);next(r for r in a['deliveries'] if r['owner']=='reel' and r['phase']==2)['generation']=1
case('old_generation_after_restart_is_blocked',integrity.assess(a,w,'OWNED_CONTROLLED')=='BLOCKED')
a=copy.deepcopy(actual);a['cleanup']['inflight_api_unknown']=True
case('unfinished_api_is_blocked',integrity.assess(a,w,'OWNED_CONTROLLED')=='BLOCKED')
b=copy.deepcopy(w);b['exit_before_termination']=False
case('return_code_does_not_prove_natural_exit',integrity.assess(actual,b,'OWNED_CONTROLLED')=='BLOCKED')
a=copy.deepcopy(actual);a['stages'][1]['status']['broker']['physical_attach_count']=3
case('duplicate_physical_hook_is_blocked',integrity.assess(a,w,'OWNED_CONTROLLED')=='BLOCKED')
a=copy.deepcopy(actual);a['deliveries'][0]['origin']='SYNTHETIC'
case('synthetic_origin_is_blocked',integrity.assess(a,w,'OWNED_CONTROLLED')=='BLOCKED')
# Reuse unchanged Windows census policy: exact signed candidate entry, no broad
# Python helper exemptions. These are explicit synthetic process-table fixtures.
image=r'D:\ANACONDA\python.exe';script=str(C/'diagnostic_once_1d.py');tail='-B "'+script+'" --execute-after-approval --pid 200'
ctx=dict(image=image,ticks='134395597558213138',launcher_hash=LAUNCHER_SHA,script=script)
rows=[dict(ProcessId=100,ParentProcessId=101,Name='python.exe',ExecutablePath=image,CommandLine='"'+image+'" '+tail,CreationTicks='134395597558213130'),dict(ProcessId=101,ParentProcessId=1,Name='python.exe',ExecutablePath=LAUNCHER,CommandLine='"'+LAUNCHER+'" '+tail,CreationTicks='134395597558213000'),dict(ProcessId=200,ParentProcessId=1,Name='rf4_x64.exe',ExecutablePath=r'C:\OFFLINE\rf4_x64.exe',CommandLine='client',CreationTicks='134395597558212000')]
case('strict_candidate_parent_exclusion',evaluate(rows,200,100,image,ctx)['status']=='PASS')
bad=copy.deepcopy(rows);bad[1]['CommandLine']+=' --different'
case('parent_argument_mismatch_remains_blocked',evaluate(bad,200,100,image,ctx)['status']=='BLOCKED')
bad=copy.deepcopy(rows);bad.append(dict(ProcessId=300,ParentProcessId=1,Name='python.exe',ExecutablePath=image,CommandLine='python observe_other.py'))
case('other_observer_still_blocked',evaluate(bad,200,100,image,ctx)['status']=='BLOCKED')
(C/'evidence/FOCUSED_CHECKS.json').write_text(json.dumps(dict(scope='OFFLINE_NO_ATTACH',passed=len(checks),failed=0,checks=checks),indent=2));print('FOCUSED_OFFLINE_PASS',len(checks))
