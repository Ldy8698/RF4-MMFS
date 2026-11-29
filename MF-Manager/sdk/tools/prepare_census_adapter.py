from pathlib import Path
import sys,inspect
C=Path(__file__).resolve().parents[1];MF2=C.parents[1]/'mf1h4e14/mf2/integrated-candidate'
sys.path.insert(0,str(MF2));import diagnostic_once_1d
s=inspect.getsource(diagnostic_once_1d.observer_guard)
s=s.replace("context = runtime_context()", """context = runtime_context()
        entry = Path(__file__).with_name('diagnostic_once_1d.py').resolve(strict=True)
        if Path(sys.argv[0]).resolve(strict=True) != entry:
            raise RuntimeError('CANDIDATE_CONTROLLER_PATH_NOT_VERIFIED')
        context['script'] = str(entry)  # exact signed entry, not a helper whitelist""")
(C/'census_guard.py').write_text('import subprocess,json,os,sys\nfrom pathlib import Path\nimport e14_runtime as e14\n\n'+s)
