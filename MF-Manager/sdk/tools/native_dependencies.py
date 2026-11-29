"""Record loaded CRT modules of our own idle native executable, never a game PID."""
from pathlib import Path
import ctypes,subprocess,json,hashlib,datetime
from ctypes import wintypes as w
C=Path(__file__).resolve().parents[1]
class Module(ctypes.Structure):
 _fields_=[('dwSize',w.DWORD),('th32ModuleID',w.DWORD),('th32ProcessID',w.DWORD),('GlblcntUsage',w.DWORD),('ProccntUsage',w.DWORD),('modBaseAddr',ctypes.c_void_p),('modBaseSize',w.DWORD),('hModule',w.HMODULE),('szModule',w.WCHAR*256),('szExePath',w.WCHAR*260)]
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
k.Module32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(Module)];k.Module32NextW.argtypes=[w.HANDLE,ctypes.POINTER(Module)];k.CloseHandle.argtypes=[w.HANDLE]
log=(C/('evidence/dependency-probe-'+datetime.datetime.now().strftime('%H%M%S_%f')+'.txt')).open('xb')
p=subprocess.Popen([str(C/'build/Release/mf3_multimod_runtime.exe')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log)
try:
 p.stdin.write(('IDENTITY OWNED_CONTROLLED '+'a'*32+' 1 134395597558213138 '+'b'*64+' 4096 4206 '+'c'*64+'\n').encode());p.stdin.flush()
 if not p.stdout.readline().startswith(b'RESOURCE '):raise RuntimeError('OWN_NATIVE_LOADER_NOT_READY')
 h=k.CreateToolhelp32Snapshot(0x18,p.pid)
 if h==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
 try:
  row=Module();row.dwSize=ctypes.sizeof(row);more=k.Module32FirstW(h,ctypes.byref(row));modules=[];required={}
  while more:
   path=Path(row.szExePath);name=row.szModule.lower();modules.append(dict(name=name,path=str(path)))
   if name in ('msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll','ucrtbase.dll'):required[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
   more=k.Module32NextW(h,ctypes.byref(row))
  if len(required)!=4:raise RuntimeError('CRT_DEPENDENCIES_INCOMPLETE')
 finally:k.CloseHandle(h)
finally:
 p.stdin.close();p.wait(timeout=4);log.close()
(C/'evidence/NATIVE_DEPENDENCIES.json').write_text(json.dumps(dict(scope='OWN_POPEN_CHILD_ONLY_NO_ATTACH',expected_probe_exit='HOST_START_FAILURE_NO_RESOURCE_ACK',exit=p.returncode,modules=modules,required_crt=required),indent=2))
print('NATIVE_CRT_DEPENDENCIES_RECORDED',len(required))

