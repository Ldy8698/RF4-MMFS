"""Self-owned fixture. No game module or process lookup."""
import ctypes,json,sys,os,struct
from pathlib import Path
q=json.loads(Path(sys.argv[1]).read_text());dll=ctypes.WinDLL(q['dll'])
data=Path(q['dll']).read_bytes();pe=struct.unpack_from('<I',data,0x3c)[0];size=struct.unpack_from('<I',data,pe+24+56)[0]
print(json.dumps(dict(pid=os.getpid(),nonce=q['nonce'],base=hex(dll._handle),size=size,targets={key:dict(address=hex(ctypes.cast(getattr(dll,name),ctypes.c_void_p).value),rva=ctypes.cast(getattr(dll,name),ctypes.c_void_p).value-dll._handle) for key,name in [('widget','fast_one'),('probe','interior_site')]})),flush=True)
for line in sys.stdin:
 if line.strip()=='STOP':break
 if line.strip()!='FAST':raise RuntimeError('OWNED_COMMAND')
 for n in range(3):dll.fast_one(n);dll.interior_function(n)
 print('DONE',flush=True)
