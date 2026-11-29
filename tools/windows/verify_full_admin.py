"""Browser-level regression against an isolated real packaged GoServer."""
import os
from pathlib import Path
import sys
import time

ROOT = Path(sys.argv[1]).resolve()
RUNTIME = ROOT/'runtime'
QT = RUNTIME/'packages/PySide6'
HANDLES = [os.add_dll_directory(str(p)) for p in (RUNTIME,RUNTIME/'DLLs',QT)]
os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = str(QT/'plugins/platforms')
os.environ['QTWEBENGINEPROCESS_PATH'] = str(QT/'QtWebEngineProcess.exe')
os.environ['QTWEBENGINE_RESOURCES_PATH'] = str(QT/'resources')
os.environ['QTWEBENGINE_LOCALES_PATH'] = str(QT/'translations/qtwebengine_locales')
os.environ['QT_SCALE_FACTOR'] = '1.5'

from PySide6.QtCore import QCoreApplication, Qt
QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication, QPushButton
from mf_manager import Window, apply_theme
from portable_manager import PortableManager

sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_portable import isolated_ports, until as server_until

app = QApplication([])
apply_theme(app,'light')


def until(test, seconds=18):
    limit = time.monotonic()+seconds
    while time.monotonic()<limit:
        app.processEvents()
        if test():
            return
        time.sleep(.035)
    raise AssertionError('UI state timed out')


def javascript(page, source):
    answer = []
    page.runJavaScript(source,answer.append)
    until(lambda:bool(answer))
    return answer[0]


def await_js(page, source):
    until(lambda:javascript(page,source))


manager = PortableManager(ROOT)
window = None
with isolated_ports(manager):
    try:
        manager.server_action('start')
        server_until(lambda:manager.server.status()['running'])
        window = Window(manager,startup=False)
        window.show()
        until(lambda:window.future is None)
        window.nav.setCurrentRow(2)
        launch = next(p for p in window.findChildren(QPushButton) if p.text()=='管理员面板')
        launch.click()
        until(lambda:getattr(window,'admin_dialog',None) is not None)
        dialog = window.admin_dialog
        assert dialog.profile.isOffTheRecord()
        assert window.devicePixelRatioF()>=1.49
        page = dialog.page
        await_js(page,"Boolean(document.querySelector('#app')?.style.display === 'grid')")
        expected = {'dashboard','players','stores','fish','hooks','bait','mail','params','audit','release','about'}
        tabs = javascript(page,"Array.from(document.querySelectorAll('.nav button[data-view]'),b=>b.dataset.view).join(',')")
        assert set(tabs.split(','))==expected,tabs
        for tab in sorted(expected):
            javascript(page,f"document.querySelector('.nav button[data-view={tab}]').click(); true")
            await_js(page,f"document.querySelector('#view-{tab}').classList.contains('on')")
            if tab=='release':
                await_js(page,"document.querySelector('#releaseBody').innerText.includes('MODServer 管理员面板')")
        javascript(page,"document.querySelector('.nav button[data-view=params]').click(); true")
        await_js(page,"Boolean(document.querySelector('#tun_bite_probability'))")
        javascript(page,"document.querySelector('#tun_bite_probability').value='0.37'; saveTunable('bite_probability'); true")
        server_until(lambda:manager.parameters()['live'].get('bite_probability')==.37)
        # HTML should have received success and real GoServer should acknowledge reload.
        logfile = manager.server.runtime/'logs/gameserver.log'
        server_until(lambda:'运行参数已刷新' in logfile.read_text(encoding='utf-8',errors='replace'))
        print('PASS all 11 original GoServer tabs, release notes and an original form save through SQLite + GameServer reload',flush=True)
        dialog.resize(820,560)
        dialog.move(70,80)
        restored_size = dialog.size()
        restored_pos = dialog.pos()
        dialog.showMaximized()
        until(dialog.isMaximized)
        dialog.showNormal()
        dialog.showMinimized()
        until(dialog.isMinimized)
        dialog.showNormal()
        dialog.fullscreen.click()
        until(dialog.isFullScreen)
        dialog.fullscreen.click()
        until(lambda:not dialog.isFullScreen())
        assert dialog.size()==restored_size
        if len(sys.argv)>2:
            assert dialog.grab().save(sys.argv[2])
        dialog.close()
        until(lambda:getattr(window,'admin_dialog',None) is None)
        launch.click()
        until(lambda:getattr(window,'admin_dialog',None) is not None)
        restored = window.admin_dialog
        assert restored.size()==restored_size
        assert (restored.pos()-restored_pos).manhattanLength()<=2
        restored.close()
        until(lambda:getattr(window,'admin_dialog',None) is None)
        window.close()
        until(lambda:window.closed_clean)
        print('PASS admin resize, maximize/restore, minimize, fullscreen/windowed and geometry reload')
        print('PASS isolated nonpersistent browser profile closes, 150% DPI, and managed service stops',flush=True)
    finally:
        if window is not None and not window.closed_clean:
            dialog = getattr(window,'admin_dialog',None)
            if dialog:
                dialog.close()
            window.close()
            until(lambda:window.closed_clean)
        if manager.server.child is not None:
            manager.server_action('stop')

