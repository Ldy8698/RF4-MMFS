import subprocess,json,os,sys
from pathlib import Path
import e14_runtime as e14

def observer_guard(pid, evidence_file=None):
    from process_census_mf2 import evaluate, runtime_context
    evidence = dict(status='BLOCKED', reasons=['CENSUS_NOT_COMPLETED'])
    try:
        command = """$ErrorActionPreference='Stop';
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false);
$p=@(Get-CimInstance Win32_Process -ErrorAction Stop |
 Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine,@{Name='CreationTicks';Expression={$_.CreationDate.ToFileTimeUtc().ToString()}});
ConvertTo-Json -InputObject $p -Compress -Depth 3"""
        result = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', command],
                                capture_output=True, timeout=8,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            raise RuntimeError('CENSUS_QUERY_FAILED:' + result.stderr.decode('utf-8', errors='replace')[-2048:])
        if len(result.stdout) > 4000000:
            raise RuntimeError('CENSUS_OUTPUT_LIMIT')
        rows = json.loads(result.stdout.decode('utf-8-sig'))
        if not isinstance(rows, list):
            raise RuntimeError('CENSUS_NOT_ARRAY')
        context = runtime_context()
        entry = Path(__file__).with_name('diagnostic_once_1d.py').resolve(strict=True)
        if Path(sys.argv[0]).resolve(strict=True) != entry:
            raise RuntimeError('CANDIDATE_CONTROLLER_PATH_NOT_VERIFIED')
        context['script'] = str(entry)  # exact signed entry, not a helper whitelist
        evidence['self_identity'] = context
        evidence['self_rows'] = [{k:r.get(k) for k in
                                 ('ProcessId','ParentProcessId','Name','ExecutablePath','CreationTicks')}
                                for r in rows if isinstance(r, dict) and r.get('ProcessId') == os.getpid()]
        decision = evaluate(rows, pid, os.getpid(), context['image'], context)
        evidence.update(decision)
    except Exception as exc:
        evidence['error'] = repr(exc)
        if hasattr(exc, 'detail'):
            evidence['rejected_row'] = exc.detail
    finally:
        if evidence_file is not None:
            e14.save_new(evidence_file, evidence)
    if evidence['status'] != 'PASS':
        raise RuntimeError('PROCESS_CENSUS_BLOCKED:' + json.dumps(evidence, ensure_ascii=False))
    return evidence
