"""MODServer parameter dialog for the existing PySide6 application."""
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFrame, QScrollArea,
    QTabWidget, QVBoxLayout, QWidget,
)

from mf_manager import button, label, row
from server_parameters import RESTART


def form_control(spec,value):
    if isinstance(spec.default,bool):
        control = QCheckBox('启用')
        control.setChecked(bool(value))
        return control,control.isChecked
    if spec.choices:
        control = QComboBox()
        control.addItems(spec.choices)
        control.setCurrentText(value)
        return control,control.currentText
    control = QDoubleSpinBox()
    control.setDecimals(4)
    control.setRange(*spec.limits)
    control.setSingleStep(.01)
    control.setValue(float(value))
    return control,control.value


class ParameterDialog(QDialog):
    def __init__(self, window, values):
        super().__init__(window)
        self.window = window
        self.backend = window.backend
        self.setWindowTitle('MODServer 启动参数')
        self.resize(690,565)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        self.actions = []
        self.feedback = label('',wrap=True)
        layout.addWidget(self.feedback)
        close = button('关闭',self.accept)
        layout.addLayout(row(close))
        self.restart(tabs,values)

    def section(self,tabs,title,intro):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        panel = QWidget(objectName='surface')
        scroll.setWidget(panel)
        tabs.addTab(scroll,title)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14,14,14,14)
        layout.addWidget(label(intro,'muted',True))
        return layout

    def restart(self,tabs,values):
        page = self.section(tabs,'重启生效','保存到隔离运行目录。保存后停止并重新启动 MODServer。')
        get = {}
        for key,spec in RESTART.items():
            page.addWidget(label(spec.label,'heading'))
            active = values['active'].get(key)
            text = f'{key} · 默认 {shown(spec.default)}'
            if active is not None:
                text += f' · 当前运行值 {shown(active)}'
            page.addWidget(label(f'{text}。{spec.description}','muted',True))
            control,get[key] = form_control(spec,values['startup'][key])
            page.addLayout(row(control))
        save = button('保存重启参数',lambda:self.perform(
            '保存重启参数',self.backend.save_server_parameters,{k:read() for k,read in get.items()},
            message='已保存。现有服务仍用原参数，重启 MODServer 后生效。'),True)
        self.actions.append(save)
        page.addLayout(row(save))
        page.addStretch()

    def perform(self,title,method,*args,message):
        for button_ in self.actions:
            button_.setEnabled(False)
        self.feedback.setText('正在提交…')
        def finished(_,error):
            if not self.isVisible():
                return
            for button_ in self.actions:
                button_.setEnabled(True)
            self.feedback.setText(error or message)
        self.window.submit(title,method,*args,after=finished)


def shown(value):
    if isinstance(value,bool):
        return '开启' if value else '关闭'
    return str(value)

