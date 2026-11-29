"""Standalone C++ SDK protocol regression using synthetic inputs."""
import argparse
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('executable', type=Path)
    args = parser.parse_args()
    executable = args.executable.resolve(strict=True)
    identity = 'IDENTITY OWNED_CONTROLLED ' + 'a'*32 + ' 1 1 ' + 'b'*64 + ' 1 2 ' + 'c'*64
    commands = [
        identity, *['ACK']*4, 'STATUS',
        'EVENT widget 1 1 1 1 1 1 0 0 0 0 0 0', 'STATUS',
        'STOP reel', 'ACK', 'ACK', 'STATUS',
        'START reel', 'ACK', 'ACK', 'STATUS',
        'CLOSE', *['ACK']*4,
    ]
    result = subprocess.run([str(executable)], input='\n'.join(commands)+'\n',
                            capture_output=True, text=True, timeout=20)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    lines = result.stdout.splitlines()
    assert lines[-1] == 'CLOSED', lines
    status = [json.loads(s.removeprefix('STATUS ')) for s in lines if s.startswith('STATUS ')]
    assert [s['leases'] for s in status] == [4,4,2,4,0], status
    assert [s['subscriptions'] for s in status] == [8,8,4,8,0], status
    assert status[1]['delivered'] == 2, status[1]
    assert status[3]['generations']['reel'] == 2, status[3]
    assert status[-1]['resources_confirmed'], status[-1]
    invalid = subprocess.run([str(executable)],input='INVALID\n',capture_output=True,text=True,timeout=20)
    assert invalid.returncode == 2 and 'IDENTITY_FORMAT' in invalid.stderr
    print('PASS native SDK event delivery, leases, module restart, cleanup, and invalid identity')


if __name__ == '__main__':
    main()

