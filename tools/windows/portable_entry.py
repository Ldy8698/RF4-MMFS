"""Entry point used by the native Windows launcher."""
import ctypes
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)
    path = ROOT/'data/manager/bootstrap.log'
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a',encoding='utf-8',buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            # Python is bootstrapped with an isolated _pth file. These paths
            # keep native extension and Qt plugin resolution package-local.
            runtime = ROOT/'runtime'
            qt = runtime/'packages/PySide6'
            dll_paths = [os.add_dll_directory(str(p)) for p in (runtime,runtime/'DLLs',qt)]
            os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = str(qt/'plugins/platforms')
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('RF4.MF.Portable')
            os.environ['QTWEBENGINEPROCESS_PATH'] = str(qt/'QtWebEngineProcess.exe')
            os.environ['QTWEBENGINE_RESOURCES_PATH'] = str(qt/'resources')
            os.environ['QTWEBENGINE_LOCALES_PATH'] = str(qt/'translations/qtwebengine_locales')
            os.environ.pop('QTWEBENGINE_DISABLE_SANDBOX',None)
            os.environ.pop('QTWEBENGINE_CHROMIUM_FLAGS',None)
            os.environ.pop('QTWEBENGINE_REMOTE_DEBUGGING',None)
            from PySide6.QtCore import QCoreApplication, Qt
            QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
            from mf_manager import main as run
            from portable_manager import PortableManager
            return run(PortableManager(ROOT), ROOT/'assets/RF4-Official-Manager.ico')
        except Exception:
            traceback.print_exc()
            return 1


if __name__ == '__main__':
    sys.exit(main())

