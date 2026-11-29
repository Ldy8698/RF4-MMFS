from pathlib import Path
p=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate/integrity.py');s=p.read_text()
s=s.replace("before=worker.get('before_close',{}).get('broker',{})", """stages=worker.get('stages',[])
 if [s.get('stage') for s in stages]!=['all_running','reel_stopped','reel_restarted']:return 'BLOCKED'
 for stage,count in zip(stages,[4,2,4]):
  bstage=stage.get('status',{}).get('broker',{})
  if bstage.get('logical_leases')!=count or bstage.get('physical_active')!=2 or bstage.get('physical_attach_count')!=2 or bstage.get('physical_detach_count')!=0:return 'BLOCKED'
 if n.get('generations')!={'hud':1,'reel':2,'metrics':1}:return 'BLOCKED'
 before=worker.get('before_close',{}).get('broker',{})""")
p.write_text(s)
p=p.parent/'tools/sign_candidate.py';s=p.read_text().replace("files={}\n", """crt=json.loads((C/'evidence/NATIVE_DEPENDENCIES.json').read_text())['required_crt']
for name,pin in crt.items():
 if sha(Path(name))!=pin:raise RuntimeError('CRT_CHANGED:'+name)
 frozen[name]=pin
files={}
""");p.write_text(s)
