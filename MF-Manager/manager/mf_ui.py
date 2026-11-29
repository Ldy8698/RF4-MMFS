"""Windows control panel for the shared MF host."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import queue
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from mf_host import ROOT, FrameworkHost, discover, import_module, read_data, save_data


def process_image(pid):
    from ctypes import wintypes as w
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=(w.DWORD,w.BOOL,w.DWORD)
    kernel.OpenProcess.restype=w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes=(w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD))
    kernel.CloseHandle.argtypes=(w.HANDLE,)
    handle=kernel.OpenProcess(0x1000,False,pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        value=ctypes.create_unicode_buffer(32768)
        length=w.DWORD(len(value))
        if not kernel.QueryFullProcessImageNameW(handle,0,value,ctypes.byref(length)):
            raise ctypes.WinError(ctypes.get_last_error())
        return value.value
    finally:
        kernel.CloseHandle(handle)


class Panel:
    def __init__(self, root):
        self.root = root
        self.host = FrameworkHost()
        self.registry, self.processes = {}, {}
        root.title('RF4 MF 模组管理')
        root.geometry('880x620')
        bar = ttk.Frame(root,padding=12)
        bar.pack(fill='x')
        self.process = tk.StringVar()
        self.picker = ttk.Combobox(bar,state='readonly',textvariable=self.process,width=38)
        self.picker.pack(side='left',padx=(0,8))
        ttk.Button(bar,text='刷新游戏',command=lambda:self.run(self.refresh_game)).pack(side='left')
        ttk.Button(bar,text='连接 MF',command=lambda:self.run(self.connect)).pack(side='left',padx=5)
        ttk.Button(bar,text='断开 MF',command=lambda:self.run(self.disconnect)).pack(side='left')
        self.summary = tk.StringVar(value='MF 未连接')
        ttk.Label(bar,textvariable=self.summary).pack(side='right')
        self.tree = ttk.Treeview(root,columns=('version','state'),show='tree headings',height=8,selectmode='browse')
        self.tree.heading('#0',text='模块')
        self.tree.heading('version',text='版本')
        self.tree.heading('state',text='状态')
        self.tree.pack(fill='x',padx=12)
        actions = ttk.Frame(root,padding=12)
        actions.pack(fill='x')
        for label,operation in (('扫描模块',self.scan),('启用',self.enable),('停用',self.disable),
                                ('配置',self.configure),('模块工具',self.tools),('打开模块目录',self.open_modules)):
            ttk.Button(actions,text=label,command=lambda op=operation:self.run(op)).pack(side='left',padx=(0,6))
        self.log = tk.Text(root,state='disabled',wrap='word',font=('Consolas',10))
        self.log.pack(fill='both',expand=True,padx=12,pady=(0,12))
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.scan()
        self.run(self.refresh_game)
        root.after(150,self.poll)

    def note(self, text):
        self.log.configure(state='normal')
        self.log.insert('end',str(text)+'\n')
        if int(self.log.index('end-1c').split('.')[0])>350:
            self.log.delete('1.0','2.0')
        self.log.see('end')
        self.log.configure(state='disabled')

    def run(self, action):
        try:
            action()
        except Exception as error:
            self.note(error)
            messagebox.showerror('MF',str(error),parent=self.root)

    def scan(self):
        self.registry,errors=discover(ROOT/'modules')
        for error in errors:
            self.note(error)
        self.repaint()

    def repaint(self):
        prior=self.tree.selection()
        for row in self.tree.get_children():
            self.tree.delete(row)
        for key,manifest in self.registry.items():
            self.tree.insert('','end',iid=key,text=manifest.get('name',key),
                             values=(manifest.get('version',''), '运行中' if key in self.host.modules else '已识别'))
        if prior and self.tree.exists(prior[0]):
            self.tree.selection_set(prior[0])

    def selected(self):
        selection=self.tree.selection()
        if not selection:
            raise RuntimeError('请先选择模块')
        return selection[0]

    def refresh_game(self):
        import frida
        self.processes={}
        for proc in frida.get_local_device().enumerate_processes(scope='full'):
            if proc.name.casefold()=='rf4_x64.exe':
                self.processes[f'{proc.name}  PID {proc.pid}']=proc
        self.picker['values']=tuple(self.processes)
        if self.process.get() not in self.processes:
            self.process.set(next(iter(self.processes),''))
        if not self.processes:
            self.note('未发现 RF4。可先扫描模块和保存配置。')

    def connect(self):
        selected=self.processes.get(self.process.get())
        if selected is None:
            raise RuntimeError('请手动启动离线 RF4 并刷新游戏列表')
        exe=process_image(selected.pid)
        self.host.connect(selected.pid,exe)
        self.summary.set(f'MF 已连接 · PID {selected.pid}')
        self.note('唯一 Session 已建立')
        for key,manifest in self.registry.items():
            try:
                config=read_data(ROOT/'data',key,manifest)
                if config.get('autostart') is True:
                    self.host.enable(manifest,config)
            except Exception as error:
                self.note(f'{key}: {error}')
        self.repaint()

    def disconnect(self):
        self.host.disconnect()
        self.summary.set('MF 未连接')
        self.repaint()

    def enable(self):
        key=self.selected()
        self.host.enable(self.registry[key],read_data(ROOT/'data',key,self.registry[key]))
        self.note(f'{key} 已启用')
        self.repaint()

    def disable(self):
        key=self.selected()
        self.host.disable(key)
        self.note(f'{key} 已停用')
        self.repaint()

    def configure(self):
        key=self.selected()
        config=read_data(ROOT/'data',key,self.registry[key])
        window=tk.Toplevel(self.root)
        window.title(f'模块配置 · {key}')
        field=tk.Text(window,width=74,height=14)
        field.pack(padx=12,pady=12)
        field.insert('1.0',json.dumps(config,ensure_ascii=False,indent=2))
        autostart=tk.BooleanVar(value=config.get('autostart') is True)
        ttk.Checkbutton(window,text='MF 连接后自动加载',variable=autostart).pack(anchor='w',padx=12)
        def save():
            result=json.loads(field.get('1.0','end'))
            if not isinstance(result,dict):
                raise ValueError('配置应为 JSON 对象')
            result['autostart']=autostart.get()
            save_data(ROOT/'data',key,result)
            self.note('配置已保存。正在运行的模块在下次启用时读取。')
            window.destroy()
        def choose():
            directory=filedialog.askdirectory(parent=window,title='选择 MODServer 隔离运行目录')
            if directory:
                draft=json.loads(field.get('1.0','end'))
                draft['server_runtime']=directory
                field.delete('1.0','end')
                field.insert('1.0',json.dumps(draft,ensure_ascii=False,indent=2))
        if 'server_runtime' in config:
            ttk.Button(window,text='选择隔离服运行目录',command=lambda:self.run(choose)).pack(pady=4)
        ttk.Button(window,text='保存',command=lambda:self.run(save)).pack(pady=(4,12))

    def open_modules(self):
        os.startfile(ROOT/'modules')

    def tools(self):
        key=self.selected()
        entries=self.registry[key].get('tools',{})
        context=self.host.modules.get(key)
        if not entries or context is None:
            raise RuntimeError('此模块当前没有可运行的工具')
        window=tk.Toplevel(self.root)
        window.title('模块工具')
        for name,label in entries.items():
            ttk.Button(window,text=label,command=lambda item=name:self.run(lambda:
                context.implementation.tool(context,item))).pack(fill='x',padx=15,pady=5)

    def poll(self):
        for _ in range(100):
            try:
                key,row=self.host.events.get_nowait()
            except queue.Empty:
                break
            self.note(f'{key}  {json.dumps(row,ensure_ascii=False)}')
            if row.get('mf')=='session-detached' and self.host.session is not None and self.host.session.is_detached:
                self.run(self.disconnect)
            if row.get('review') in ('complete','compat-lock-disabled') and key in self.host.modules:
                self.run(lambda:self.host.disable(key))
                self.repaint()
        self.root.after(150,self.poll)

    def close(self):
        try:
            self.disconnect()
        except Exception as error:
            messagebox.showerror('MF 清理未确认',str(error),parent=self.root)
            return
        self.root.destroy()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',metavar='MODULE')
    args=parser.parse_args()
    if args.check:
        registry,errors=discover(ROOT/'modules')
        if errors:
            parser.error('; '.join(errors))
        manifest=registry[args.check]
        source=import_module(manifest).build(read_data(ROOT/'data',args.check,manifest))
        code='new Function('+json.dumps(source)+');'
        subprocess.run(['node','-'],input=code,encoding='utf-8',text=True,check=True)
        print(f'{args.check}: discovery, config and real agent assembly passed')
        return
    root=tk.Tk()
    Panel(root)
    root.mainloop()


if __name__=='__main__':
    main()
