"""Safe idle by default. No automatic port selection or connection."""
import os
import re
import sys
import time
from pathlib import Path
from field import Recorder, recover

def dependency():
    import serial
    if not callable(getattr(serial,'Serial',None)):
        raise ImportError('需要 pyserial，当前 serial 模块不兼容')
    return serial

def connect(serial,name):
    if not re.fullmatch(r'COM[1-9][0-9]{0,3}',name):
        raise ValueError('请输入已核实的 Windows 端口')
    port=serial.Serial(baudrate=115200,timeout=0,write_timeout=0,
                       xonxoff=False,rtscts=False,dsrdtr=False)
    port.dtr=False
    port.rts=False
    port.port=name
    port.open()
    return port

def receive(port,r,t):
    data=port.read(8192)
    if data:
        r.event('rx',t,data)
    elif r.trial and (t-r.last['seconds']>2.5 or t-r.trial['start_ms']/1000>180):
        r.event('tick',t)
    elif r.last and t-r.last['seconds']>2.5:
        r.event('tick',t)

def main():
    import tkinter as tk
    from tkinter import ttk,messagebox,filedialog
    root=tk.Tk()
    root.title('PetFeeder D02 | 人工转移实验')
    root.geometry('830x480')
    port=r=None
    origin=0
    title=tk.StringVar(value='离线空闲 · 未连接 · 115200 · 无控制指令')
    status=tk.StringVar(value='请先核对总控放行、镜像、量程、余粮和端口独占')
    live=tk.StringVar()
    final=tk.StringVar()
    kind=tk.StringVar(value='A')
    def now():
        return round(time.monotonic()-origin,6)
    def refresh():
        if not r:return
        title.set(f'{r.id}   |   {r.phase}   |   A 通过 {r.passed["A"]}/5    B 通过 {r.passed["B"]}')
        status.set(r.message)
        p=r.last
        text='等候有效数据'
        if p:
            text=f'仓 Rev7  {p["h"]:.2f} g     碗 Rev12  {p["b"]:.2f} g'
            if r.phase in ('MOVE','FINAL'):
                if r.trial['kind']=='B':
                    text='B 类自然转移 · 终值确认前隐藏读数'
                else:
                    text+=f'\n仓减 {r.trial["hopper_start_g"]-p["h"]:.2f} g    碗增 {p["b"]-r.trial["bowl_start_g"]:.2f} g'
        live.set(text)
        x=r.result
        if x:
            final.set('上次 #{}  {}  {}   碗增 {} g   误差 {} g   残差 {} g'.format(
                x['trial_id'],x['quality_status'],x['failure_reason'],x.get('bowl_gain_g','—'),
                x.get('target_error_g','—'),x.get('balance_residual_g','—')))
        done.config(state='normal' if r.phase=='MOVE' else 'disabled')
        start.config(state='normal' if not r.trial else 'disabled')
    def stop():
        nonlocal port,r
        if port:
            try:port.close()
            finally:port=None
        if r:
            try:r.event('disconnect',now())
            finally:r.close();r=None
        title.set('未连接 · 仅本地保存')
        status.set('可离线重算已关闭的会话')
        live.set('')
        start.config(state='disabled')
        done.config(state='disabled')
    def open_selected():
        nonlocal port,r,origin
        if port or os.name!='nt':
            return messagebox.showinfo('连接限制','仅限 Windows，且须先断开原会话')
        name=entry.get().strip().upper()
        if not messagebox.askokcancel('只读采集',f'确认总控放行、B 与舵机断开、端口独占及镜像正确？\n{name} 打开时驱动仍可能引起复位。'):
            return
        try:
            serial=dependency()
            origin=time.monotonic()
            r=Recorder(Path(__file__).resolve().parent/'records','FIELD_MANUAL')
            port=connect(serial,name)
            final.set('')
            refresh()
        except Exception as e:
            stop()
            messagebox.showerror('连接失败',str(e))
    def action(op):
        if not r:return
        receive(port,r,now())
        if op=='start':
            r.event(op,now(),[kind.get(),note.get()])
        else:r.event(op,now())
        refresh()
    def poll():
        try:
            if port:
                receive(port,r,now())
                refresh()
        except Exception as e:
            stop()
            messagebox.showerror('中断，保留已取得的数据',str(e))
        root.after(60,poll)
    def analyze():
        if port:return messagebox.showinfo('重算','请先断开采集')
        folder=filedialog.askdirectory(title='选择含 session.json 和 events.jsonl 的会话目录')
        if folder:
            try:messagebox.showinfo('重算完成',str(recover(folder)))
            except Exception as e:messagebox.showerror('重算失败',str(e))
    def bar():
        f=ttk.Frame(root);f.pack(pady=10);return f
    def button(f,text,fn):
        b=ttk.Button(f,text=text,command=fn);b.pack(side='left',padx=6);return b
    ttk.Label(root,text='人工转移实验   /   目标 20 g',font=('',18)).pack(pady=12)
    x=bar();entry=ttk.Entry(x,width=12);entry.pack(side='left')
    button(x,'连接指定端口',open_selected);button(x,'断开 / 保存',stop);button(x,'离线重算',analyze)
    ttk.Label(root,textvariable=title).pack()
    x=bar()
    for v,label in [('A','A 看显示'),('B','B 自然转移')]:
        ttk.Radiobutton(x,text=label,variable=kind,value=v).pack(side='left')
    ttk.Label(x,text=' 开始前备注 ').pack(side='left')
    note=ttk.Entry(x,width=28);note.pack(side='left')
    x=bar()
    start=button(x,'记录初值',lambda:action('start'))
    done=button(x,'转移完成，已松手',lambda:action('done'))
    button(x,'中止本次',lambda:action('abort'))
    start.config(state='disabled');done.config(state='disabled')
    for v,size in [(status,14),(live,16),(final,11)]:
        ttk.Label(root,textvariable=v,font=('',size)).pack(pady=8)
    root.protocol('WM_DELETE_WINDOW',lambda:(stop(),root.destroy()))
    poll()
    root.mainloop()

if __name__=='__main__':
    print('Python:',sys.executable,sys.version.split()[0])
    if sys.version_info<(3,9):sys.exit('Python 3.9+ required')
    if len(sys.argv)==3 and sys.argv[1]=='--recover':
        print(recover(sys.argv[2]))
    else:
        import tkinter
        try:print('pyserial:',getattr(dependency(),'VERSION','import OK'))
        except ImportError:print('pyserial missing. Offline recovery only. Select Python with pyserial for collection.')
        if len(sys.argv)==1:main()
