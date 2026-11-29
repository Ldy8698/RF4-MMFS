"""PySide6 desktop manager. MF operations run in a serialized background queue."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog,
    QFormLayout, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from manager_backend import Manager


PALETTES = {
    'light': dict(bg='#F2F5F9', card='#FFFFFF', border='#CBD6E2', text='#172538',
                  muted='#475B71', accent='#345879', tint='#E5EDF6', button='#345879',
                  button_text='#FFFFFF', hover='#DCE8F4', good='#206454', error='#9B3443'),
    'dark': dict(bg='#111A26', card='#1A2737', border='#394E65', text='#E6EDF5',
                 muted='#A9BACD', accent='#AFCDEB', tint='#263C52', button='#AFCDEB',
                 button_text='#142235', hover='#304966', good='#90D2BB', error='#FFADB5'),
}

PAGES = ('概览','拓展模块','MODServer','运行记录','设置')


def nav_icon(index, color, scale):
    image = QPixmap(round(20*scale),round(20*scale))
    image.setDevicePixelRatio(scale)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(color),1.45,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        rect = lambda x,y,w,h: painter.drawRoundedRect(QRectF(x,y,w,h),1.5,1.5)
        if index==0:
            rect(2,3,16,11)
            painter.drawLine(7,17,13,17)
            painter.drawLine(10,14,10,17)
        elif index==1:
            for x,y in ((3,3),(11,3),(3,11),(11,11)):
                rect(x,y,6,6)
        elif index==2:
            for y in (3,11):
                rect(2,y,16,6)
                painter.drawPoint(5,y+3)
                painter.drawLine(9,y+3,15,y+3)
        elif index==3:
            rect(4,2,12,16)
            for y in (6,10,14):
                painter.drawLine(7,y,13,y)
        else:
            for y,x in ((5,7),(10,13),(15,8)):
                painter.drawLine(3,y,x-2,y)
                painter.drawLine(x+2,y,17,y)
                painter.drawEllipse(QRectF(x-2,y-2,4,4))
    return QIcon(image)


def apply_theme(app, name):
    c = PALETTES.get(name, PALETTES['light'])
    palette = QPalette()
    for role, color in ((QPalette.Window,c['bg']), (QPalette.WindowText,c['text']),
                        (QPalette.Base,c['card']), (QPalette.AlternateBase,c['bg']),
                        (QPalette.Text,c['text']), (QPalette.Button,c['card']),
                        (QPalette.ButtonText,c['text']), (QPalette.Highlight,c['button']),
                        (QPalette.HighlightedText,c['button_text']),
                        (QPalette.PlaceholderText,c['muted']), (QPalette.ToolTipBase,c['card']),
                        (QPalette.ToolTipText,c['text'])):
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.Disabled,QPalette.Text,QColor(c['muted']))
    app.setPalette(palette)
    app.setStyleSheet('''
        QWidget { color:%(text)s; }
        QMainWindow, QWidget#surface, QScrollArea, QDialog { background:%(bg)s; }
        QFrame[card="true"], QFrame#sidebar { background:%(card)s; border:1px solid %(border)s; border-radius:10px; }
        QLabel { border:0; background:transparent; }
        QLabel[variant="title"] { font-size:22pt; font-weight:700; }
        QLabel[variant="heading"] { font-size:12pt; font-weight:650; }
        QLabel[variant="muted"] { color:%(muted)s; }
        QLabel[variant="good"] { color:%(good)s; font-weight:650; }
        QLabel[variant="error"] { color:%(error)s; }
        QPushButton, QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTableWidget {
            background:%(card)s; border:1px solid %(border)s; border-radius:6px; padding:6px;
        }
        QPushButton { padding:7px 12px; min-height:17px; }
        QPushButton:hover, QListWidget::item:hover { background:%(hover)s; }
        QPushButton:focus, QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border:1px solid %(accent)s; }
        QPushButton[primary="true"] { background:%(button)s; color:%(button_text)s; border-color:%(button)s; font-weight:650; }
        QPushButton[primary="true"]:hover { border:1px solid %(text)s; }
        QPushButton:disabled { background:%(bg)s; color:%(muted)s; border-color:%(border)s; font-weight:400; }
        QListWidget { background:transparent; border:0; outline:0; }
        QListWidget::item { padding:10px 8px; border-radius:6px; margin:2px 0; }
        QListWidget::item:selected { background:%(tint)s; color:%(accent)s; font-weight:650; }
        QHeaderView::section { background:%(tint)s; color:%(text)s; padding:5px; border:0; }
    ''' % c)


def label(text='', kind=None, wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    if kind:
        widget.setProperty('variant',kind)
    widget.setWordWrap(wrap)
    return widget


def variant(widget, kind):
    widget.setProperty('variant',kind)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def button(text, action, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setProperty('primary',True)
    widget.clicked.connect(action)
    return widget


def box(title):
    card = QFrame()
    card.setProperty('card',True)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16,14,16,14)
    layout.setSpacing(8)
    layout.addWidget(label(title,'heading'))
    return card,layout


def row(*children):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for widget in children:
        layout.addWidget(widget)
    layout.addStretch()
    return layout


def open_selection(parent, text, path, patterns):
    return QFileDialog.getOpenFileName(parent,text,path,patterns)[0]


class Window(QMainWindow):
    def __init__(self, backend, startup=True):
        super().__init__()
        self.backend = backend
        self.portable = getattr(backend,'portable',False)
        self.run_startup_actions = startup
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='mf-manager')
        self.future = None
        self.followup = None
        self.pending = None
        self.operation = ''
        self.closing = False
        self.closed_clean = False
        self.next_server = 0
        self.next_poll = 0
        self.status = backend.snapshot()
        self.module_signature = None
        self.log_signature = None
        self.log_records = []
        self.visible_rows = []
        self.log_sequence = 0
        self.last_page = 0
        self.setWindowTitle('RF4 MF 管理器')
        self.resize(1130,760)
        self.setMinimumSize(805,565)
        surface = QWidget(objectName='surface')
        base = QHBoxLayout(surface)
        base.setContentsMargins(16,16,16,16)
        base.setSpacing(16)
        sidebar = QFrame(objectName='sidebar')
        sidebar.setFixedWidth(165)
        menu = QVBoxLayout(sidebar)
        menu.setContentsMargins(12,16,12,12)
        menu.addWidget(label('RF4 MF','heading'))
        menu.addSpacing(10)
        self.nav = QListWidget()
        self.nav.setIconSize(QSize(20,20))
        for name in PAGES:
            self.nav.addItem(QListWidgetItem(name))
        self.refresh_icons()
        menu.addWidget(self.nav,1)
        self.indicator = label('MF 未连接','muted',True)
        menu.addWidget(self.indicator)
        base.addWidget(sidebar)
        main = QVBoxLayout()
        self.pages = QStackedWidget()
        self.fade = QGraphicsOpacityEffect(self.pages)
        self.fade.setOpacity(1)
        self.pages.setGraphicsEffect(self.fade)
        self.page_motion = QPropertyAnimation(self.fade,b'opacity',self)
        self.page_motion.setDuration(115)
        self.page_motion.setStartValue(.92)
        self.page_motion.setEndValue(1.0)
        self.page_motion.setEasingCurve(QEasingCurve.OutCubic)
        main.addWidget(self.pages,1)
        self.notice = label('', 'muted', True)
        self.notice.setMinimumHeight(21)
        self.notice.setTextInteractionFlags(Qt.TextSelectableByMouse)
        main.addWidget(self.notice)
        base.addLayout(main,1)
        self.setCentralWidget(surface)
        self.overview()
        self.modules_page()
        self.server_page()
        self.logs_page()
        self.settings_page()
        self.nav.currentRowChanged.connect(self.navigate)
        self.nav.setCurrentRow(0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(180)
        self.submit('初始化管理器',self.initialize, quiet=True)

    def page(self, title, subtitle):
        body = QWidget(objectName='surface')
        layout = QVBoxLayout(body)
        layout.setContentsMargins(4,3,8,8)
        layout.setSpacing(14)
        layout.addWidget(label(title,'title'))
        layout.addWidget(label(subtitle,'muted',True))
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        self.pages.addWidget(scroll)
        return layout

    def overview(self):
        page = self.page('概览','查看本机游戏、MF 会话和 MODServer 的运行状态。')
        cards = QHBoxLayout()
        cards.setSpacing(12)
        for title, attr in (('RF4','game_state'),('MF 会话','mf_state'),('MODServer','overall_server')):
            card, layout = box(title)
            state = label('正在读取','muted',True)
            setattr(self,attr,state)
            layout.addWidget(state)
            cards.addWidget(card,1)
        page.addLayout(cards)
        card,layout = box('连接 RF4')
        self.game = QComboBox()
        self.game.setPlaceholderText('暂无可连接的 RF4 进程')
        self.game.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.game.currentIndexChanged.connect(self.update_enabled)
        layout.addWidget(self.game)
        self.connect_btn = button('连接 MF', self.connect_game,True)
        self.disconnect_btn = button('断开 MF', lambda: self.submit('断开 MF',self.backend.disconnect))
        controls = [self.connect_btn,self.disconnect_btn,
                    button('刷新游戏',lambda:self.submit('刷新游戏',self.backend.refresh))]
        if self.portable:
            controls.append(button('选择 RF4', self.choose_portable_game))
        layout.addLayout(row(*controls))
        page.addWidget(card)
        card,layout = box('快速操作')
        self.quick_start = button('启动 MODServer', lambda:self.server_action('start'))
        self.quick_stop = button('停止 MODServer', lambda:self.server_action('stop'))
        layout.addLayout(row(self.quick_start,self.quick_stop,button('查看模块',lambda:self.nav.setCurrentRow(1))))
        page.addWidget(card)
        page.addStretch()

    def modules_page(self):
        page = self.page('拓展模块','管理 MF 模块、配置和模块工具。')
        page.addLayout(row(button('导入 ZIP',self.import_zip,True),button('导入目录',self.import_folder),
                           button('扫描模块',lambda:self.submit('扫描模块',self.backend.scan)),
                           button('打开模块目录',lambda:self.submit('打开模块目录',self.backend.open_dir,'modules'))))
        self.module_cards = QVBoxLayout()
        self.module_cards.setSpacing(12)
        page.addLayout(self.module_cards)
        page.addStretch()

    def server_page(self):
        page = self.page('MODServer','管理已核对归属的本机实例及其游戏服务。')
        card,layout = box('游戏服务')
        self.server_state = label('正在读取','muted',True)
        self.server_procs = label('', 'muted',True)
        self.server_error = label('', 'error',True)
        self.server_error.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for item in (self.server_state,self.server_procs,self.server_error):
            layout.addWidget(item)
        self.server_start = button('启动服务',lambda:self.server_action('start'),True)
        self.server_stop = button('停止服务',lambda:self.server_action('stop'))
        actions = [self.server_start,self.server_stop,
                   button('刷新状态',lambda:self.submit('刷新服务端',self.backend.poll,True)),
                   button('服务器设置',lambda:self.nav.setCurrentRow(4))]
        if hasattr(self.backend,'admin_panel'):
            actions.append(button('管理员面板',self.open_admin_panel,True))
        if hasattr(self.backend,'startup_parameters'):
            actions.append(button('启动参数',self.open_server_parameters))
        layout.addLayout(row(*actions))
        page.addWidget(card)
        card,layout = box('数据库及耐久同步')
        self.db = label('',wrap=True)
        self.sync = label('',wrap=True)
        self.runtime = label('', 'muted',True)
        self.runtime.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for item in (self.db,self.sync,self.runtime):
            layout.addWidget(item)
        layout.addWidget(label('同步状态来自服务端账本，包含待提交与待发送的批次。','muted',True))
        page.addWidget(card)
        page.addStretch()

    def open_admin_panel(self):
        from admin_panel_ui import AdminDialog
        opened = getattr(self,'admin_dialog',None)
        if opened is not None:
            opened.raise_()
            opened.activateWindow()
            return

        def show(connection,error):
            if not error:
                dialog = AdminDialog(self,connection)
                self.admin_dialog = dialog
                dialog.destroyed.connect(lambda:self.__dict__.pop('admin_dialog',None))
                dialog.show()

        self.submit('连接 GoServer 管理员面板',self.backend.admin_panel,after=show)

    def open_server_parameters(self):
        from server_parameters_ui import ParameterDialog

        def show(values,error):
            if not error:
                if not hasattr(self,'parameter_dialog') or not self.parameter_dialog.isVisible():
                    self.parameter_dialog = ParameterDialog(self,values)
                    self.parameter_dialog.open()

        self.submit('读取 MODServer 启动参数',self.backend.startup_parameters,after=show)

    def logs_page(self):
        page = self.page('运行记录','查看 MF、模块及 MODServer 事件。')
        self.filter_text = QLineEdit()
        self.filter_text.setPlaceholderText('搜索日志及详情')
        self.filter_text.textChanged.connect(self.render_logs)
        self.level = QComboBox()
        self.level.addItems(['全部级别','INFO','WARN','ERROR'])
        self.level.currentIndexChanged.connect(self.render_logs)
        self.source = QComboBox()
        self.source.addItem('全部来源')
        self.source.currentIndexChanged.connect(self.render_logs)
        page.addLayout(row(self.level,self.source,self.filter_text,button('导出筛选结果',self.export_logs)))
        self.table = QTableWidget(0,4)
        self.table.setHorizontalHeaderLabels(['时间','级别','来源','事件'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        for col in range(3):
            self.table.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        self.table.setMinimumHeight(200)
        self.table.itemSelectionChanged.connect(self.show_log)
        page.addWidget(self.table,1)
        self.log_detail = QPlainTextEdit()
        self.log_detail.setReadOnly(True)
        self.log_detail.setPlaceholderText('选择一条记录查看详情')
        self.log_detail.setMinimumHeight(110)
        page.addWidget(self.log_detail)

    def settings_page(self):
        page = self.page('设置','管理本机路径、显示主题及启动行为。')
        card,layout = box('本机路径')
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.fields = {}
        for key,title,directory,pattern in (
                ('game','RF4 程序',False,'游戏程序 (rf4_x64.exe)'),
                ('server','MODServer 路径',False,'Launcher (*.exe)' if self.portable else 'PowerShell (*.ps1)'),
                ('upstream','上游配置',False,'YAML (*.yaml *.yml)'),
                ('runtime','隔离运行目录',True,''),
                ('data','模块数据目录',True,'')):
            field = QLineEdit(self.status['settings'][key])
            field.setPlaceholderText('使用 MF 默认 data 目录' if key=='data' else '请选择路径')
            self.fields[key] = field
            field_row = QHBoxLayout()
            field_row.addWidget(field,1)
            field_row.addWidget(button('浏览',lambda f=field,d=directory,p=pattern:self.pick(f,d,p)))
            form.addRow(title,field_row)
        self.port = QSpinBox()
        self.port.setRange(1024,65535)
        self.port.setValue(int(self.status['settings']['panel_port']))
        self.port.setToolTip('原 MODServer 启动脚本使用 9500。自定义端口可连接已运行的已知实例。')
        form.addRow('控制中心端口', self.port)
        layout.addLayout(form)
        layout.addLayout(row(button('打开模块数据目录',lambda:self.submit('打开数据目录',self.backend.open_dir,'data'))))
        page.addWidget(card)
        card,layout = box('外观与启动')
        self.theme = QComboBox()
        self.theme.addItem('浅色','light')
        self.theme.addItem('深色','dark')
        self.theme.setCurrentIndex(1 if self.status['settings']['theme']=='dark' else 0)
        self.theme.currentIndexChanged.connect(self.change_theme)
        layout.addLayout(row(label('主题'),self.theme))
        self.auto_connect = QCheckBox('管理器启动时，连接唯一且路径匹配的已启动 RF4')
        self.auto_server = QCheckBox('管理器启动时，启动已配置的 MODServer')
        self.auto_connect.setChecked(self.status['settings']['connect'])
        self.auto_server.setChecked(self.status['settings']['server_start'])
        layout.addWidget(self.auto_connect)
        layout.addWidget(self.auto_server)
        page.addWidget(card)
        controls = [button('保存设置',self.save_settings,True)]
        if self.portable:
            controls.append(button('迁移玩家数据库', self.import_database))
        page.addLayout(row(*controls))
        page.addStretch()

    def initialize(self):
        self.backend.scan()
        self.backend.poll(True)
        if self.run_startup_actions and self.backend.settings['server_start'] and not self.backend.server_status.get('running'):
            try:
                self.backend.server_action('start')
            except Exception as exc:
                self.backend.note('ERROR','MODServer','自动启动失败',str(exc))
        if self.run_startup_actions and self.backend.settings['connect'] and self.backend.settings['game'] and len(self.backend.processes)==1:
            try:
                self.backend.connect(self.backend.processes[0][0])
            except Exception as exc:
                self.backend.note('ERROR','MF','自动连接失败',str(exc))

    def refresh_icons(self):
        color = QApplication.palette().color(QPalette.WindowText).name()
        for index in range(self.nav.count()):
            self.nav.item(index).setIcon(nav_icon(index,color,self.devicePixelRatioF()))

    def change_theme(self):
        apply_theme(QApplication.instance(),self.theme.currentData())
        self.refresh_icons()

    def navigate(self,index):
        self.pages.setCurrentIndex(index)
        if self.isVisible():
            self.page_motion.stop()
            self.page_motion.start()
        self.last_page = index
        if index==3:
            self.render_logs()

    def pick(self, field, directory, pattern):
        start = field.text()
        selected = (QFileDialog.getExistingDirectory(self,'选择目录',start) if directory
                    else open_selection(self,'选择文件',start,pattern))
        if selected:
            field.setText(selected)

    def submit(self, title, action, *args, after=None, quiet=False):
        if self.closing and title!='关闭管理器':
            return
        if self.future is not None:
            if not quiet and self.operation=='后台刷新' and self.pending is None:
                self.pending = (title,action,args,after)
                self.feedback(f'{title} · 等待本次刷新结束')
            elif not quiet:
                self.feedback('当前操作尚未结束，请稍候。')
            return
        self.operation = title
        self.followup = after
        if not quiet:
            self.feedback(f'{title}…')
        cursor = self.log_sequence
        def work():
            value = problem = None
            try:
                value = action(*args)
            except Exception as exc:
                problem = str(exc) or type(exc).__name__
                source = args[0] if args and isinstance(args[0],str) and args[0] in self.backend.registry else '管理器'
                self.backend.note('ERROR',source,title,problem)
            return self.backend.snapshot(), [r for r in self.backend.logs if r['seq']>cursor], value, problem
        self.future = self.executor.submit(work)
        self.update_enabled()

    def tick(self):
        if self.future is not None and self.future.done():
            future,self.future = self.future,None
            title,after = self.operation,self.followup
            self.operation,self.followup = '',None
            try:
                self.status,events,value,problem = future.result()
            except Exception as exc:
                events,value,problem = [],None,str(exc)
            if events:
                self.log_records = (self.log_records+events)[-2500:]
                self.log_sequence = events[-1]['seq']
            self.repaint_status()
            if problem:
                self.feedback(f'{title} · {problem}', True)
            elif title not in ('后台刷新','初始化管理器','读取配置'):
                self.feedback(f'{title} · 已完成')
            if after:
                after(value,problem)
            if self.closing and not self.closed_clean and self.future is None:
                self.finish_close()
                return
        if self.future is None and not self.closing:
            if self.pending:
                title,action,args,after = self.pending
                self.pending = None
                self.submit(title,action,*args,after=after)
                return
            now = time.monotonic()
            if now >= self.next_poll:
                self.next_poll = now + .45
                servers = now >= self.next_server
                if servers:
                    self.next_server = now + 2
                self.submit('后台刷新',self.backend.poll,servers,quiet=True)

    def feedback(self,text,error=False):
        self.notice.setText(text)
        variant(self.notice,'error' if error else 'muted')

    def repaint_status(self):
        processes = self.status.get('processes',[])
        entries = [(f'RF4 · PID {pid}'+(' · 路径不可读' if not path else ''),pid) for pid,path in processes]
        if entries != [(self.game.itemText(i),self.game.itemData(i)) for i in range(self.game.count())]:
            prior = self.game.currentData()
            self.game.blockSignals(True)
            self.game.clear()
            for text,pid in entries:
                self.game.addItem(text,pid)
            index = self.game.findData(prior)
            if index>=0:
                self.game.setCurrentIndex(index)
            self.game.blockSignals(False)
        self.game_state.setText(f'发现 {len(processes)} 个游戏进程' if processes else '未发现游戏进程')
        pid = self.status.get('pid')
        self.mf_state.setText(f'已连接 · PID {pid}' if pid else '未连接')
        self.indicator.setText(self.mf_state.text())
        variant(self.indicator,'good' if pid else 'muted')
        server = self.status.get('server',{})
        self.overall_server.setText(server.get('state','等待状态'))
        self.server_state.setText(server.get('state','等待状态'))
        self.server_error.setText(server.get('error',''))
        self.server_error.setVisible(bool(server.get('error')))
        self.server_procs.setText('  ·  '.join(f"{p['name']} {p['state']}"+(f" (PID {p['pid']})" if p.get('pid') else '')
                                             for p in server.get('processes',[])))
        self.db.setText(server.get('database','未知'))
        self.sync.setText(server.get('sync','未知'))
        self.runtime.setText(self.status['settings'].get('runtime') or '尚未设置隔离运行目录')
        if self.portable and not self.fields['game'].text() and self.status['settings'].get('game'):
            self.fields['game'].setText(self.status['settings']['game'])
        self.render_modules()
        self.update_enabled()
        if self.last_page==3:
            self.render_logs()

    def update_enabled(self):
        if not hasattr(self,'quick_start'):
            return
        busy = self.future is not None and self.operation!='后台刷新'
        active = bool(self.status.get('pid'))
        self.connect_btn.setEnabled(not busy and not active and self.game.currentData() is not None)
        self.disconnect_btn.setEnabled(not busy and active)
        server = self.status.get('server',{})
        for pair, key in (((self.quick_start,self.server_start),'can_start'),((self.quick_stop,self.server_stop),'can_stop')):
            for control in pair:
                control.setEnabled(not busy and server.get(key,False))

    def render_modules(self):
        signature = (self.status['modules'],self.status['errors'],self.status.get('pid'))
        if self.module_signature==signature:
            return
        self.module_signature = signature
        while self.module_cards.count():
            self.module_cards.takeAt(0).widget().deleteLater()
        for error in self.status['errors']:
            card,layout = box('模块发现失败')
            layout.addWidget(label(error,'error',True))
            self.module_cards.addWidget(card)
        for info in self.status['modules']:
            key = info['id']
            card,layout = box(str(info['name']))
            layout.addWidget(label(f"{key} · 版本 {info['version']} · MF 清单 v{info['schema']} · 启用时校验运行环境",'muted',True))
            layout.addWidget(label('运行中' if info['running'] else '已停用','good' if info['running'] else 'muted'))
            if info['error']:
                error = label(info['error'],'error',True)
                error.setTextInteractionFlags(Qt.TextSelectableByMouse)
                layout.addWidget(error)
            toggle = button('停用' if info['running'] else '启用',lambda _,k=key,r=info['running']:
                            self.submit('停用模块' if r else '启用模块',self.backend.disable if r else self.backend.enable,k),
                            not info['running'])
            toggle.setEnabled(bool(self.status.get('pid')))
            remove = button('卸载',lambda _,k=key:self.uninstall(k))
            remove.setEnabled(not info['running'])
            layout.addLayout(row(toggle,button('配置',lambda _,k=key:self.configure_module(k)),remove))
            if info['running'] and info['tools']:
                layout.addLayout(row(*(button(str(name),lambda _,k=key,t=tool:self.submit('打开工具',self.backend.tool,k,t))
                                       for tool,name in info['tools'].items())))
            self.module_cards.addWidget(card)
        if not self.module_cards.count():
            card,layout = box('未发现模块')
            layout.addWidget(label('导入模块 ZIP 或目录，或者扫描已有模块。','muted',True))
            self.module_cards.addWidget(card)

    def choose_portable_game(self):
        path = open_selection(self,'选择离线 RF4 程序',self.fields['game'].text(),'游戏程序 (rf4_x64.exe)')
        if path:
            self.submit('保存 RF4 路径',self.backend.choose_game,path,
                        after=lambda _,error: None if error else self.fields['game'].setText(path))

    def import_database(self):
        path = open_selection(self,'选择原 MODServer 玩家数据库','','SQLite (*.sqlite3 *.db *.sqlite)')
        if path:
            self.submit('迁移玩家数据库',self.backend.import_database,path)

    def connect_game(self):
        if self.game.currentData() is not None:
            self.submit('连接 MF',self.backend.connect,self.game.currentData())

    def configure_module(self,key):
        def show(value,error):
            if error:
                return
            dialog = QDialog(self)
            dialog.setWindowTitle(f'模块配置 · {key}')
            dialog.resize(640,450)
            layout = QVBoxLayout(dialog)
            editor = QPlainTextEdit(json.dumps(value,ensure_ascii=False,indent=2))
            layout.addWidget(editor,1)
            auto = QCheckBox('MF 连接后自动加载')
            auto.setChecked(value.get('autostart') is True)
            layout.addWidget(auto)
            msg = label('', 'error',True)
            layout.addWidget(msg)
            def choose():
                directory = QFileDialog.getExistingDirectory(dialog,'选择 MODServer 隔离运行目录')
                if directory:
                    try:
                        data = json.loads(editor.toPlainText())
                        data['server_runtime'] = directory
                        editor.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
                    except (ValueError,TypeError) as exc:
                        msg.setText(str(exc))
            def save():
                try:
                    data = json.loads(editor.toPlainText())
                    if not isinstance(data,dict):
                        raise ValueError('配置须为 JSON 对象')
                    data['autostart'] = auto.isChecked()
                except ValueError as exc:
                    msg.setText(str(exc))
                    return
                dialog.accept()
                self.submit('保存模块配置',self.backend.configure,key,data)
            controls = [button('保存',save,True),button('取消',dialog.reject)]
            if 'server_runtime' in value:
                controls.insert(0,button('选择隔离运行目录',choose))
            layout.addLayout(row(*controls))
            dialog.exec()
        self.submit('读取配置',self.backend.module_config,key,after=show)

    def import_zip(self):
        path = open_selection(self,'导入模块 ZIP','','模块归档 (*.zip)')
        if path:
            self.submit('导入模块',self.backend.install,path)

    def import_folder(self):
        path = QFileDialog.getExistingDirectory(self,'导入模块目录')
        if path:
            self.submit('导入模块',self.backend.install,path)

    def uninstall(self,key):
        if QMessageBox.question(self,'卸载模块',f'卸载 {key}？模块将移入可恢复目录，配置及日志会保留。')==QMessageBox.Yes:
            self.submit('卸载模块',self.backend.uninstall,key)

    def server_action(self,command):
        if command=='stop' and QMessageBox.question(self,'停止 MODServer',
                '停止当前隔离实例的游戏服务会断开玩家连接。确定继续？')!=QMessageBox.Yes:
            return
        self.submit('启动 MODServer' if command=='start' else '停止 MODServer',self.backend.server_action,command)

    def render_logs(self,*_):
        if not hasattr(self,'table'):
            return
        sources = ['全部来源']+sorted({r['source'] for r in self.log_records})
        prior = self.source.currentText()
        if sources != [self.source.itemText(i) for i in range(self.source.count())]:
            self.source.blockSignals(True)
            self.source.clear()
            self.source.addItems(sources)
            self.source.setCurrentIndex(max(0,self.source.findText(prior)))
            self.source.blockSignals(False)
        term = self.filter_text.text().strip().casefold()
        severity, origin = self.level.currentText(),self.source.currentText()
        signature = (self.log_sequence,term,severity,origin)
        if signature == self.log_signature:
            return
        self.log_signature = signature
        selected = self.table.currentRow()
        selected_seq = self.visible_rows[selected]['seq'] if 0<=selected<len(self.visible_rows) else None
        self.visible_rows = [r for r in reversed(self.log_records)
                             if (severity=='全部级别' or severity==r['level'])
                             and (origin=='全部来源' or origin==r['source'])
                             and (not term or term in json.dumps(r,ensure_ascii=False).casefold())]
        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(len(self.visible_rows))
        restore = -1
        for i,record in enumerate(self.visible_rows):
            for j,key in enumerate(('time','level','source','message')):
                self.table.setItem(i,j,QTableWidgetItem(str(record.get(key,''))))
            if record['seq']==selected_seq:
                restore = i
        if restore>=0:
            self.table.selectRow(restore)
        else:
            self.table.clearSelection()
            self.table.setCurrentCell(-1,-1)
        self.table.blockSignals(False)
        self.table.setUpdatesEnabled(True)
        self.show_log()

    def show_log(self):
        index = self.table.currentRow()
        self.log_detail.setPlainText(json.dumps(self.visible_rows[index],ensure_ascii=False,indent=2)
                                     if 0<=index<len(self.visible_rows) else '')

    def export_logs(self):
        path,_ = QFileDialog.getSaveFileName(self,'导出筛选结果','mf-events.jsonl','JSON Lines (*.jsonl)')
        if path:
            try:
                with Path(path).open('w',encoding='utf-8') as stream:
                    for record in reversed(self.visible_rows):
                        stream.write(json.dumps(record,ensure_ascii=False)+'\n')
                self.feedback(f'已导出 {len(self.visible_rows)} 条记录')
            except OSError as exc:
                self.feedback(str(exc),True)

    def save_settings(self):
        values = {k:v.text().strip() for k,v in self.fields.items()}
        values.update(theme=self.theme.currentData(),panel_port=self.port.value(),
                      connect=self.auto_connect.isChecked(),server_start=self.auto_server.isChecked())
        self.submit('保存设置',self.backend.save_settings,values)

    def finish_close(self):
        admin = getattr(self,'admin_dialog',None)
        if admin is not None:
            admin.close()
        def done(_, problem):
            if problem:
                self.closing = False
                QMessageBox.critical(self,'MF 清理未确认',problem)
                return
            self.closed_clean = True
            self.close()
        self.submit('关闭管理器',getattr(self.backend,'close',self.backend.disconnect),after=done)

    def closeEvent(self,event):
        if self.closed_clean:
            self.timer.stop()
            self.executor.shutdown(wait=False)
            event.accept()
            return
        event.ignore()
        if not self.closing:
            self.closing = True
            self.pending = None
            if self.future is None:
                self.finish_close()


def main(manager=None, icon=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke',action='store_true')
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setStyle('Fusion')
    app.setFont(QFont('Microsoft YaHei UI',10))
    manager = manager if manager is not None else Manager()
    apply_theme(app,manager.settings['theme'])
    window = Window(manager, startup=not args.smoke)
    if icon is not None:
        from PySide6.QtGui import QIcon
        window_icon = QIcon(str(icon))
        app.setWindowIcon(window_icon)
        window.setWindowIcon(window_icon)
    window.show()
    if args.smoke:
        QTimer.singleShot(1000,window.close)
    return app.exec()


if __name__=='__main__':
    sys.exit(main())

