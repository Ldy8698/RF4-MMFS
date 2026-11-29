"""Read runtime inputs that must be compiled by Frida on the target."""
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile


def agent_asset(path, encoding='utf-8'):
    path = Path(path)
    for parent in path.parents:
        archive = parent/'runtime.assets'
        if archive.is_file():
            with ZipFile(archive) as source:
                with TextIOWrapper(source.open(path.relative_to(parent).as_posix()),encoding=encoding) as text:
                    return text.read()
    raise FileNotFoundError(f'Runtime asset bundle missing: {path.name}')

