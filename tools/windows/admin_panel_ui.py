"""Host the GoServer's complete existing admin SPA in an isolated Qt profile."""
import json

import psutil
from PySide6.QtCore import QByteArray, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from manager_backend import read_json, write_json


def origin(url):
    return (url.scheme(),url.host(),url.port(80))


class Requests(QWebEngineUrlRequestInterceptor):
    def __init__(self, scope, owner, parent):
        super().__init__(parent)
        self.scope = scope
        self.process = psutil.Process(owner)

    def interceptRequest(self, info):
        url = info.requestUrl()
        if url.scheme() in ('data','blob','about'):
            return
        if origin(url)!=self.scope or not self.process.is_running():
            info.block(True)


class Page(QWebEnginePage):
    def __init__(self, profile, scope, parent):
        super().__init__(profile,parent)
        self.scope = scope
        self.newWindowRequested.connect(self.open_requested)

    def acceptNavigationRequest(self,url,kind,main_frame):
        if origin(url)==self.scope and url.path().startswith('/admin/'):
            return True
        if kind==QWebEnginePage.NavigationType.NavigationTypeLinkClicked and url.scheme() in ('https','http'):
            QDesktopServices.openUrl(url)
        return False

    def open_requested(self,request):
        url = request.requestedUrl()
        if not request.isUserInitiated():
            return
        if origin(url)==self.scope and url.path().startswith('/admin/'):
            request.openIn(self)
        elif url.scheme() in ('https','http'):
            QDesktopServices.openUrl(url)


class AdminDialog(QDialog):
    def __init__(self, parent, connection):
        super().__init__(parent)
        self.setWindowTitle('MODServer 管理员面板')
        self.setWindowIcon(parent.windowIcon())
        self.setWindowFlags(Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint)
        self.resize(1050,705)
        self.geometry_file = parent.backend.settings_path.with_name('admin-window.json')
        self.original_geometry = None
        try:
            self.restoreGeometry(QByteArray.fromBase64(read_json(self.geometry_file)['geometry'].encode('ascii')))
        except (OSError,ValueError,KeyError,TypeError):
            pass
        self.setAttribute(Qt.WA_DeleteOnClose)
        url = QUrl(connection['url'])
        scope = origin(url)
        # No cookies, browser storage, or token are shared with another server or
        # session. Only validated local pages can read the bootstrap token.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        status = QLabel('正在加载 GoServer 管理员面板…')
        status.setContentsMargins(12,8,12,8)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(10,5,10,5)
        toolbar.addWidget(status)
        toolbar.addStretch()
        self.fullscreen = QPushButton('全屏')
        self.fullscreen.clicked.connect(self.toggle_fullscreen)
        toolbar.addWidget(self.fullscreen)
        layout.addLayout(toolbar)
        self.profile = QWebEngineProfile(self)
        self.requests = Requests(scope,connection['owner'],self.profile)
        self.profile.setUrlRequestInterceptor(self.requests)
        self.web = QWebEngineView(self)
        self.page = Page(self.profile,scope,self.web)
        self.web.setPage(self.page)
        layout.addWidget(self.web,1)
        script = QWebEngineScript()
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(False)
        target_origin = f'{url.scheme()}://{url.host()}:{url.port()}'
        script.setSourceCode(
            f'if (location.origin === {json.dumps(target_origin)} && location.pathname.startsWith("/admin/"))'
            f' localStorage.setItem("rf4_admin_token", {json.dumps(connection["token"])});')
        self.page.scripts().insert(script)

        def loaded(ok):
            self.page.scripts().remove(script)
            status.setVisible(not ok)
            status.setText('面板加载失败。请确认当前 MODServer 仍在运行，关闭本窗口后重新打开。')

        self.page.loadFinished.connect(loaded)
        self.web.setUrl(url)

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            if self.original_geometry is not None:
                self.restoreGeometry(self.original_geometry)
            self.original_geometry = None
            self.fullscreen.setText('全屏')
        else:
            self.original_geometry = self.saveGeometry()
            self.showFullScreen()
            self.fullscreen.setText('窗口化')

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape and self.isFullScreen():
            self.toggle_fullscreen()
            return
        super().keyPressEvent(event)

    def closeEvent(self,event):
        geometry = self.original_geometry if self.isFullScreen() else self.saveGeometry()
        try:
            write_json(self.geometry_file,{'geometry':bytes(geometry.toBase64()).decode('ascii')})
        except OSError:
            pass
        # Destroy the web page before the profile it references.
        from shiboken6 import delete
        delete(self.web)
        super().closeEvent(event)

