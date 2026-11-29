"""Validate packaged resources and the real MODServer parameter dialog at 150%."""
import ctypes
import os
from pathlib import Path
import sys
import time

root = Path(sys.argv[1]).resolve()
save = Path(sys.argv[2]).resolve()
runtime = root/'runtime'
qt = runtime/'packages/PySide6'
handles = [os.add_dll_directory(str(path)) for path in (runtime,runtime/'DLLs',qt)]
os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = str(qt/'plugins/platforms')
os.environ['QT_SCALE_FACTOR'] = '1.5'

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QPushButton, QTabWidget
from mf_manager import Window, apply_theme
from portable_manager import PortableManager

icon_path = root/'assets/RF4-Official-Manager.ico'
ico = icon_path.read_bytes()
assert ico[:4] == b'\0\0\1\0'
sizes = {ico[6+16*i] or 256 for i in range(int.from_bytes(ico[4:6],'little'))}
assert sizes == {16,20,24,32,40,48,64,128,256}
shell = ctypes.windll.shell32
shell.ExtractIconExW.argtypes = [ctypes.c_wchar_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint]
assert shell.ExtractIconExW(str(root/'RF4-MF-Manager.exe'),-1,None,None,0)>0
assert shell.SetCurrentProcessExplicitAppUserModelID('RF4.MF.Portable')==0
app = QApplication([])
app.setStyle('Fusion')
app.setFont(QFont('Microsoft YaHei UI',10))
icon = QIcon(str(icon_path))
assert not icon.isNull() and not icon.pixmap(48,48).isNull()
app.setWindowIcon(icon)
apply_theme(app,'light')
window = Window(PortableManager(root),startup=False)
window.setWindowIcon(icon)
window.resize(805,565)
window.show()

def until(test):
    deadline = time.monotonic()+8
    while time.monotonic()<deadline:
        app.processEvents()
        if test():
            return
        time.sleep(.02)
    raise AssertionError('UI state not reached')

until(lambda:window.future is None)
assert window.devicePixelRatioF() >= 1.49
window.nav.setCurrentRow(2)
panel = next(b for b in window.findChildren(QPushButton) if b.text()=='启动参数')
panel.click()
until(lambda:hasattr(window,'parameter_dialog') and window.parameter_dialog.isVisible())
dialog = window.parameter_dialog
tabs = dialog.findChild(QTabWidget)
assert [tabs.tabText(i) for i in range(tabs.count())]==['重启生效']
tabs.setCurrentIndex(0)
app.processEvents()
assert window.grab().devicePixelRatio()>=1.49
assert dialog.grab().save(str(save))
dialog.close()
window.close()
until(lambda:window.closed_clean)
print('PASS PE icon group, nine ICO sizes, Qt window icon, 150% DPI parameter controls and clean exit')

