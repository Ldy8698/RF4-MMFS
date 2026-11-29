"""Build RELEASE-01 without copying player data or development trees."""
import argparse
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import py_compile
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MF = ROOT/'MF-Manager/manager'
SERVER = ROOT/'MODServer/local-runtime'
MODULE = ROOT/'Modules/High-Pressure'
TRIAL = 'payload/modserver-mf-fatigue-runtime-readonly/'
LOCK = 'payload/research/LOCK-BC-V2.4/'
UI = 'payload/research/NATIVE-UI-02/'
HUD = 'payload/dependencies/RF4-Fishing-HUD-DATA/src/'
MODEL = 'payload/research/NATIVE-UI-01/'


def digest(path):
    hash_ = hashlib.sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda:file.read(1024*1024), b''):
            hash_.update(chunk)
    return hash_.hexdigest()


def copy(src, dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(src,dst)


def compile_to(src, dst, logical, replacements=(), asset_import=False, strip_tools=False):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if not replacements and not asset_import and not strip_tools:
        py_compile.compile(str(src),str(dst),dfile=logical,doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        return
    data = src.read_text(encoding='utf-8-sig')
    for old,new in replacements:
        if old not in data:
            raise ValueError(f'Portable build marker missing in {src.name}: {old}')
        data = data.replace(old,new)
    if strip_tools:
        lines = data.splitlines(keepends=True)
        for node in reversed(ast.parse(data).body):
            standalone = (isinstance(node,ast.If) and
                          ast.unparse(node.test) == "__name__ == '__main__'")
            developer = (src.name=='module.py' and isinstance(node,ast.FunctionDef) and node.name=='tool')
            if standalone or developer:
                del lines[node.lineno-1:node.end_lineno]
        data = ''.join(lines)
    if asset_import:
        data = 'from runtime_assets import agent_asset\n'+data
    with tempfile.TemporaryDirectory() as temp:
        code = Path(temp)/src.name
        code.write_text(data,encoding='utf-8')
        compile_to(code,dst,logical)


def write_assets(source, target, names):
    with ZipFile(target,'w',ZIP_DEFLATED,compresslevel=7) as zip_:
        for name in sorted(names):
            zip_.write(source/name,name)


def app(stage):
    directory = stage/'app'
    directory.mkdir()
    for filename in ('mf_manager.py','manager_backend.py','mf_host.py'):
        substitutions = ()
        if filename=='mf_host.py':
            substitutions = (("(self.root/name).read_text(encoding='utf-8-sig')",
                              "agent_asset(self.root/name, 'utf-8-sig')"),)
        compile_to(MF/filename,directory/Path(filename).with_suffix('.pyc'),f'app/{filename}',
                   substitutions,bool(substitutions))
    for name in ('portable_entry.py','portable_manager.py','runtime_assets.py','server_parameters.py','server_parameters_ui.py','admin_panel_ui.py'):
        compile_to(HERE/name,directory/Path(name).with_suffix('.pyc'),f'app/{name}')
    write_assets(MF,stage/'runtime.assets',('agent.js','broker.js'))


def module(stage):
    dest = stage/'modules/rf4.high-pressure'
    dest.mkdir(parents=True)
    manifest = json.loads((MODULE/'module.json').read_text(encoding='utf-8-sig'))
    manifest['entry'] = 'module.pyc'
    manifest.pop('tools',None)
    (dest/'module.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    convert = {
        'module.py': [],
        LOCK+'wear-native-publisher.py': [
            ("(ROOT / 'lock-bc-v2.js').read_text(encoding='utf-8')","agent_asset(ROOT / 'lock-bc-v2.js')"),
            ("(ROOT / 'balance' / 'c-smooth-gain.cjs').read_text(encoding='utf-8')","agent_asset(ROOT / 'balance/c-smooth-gain.cjs')"),
            ("(ROOT/'short-window/short-window.js').read_text(encoding='utf-8')","agent_asset(ROOT/'short-window/short-window.js')"),
        ],
        LOCK+'native_ui_adapter.py': [("(ROOT / name).read_text(encoding='utf-8')","agent_asset(ROOT / name)")],
        TRIAL+'native-xmm-rf4-trial.py': [("return path.read_text(encoding='utf-8-sig')","return agent_asset(path,'utf-8-sig')")],
        HUD+'diagnose_widget_binding.py': [
            ("Path(__file__).with_name('initial_widget_binding.js').read_text(encoding='utf-8-sig')",
             "agent_asset(Path(__file__).with_name('initial_widget_binding.js'),'utf-8-sig')")],
        LOCK+'mf-hud-compat.py': [],
        HUD+'observe.py': [],
    }
    for name, rules in convert.items():
        source = MODULE/name
        script = source.read_text(encoding='utf-8-sig')
        references = [(f"'{Path(other).name}'",f"'{Path(other).with_suffix('.pyc').name}'")
                      for other in convert if f"'{Path(other).name}'" in script]
        compile_to(source,(dest/name).with_suffix('.pyc'),name,[*rules,*references],bool(rules),strip_tools=True)
    assets = [TRIAL+n for n in ('shared-hook-broker-native.js','fatigue-native-xmm-control.js','fatigue-native-xmm.c',
                               'fatigue-native-dynamic-control.js','fatigue-native-dynamic.c','fatigue-local-lock.js',
                               'fatigue-native-friction.js','fatigue-lock-native-sampler.js','fatigue-fight-lifecycle.js',
                               'fatigue-integration.cjs')]
    assets += [LOCK+n for n in ('lock-bc-v2.js','balance/c-smooth-gain.cjs','short-window/short-window.js')]
    assets += [MODEL+n for n in ('native-risk-module.js','risk-ui-model.cjs','unity-risk-presenter.js')]
    assets += [HUD+'initial_widget_binding.js']
    write_assets(MODULE,dest/'runtime.assets',assets)
    for name in (LOCK+'TEST_PROFILE_V24.json',LOCK+'short-window/C_SMOOTH_GAIN_LOCK_R2_RATE4.json',
                 UI+'hud-layout.json',UI+'UnityProject/BundleGaugeClean/rf4-native-hud'):
        copy(MODULE/name,dest/name)


def bundled_python(stage, home, site):
    runtime = stage/'runtime'
    for pattern in ('python.exe','pythonw.exe','python3.dll','python39.dll','vcruntime*.dll','LICENSE.txt'):
        for src in home.glob(pattern):
            copy(src,runtime/src.name)
    for src in (home/'DLLs').iterdir():
        if src.suffix in ('.pyd','.dll') and not src.name.startswith('_test') and not src.name.endswith('_test.pyd') :
            copy(src,runtime/'DLLs'/src.name)
    for folder in ('tcl8.6','tk8.6'):
        shutil.copytree(home/'tcl'/folder,runtime/'tcl'/folder,ignore=shutil.ignore_patterns('demos','*.lib'))
    with ZipFile(runtime/'python39.zip','w',ZIP_DEFLATED,compresslevel=7) as stdlib, tempfile.TemporaryDirectory() as temp:
        omitted = {'test','tests','site-packages','ensurepip','idlelib','turtledemo','__pycache__'}
        buffer = Path(temp)/'lib.pyc'
        for src in sorted((home/'Lib').rglob('*.py')):
            rel = src.relative_to(home/'Lib')
            if omitted.intersection(rel.parts):
                continue
            compile_to(src,buffer,rel.as_posix())
            stdlib.write(buffer,rel.with_suffix('.pyc').as_posix())
    (runtime/'python39._pth').write_text('.\npython39.zip\nDLLs\npackages\n../app\n',encoding='ascii')
    packages = runtime/'packages'
    for name in ('PIL','frida','psutil','shiboken6','yaml'):
        shutil.copytree(site/name,packages/name,ignore=shutil.ignore_patterns('__pycache__','tests','*.pyi','*.lib'))
    copy(site/'typing_extensions.py',packages/'typing_extensions.py')
    for dist in site.glob('*.dist-info'):
        if dist.name.casefold().startswith(('pillow','frida','pyside6','psutil','shiboken6','typing_extensions','pyyaml')):
            shutil.copytree(dist,packages/dist.name,
                            ignore=shutil.ignore_patterns('RECORD','INSTALLER','direct_url.json','__pycache__'))
    qt = site/'PySide6'
    qt_out = packages/'PySide6'
    webengine = {
        'QtWebEngineCore.pyd','QtWebEngineWidgets.pyd','QtWebEngineProcess.exe',
        'QtNetwork.pyd','QtPrintSupport.pyd','QtWebChannel.pyd','QtPositioning.pyd',
        'Qt6WebEngineCore.dll','Qt6WebEngineWidgets.dll','Qt6Network.dll','Qt6OpenGL.dll',
        'Qt6Positioning.dll','Qt6PrintSupport.dll','Qt6Qml.dll','Qt6QmlMeta.dll',
        'Qt6QmlModels.dll','Qt6QmlWorkerScript.dll','Qt6Quick.dll','Qt6QuickWidgets.dll','Qt6WebChannel.dll',
    }
    for name in sorted(webengine):
        copy(qt/name,qt_out/name)
    for name in ('icudtl.dat','v8_context_snapshot.bin','qtwebengine_resources.pak',
                 'qtwebengine_resources_100p.pak','qtwebengine_resources_200p.pak'):
        copy(qt/'resources'/name,qt_out/'resources'/name)
    for name in ('en-US.pak','zh-CN.pak'):
        relative = Path('translations/qtwebengine_locales')/name
        copy(qt/relative,qt_out/relative)
    for path in qt.iterdir():
        if path.is_file() and (path.suffix=='.py' or path.name in
                ('QtCore.pyd','QtGui.pyd','QtWidgets.pyd','QtTest.pyd','Qt6Core.dll','Qt6Gui.dll',
                 'Qt6Widgets.dll','Qt6Test.dll','pyside6.abi3.dll') or path.name.startswith(('msvcp','concrt'))):
            copy(path,qt_out/path.name)
    for folder in ('support','plugins/platforms','plugins/styles','plugins/imageformats'):
        if (qt/folder).exists():
            shutil.copytree(qt/folder,qt_out/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyi'))


def hud_module(stage):
    spec = importlib.util.spec_from_file_location('build_hud',ROOT/'Modules/Fish-Fight-HUD/packaging/build_hud.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    builder.stage(stage/'modules'/builder.MODULE_ID, ROOT/'Modules/Fish-Fight-HUD/native-source', compile_to,copy)


def build(stage, home, site, csc):
    app(stage)
    module(stage)
    hud_module(stage)
    bundled_python(stage,home,site)
    for name in ('bin/launcher.exe','bin/gameserver.exe','bin/gateway.exe','bin/seed.exe',
                 'server_data/static.sqlite3','server_data/compat_parts.json','native-extra-wear.json','LICENSE'):
        copy(SERVER/name, stage/'MODServer'/name)
    copy(HERE/'default.json',stage/'MODServer/default.json')
    copy(HERE/'使用说明.md',stage/'使用说明.md')
    copy(HERE/'使用说明.md',stage/'MODServer/发布说明.md')
    icon = stage/'assets/RF4-Official-Manager.ico'
    copy(HERE/'assets/RF4-Official-Manager.ico',icon)
    launcher = stage/'RF4-MF-Manager.exe'
    subprocess.run([str(csc),'/nologo','/target:winexe','/platform:x64','/optimize+',
                    '/reference:System.Windows.Forms.dll',f'/win32icon:{icon}',f'/out:{launcher}',str(HERE/'PortableLauncher.cs')],check=True)
    manifest = {p.relative_to(stage).as_posix():digest(p) for p in sorted(stage.rglob('*')) if p.is_file()}
    (stage/'SHA256.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--site',type=Path,default=MF/'.venv/Lib/site-packages')
    parser.add_argument('--csc',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'dist/RF4-Portable-Windows-x64-R2.zip')
    parser.add_argument('--stage',type=Path)
    args = parser.parse_args()
    if sys.version_info[:3]!=(3,9,13) or sys.maxsize<2**32:
        parser.error('Use Windows CPython 3.9.13 AMD64 to build the portable interpreter and project bytecode together.')
    home = Path(sys.base_prefix)
    stage = args.stage or Path(tempfile.mkdtemp(prefix='rf4-release-stage-'))
    stage = stage.resolve()
    stage.mkdir(parents=True,exist_ok=True)
    if any(stage.iterdir()):
        parser.error('Stage must be empty')
    output = args.output.resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    build(stage,home,args.site.resolve(),args.csc)
    temporary = output.with_suffix('.building')
    with ZipFile(temporary,'w',ZIP_DEFLATED,compresslevel=5) as zip_:
        for file in sorted(stage.rglob('*')):
            if file.is_file():
                zip_.write(file,file.relative_to(stage).as_posix())
    with ZipFile(temporary) as check:
        corrupt = check.testzip()
        if corrupt:
            raise RuntimeError(f'Corrupt distribution member: {corrupt}')
    temporary.replace(output)
    hud = stage/'modules/rf4.fish-hud'
    hud_zip = output.parent/'RF4-Fish-Fight-HUD-MF.zip'
    with ZipFile(hud_zip,'w',ZIP_DEFLATED,compresslevel=7) as archive:
        for path in sorted(hud.rglob('*')):
            if path.is_file():
                archive.write(path,path.relative_to(hud.parent).as_posix())
    hud_zip.with_suffix('.sha256').write_text(f'{digest(hud_zip)}  {hud_zip.name}'+chr(10),encoding='ascii')
    output.with_suffix('.sha256').write_text(f'{digest(output)}  {output.name}\n',encoding='ascii')
    print(f'STAGE={stage}')
    print(f'PACKAGE={output}')


if __name__=='__main__':
    main()

