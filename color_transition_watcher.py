import tkinter as tk
from tkinter import ttk, messagebox
import threading, time, winsound
import numpy as np
import mss

class App:
    def __init__(self, root):
        self.root=root
        root.title("Color Transition Watcher")
        root.geometry("520x430")
        self.region=None; self.a=None; self.b=None; self.stop_event=threading.Event()
        self.status=tk.StringVar(value="Выберите область и два цвета.")
        f=ttk.Frame(root,padding=16); f.pack(fill="both",expand=True)
        ttk.Label(f,text="Color Transition Watcher",font=("Segoe UI",16,"bold")).pack(anchor="w",pady=(0,12))
        ttk.Button(f,text="1. Выбрать прямоугольную область",command=self.pick_region).pack(fill="x",pady=4)
        self.reglabel=ttk.Label(f,text="Область не выбрана"); self.reglabel.pack(anchor="w")
        ttk.Button(f,text="2. Выбрать цвет A (щелчок по экрану)",command=lambda:self.pick_color("a")).pack(fill="x",pady=4)
        self.alabel=ttk.Label(f,text="Цвет A не выбран"); self.alabel.pack(anchor="w")
        ttk.Button(f,text="3. Выбрать цвет B (щелчок по экрану)",command=lambda:self.pick_color("b")).pack(fill="x",pady=4)
        self.blabel=ttk.Label(f,text="Цвет B не выбран"); self.blabel.pack(anchor="w")
        opts=ttk.Frame(f); opts.pack(fill="x",pady=10)
        ttk.Label(opts,text="Допуск RGB (0–100):").pack(side="left")
        self.tol=tk.IntVar(value=20); ttk.Spinbox(opts,from_=0,to=100,textvariable=self.tol,width=5).pack(side="left",padx=6)
        ttk.Label(opts,text="Доля области %:").pack(side="left")
        self.percent=tk.IntVar(value=5); ttk.Spinbox(opts,from_=1,to=100,textvariable=self.percent,width=5).pack(side="left",padx=6)
        ttk.Button(f,text="НАЧАТЬ НАБЛЮДЕНИЕ",command=self.start).pack(fill="x",pady=5)
        ttk.Button(f,text="ОСТАНОВИТЬ",command=self.stop).pack(fill="x",pady=3)
        ttk.Label(f,textvariable=self.status,wraplength=470).pack(anchor="w",pady=12)
        ttk.Label(f,text="Сначала программа ждёт цвет A, затем обнаруживает цвет B и подаёт сигнал.",wraplength=470).pack(anchor="w")
        root.protocol("WM_DELETE_WINDOW",self.close)

    def screenshot(self):
        with mss.mss() as s:
            mon=s.monitors[0]
            shot=s.grab(mon)
            return np.asarray(shot)[:,:,:3][:,:,::-1].copy(), mon

    def overlay(self, callback, rectangle=False):
        self.root.withdraw()
        self.root.after(200,lambda:self._overlay(callback,rectangle))

    def _overlay(self,callback,rectangle):
        try:
            img,mon=self.screenshot()
            from PIL import Image,ImageTk
            im=Image.fromarray(img)
            win=tk.Toplevel(self.root); win.attributes("-fullscreen",True); win.attributes("-topmost",True)
            photo=ImageTk.PhotoImage(im)
            c=tk.Canvas(win,cursor="crosshair",highlightthickness=0); c.pack(fill="both",expand=True)
            c.create_image(0,0,image=photo,anchor="nw"); c.image=photo
            hint="Обведите область мышью. Esc — отмена." if rectangle else "Щёлкните по цвету. Esc — отмена."
            c.create_text(20,20,text=hint,fill="yellow",anchor="nw",font=("Segoe UI",16,"bold"))
            start={}
            def finish(value):
                win.destroy(); self.root.deiconify()
                if value is not None: callback(value)
            win.bind("<Escape>",lambda e:finish(None))
            if rectangle:
                rect=[None]
                def down(e):
                    start["xy"]=(e.x,e.y)
                    rect[0]=c.create_rectangle(e.x,e.y,e.x,e.y,outline="#00ffff",width=3)
                def move(e):
                    if rect[0]: c.coords(rect[0],start["xy"][0],start["xy"][1],e.x,e.y)
                def up(e):
                    x0,y0=start["xy"]; x1,y1=e.x,e.y
                    x0,x1=sorted((x0,x1)); y0,y1=sorted((y0,y1))
                    if x1-x0>2 and y1-y0>2:
                        finish((x0+mon["left"],y0+mon["top"],x1-x0,y1-y0))
                c.bind("<Button-1>",down); c.bind("<B1-Motion>",move); c.bind("<ButtonRelease-1>",up)
            else:
                c.bind("<Button-1>",lambda e:finish(tuple(int(v) for v in img[e.y,e.x])))
        except Exception as e:
            self.root.deiconify(); messagebox.showerror("Ошибка",str(e))

    def pick_region(self):
        self.stop(); self.overlay(self.set_region,True)
    def set_region(self,r):
        self.region=r; self.reglabel.config(text=f"Область: {r[2]} × {r[3]} пикс.")
    def pick_color(self,k):
        self.stop(); self.overlay(lambda rgb:self.set_color(k,rgb),False)
    def set_color(self,k,rgb):
        if k=="a": self.a=rgb; self.alabel.config(text=f"Цвет A: RGB {rgb}")
        else: self.b=rgb; self.blabel.config(text=f"Цвет B: RGB {rgb}")

    def start(self):
        if not self.region or self.a is None or self.b is None:
            messagebox.showinfo("Настройка","Выберите область и оба цвета A и B."); return
        if self.a==self.b:
            messagebox.showwarning("Цвета","A и B должны отличаться."); return
        self.stop_event.clear()
        threading.Thread(target=self.watch,daemon=True).start()
        self.status.set("Наблюдение запущено: ожидаю A, затем B…")
    def stop(self):
        self.stop_event.set()
        if hasattr(self,"status"): self.status.set("Наблюдение остановлено.")
    def watch(self):
        x,y,w,h=self.region; a=np.array(self.a); b=np.array(self.b)
        armed=False
        try:
            with mss.mss() as s:
                while not self.stop_event.is_set():
                    frame=np.asarray(s.grab({"left":x,"top":y,"width":w,"height":h}))[:,:,:3][:,:,::-1].astype(np.int16)
                    limit=self.tol.get()/100*441.7
                    fa=np.mean(np.sqrt(np.sum((frame-a)**2,axis=2))<=limit)
                    fb=np.mean(np.sqrt(np.sum((frame-b)**2,axis=2))<=limit)
                    if not armed and fa>=self.percent.get()/100:
                        armed=True; msg=f"Цвет A найден ({fa:.0%}). Жду B…"
                    elif armed and fb>=self.percent.get()/100:
                        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION); armed=False
                        msg=f"ПЕРЕХОД A → B! ({fb:.0%})"
                    else: msg=f"Наблюдение… A: {fa:.0%} | B: {fb:.0%}"
                    self.root.after(0,lambda m=msg:self.status.set(m))
                    self.stop_event.wait(0.2)
        except Exception as e:
            self.root.after(0,lambda:messagebox.showerror("Ошибка мониторинга",str(e)))
    def close(self):
        self.stop(); self.root.destroy()

if __name__=="__main__":
    r=tk.Tk(); App(r); r.mainloop()
