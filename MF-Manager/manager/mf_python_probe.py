"""Emit one versioned record for the Windows MF launch scripts."""
import importlib
import json
import struct
import sys
import sysconfig


PROTOCOL = 'mf-python-probe-v1'
PROFILES = {
    'core': ('tkinter', 'venv'),
    'setup': ('tkinter', 'venv', 'ensurepip'),
    'install': ('tkinter', 'venv', 'pip'),
    'legacy': ('tkinter', 'venv', 'frida', 'PIL.Image'),
    'manager': ('tkinter', 'venv', 'frida', 'PIL.Image', 'psutil', 'PySide6.QtWidgets'),
}


def check(args):
    facts = dict(version='.'.join(str(n) for n in sys.version_info[:3]),
                 bits=struct.calcsize('P') * 8, platform=sysconfig.get_platform(),
                 executable=sys.executable)
    if len(args) != 1 or args[0] not in PROFILES:
        return 5, dict(facts, category='arguments', detail='Expected one supported probe profile.')
    if (sys.version_info[:2] != (3, 9) or facts['bits'] != 64
            or facts['platform'] != 'win-amd64' or sys.implementation.name != 'cpython'):
        return 2, dict(facts, category='version', detail='Expected CPython 3.9 x64 (Windows AMD64).')
    for name in PROFILES[args[0]]:
        builtin = name in ('tkinter', 'venv', 'ensurepip')
        try:
            module = importlib.import_module(name)
            if name == 'tkinter':
                facts['tcl'] = module.Tcl().eval('info patchlevel')
        except Exception as exc:
            return (3 if builtin else 4), dict(
                facts, category='component' if builtin else 'dependency', component=name,
                detail=f'{type(exc).__name__}: {exc}')
    return 0, dict(facts, category='ok')


if __name__ == '__main__':
    code, result = check(sys.argv[1:])
    print(json.dumps(dict(result, protocol=PROTOCOL), ensure_ascii=True))
    sys.exit(code)

