"""Windows-friendly, local-only fixed patch chooser."""
from datetime import datetime
import random
import os
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser
from PIL import ImageTk, Image

from .burst import BASE, build, find_et, get_metadata, read_image, roi_box, runs, write_review

OUT = BASE / "private/outputs/sessions"
INK = "#123539"
PAPER = "#f4f4ef"
TEAL = "#087165"


def scaled_rect(start, end, size, preview, offset):
    x, y = offset
    a, b = size
    w, h = preview
    points = []
    for u, v in [start, end]:
        points.append((round(max(0, min(w, u-x))*a/w), round(max(0, min(h, v-y))*b/h)))
    (x1, y1), (x2, y2) = points
    return min(x1,x2), min(y1,y2), abs(x2-x1), abs(y2-y1)


class Window:
    def __init__(self, ui):
        self.ui = ui
        ui.title("AF Lab  /  选择指定目标")
        ui.configure(bg=PAPER)
        self.path = None
        self.rect = None
        self.busy = False
        self.origin = None
        self.et = find_et()
        self.events = queue.SimpleQueue()
        self.status = tk.StringVar(value="选择实验总目录，里面放 MF、A01、B01 等文件夹。")
        self.desc = tk.StringVar(value="已检测到 ExifTool" if self.et else "仅图像模式 · 未检测到 ExifTool")
        cw = min(960, max(600, ui.winfo_screenwidth()-120))
        ch = min(570, max(240, ui.winfo_screenheight()-340))
        self.wh = cw, ch
        bar = tk.Frame(ui, bg=INK, padx=22, pady=13)
        bar.pack(fill="x")
        tk.Label(bar, text="AF LAB   /   固定区域盲评", fg="white", bg=INK,
                 font=("Microsoft YaHei", 14, "bold")).pack(side="left")
        tk.Label(bar, textvariable=self.desc, fg="#c3dfd3", bg=INK).pack(side="right")
        panel = tk.Frame(ui, bg=PAPER, padx=18, pady=12)
        panel.pack(fill="both")
        top = tk.Frame(panel, bg=PAPER)
        top.pack(fill="x", pady=(0, 10))
        self.load = ttk.Button(top, text="选择照片文件夹", command=self.pick)
        self.load.pack(side="left")
        tk.Label(top, text="用鼠标框选静止目标的纹理。只在 MF 参考上选一次，所有照片使用相同区域。",
                 bg=PAPER, fg=INK, wraplength=cw-155, justify="left").pack(side="left", padx=12)
        self.canvas = tk.Canvas(panel, bg="#112628", width=cw, height=ch, highlightthickness=0)
        self.canvas.pack()
        self.canvas.create_text(cw//2, ch//2, text="选择 MF 手动合焦参考与配对连拍所在的总目录\n\nA　持续按 AF-ON　　　　B　预对焦后松开",
                                justify="center", font=("Microsoft YaHei", 13), fill="#cce5de")
        self.canvas.bind("<ButtonPress-1>", self.start)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.end)
        self.info = tk.Label(panel, textvariable=self.status, bg=PAPER, fg=TEAL, wraplength=cw-10, anchor="w")
        self.info.pack(fill="x", pady=8)
        self.go = ttk.Button(panel, text="生成随机盲评页", command=self.prepare, state="disabled")
        self.go.pack(side="right")
        self.recenter = ttk.Button(panel, text="重置到中央", command=self.center, state="disabled")
        self.recenter.pack(side="left")
        self.browse = ttk.Button(panel, text="打开结果目录", command=self.show_folder)
        self.browse.pack(side="left", padx=8)
        self.ui.after(100, self.poll)
        self.ui.protocol("WM_DELETE_WINDOW", self.close)

    def close(self):
        if self.busy:
            messagebox.showinfo("正在处理", "请等本次处理结束再关闭。")
        else:
            self.ui.destroy()

    def show_folder(self):
        OUT.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(OUT)
        else:
            webbrowser.open(OUT.as_uri())

    def pick(self):
        folder = filedialog.askdirectory(title="选择包含 MF、A01、B01 等文件夹的总目录")
        if not folder:
            return
        try:
            path = Path(folder)
            groups = runs(path)
            source, meta = groups["MF"][0]
            frame, origin = read_image(source, self.et, get_metadata(self.et, [meta])[0])
            self.size = frame.size
            roi_box(self.size)
            frame.thumbnail(self.wh, Image.Resampling.LANCZOS)
            self.photo = ImageTk.PhotoImage(frame)
            self.offset = tuple((a-b)//2 for a,b in zip(self.wh,frame.size))
            self.preview = frame.size
            self.path = path
            self.desc.set(f"{(len(groups)-1)//2} 对   ·   {origin}   ·   {self.size[0]} × {self.size[1]}"
                          + ("   ·   无 ExifTool" if not self.et else ""))
            self.canvas.delete("all")
            self.canvas.create_image(*self.offset, image=self.photo, anchor="nw")
            self.recenter.configure(state="normal")
            self.center()
        except Exception as e:
            self.path = None
            self.canvas.delete("all")
            self.go.configure(state="disabled")
            self.recenter.configure(state="disabled")
            self.status.set("请检查照片分组与格式，再重新选择。")
            messagebox.showerror("无法读取", str(e))

    def start(self,event):
        if self.path and not self.busy:
            self.origin = (event.x,event.y)

    def drag(self,event):
        if self.origin is not None and not self.busy:
            self.draw(scaled_rect(self.origin, (event.x,event.y), self.size, self.preview, self.offset))

    def end(self,event):
        self.drag(event)
        self.origin = None

    def center(self):
        l,t,r,b = roi_box(self.size)
        self.draw((l,t,r-l,b-t))

    def draw(self,rect):
        self.canvas.delete("roi")
        x,y,w,h=rect
        sx,sy=(u/v for u,v in zip(self.preview,self.size))
        ox,oy=self.offset
        color="#ffce68"
        try:
            roi_box(self.size,rect)
            self.rect=rect
            self.go.configure(state="normal")
            self.status.set(f"区域左上角 ({x}, {y})　·　{w} × {h} 像素　·　新结果保存到 {OUT.name} 文件夹")
        except ValueError as e:
            color="#ff7466"
            self.go.configure(state="disabled")
            self.status.set(str(e))
        self.canvas.create_rectangle(ox+x*sx,oy+y*sy,ox+(x+w)*sx,oy+(y+h)*sy,
                                     outline=color,width=2,tags="roi")

    def prepare(self):
        if self.busy or self.path is None:
            return
        self.busy = True
        for button in (self.go,self.load,self.recenter):
            button.configure(state="disabled")
        self.status.set("正在读取本地照片，不会改写原文件。")
        threading.Thread(target=self.worker,daemon=True).start()

    def worker(self):
        try:
            def progress(g,i,n):
                self.events.put(("state", f"读取 {g}  ·  {i}/{n}"))
            payload = build(self.path,self.et,self.rect,random.SystemRandom().randrange(2**32),
                            progress=progress)
            self.events.put(("ok",write_review(payload,OUT / datetime.now().strftime("%Y%m%d-%H%M%S-%f"))))
        except Exception as e:
            self.events.put(("error",str(e)))

    def poll(self):
        while not self.events.empty():
            kind,val=self.events.get()
            if kind=="state":
                self.status.set(val)
                continue
            self.busy=False
            for button in (self.go,self.load,self.recenter):
                button.configure(state="normal")
            if kind=="ok":
                self.status.set("已完成。结果目录 " + val.parent.name + "，请在浏览器内评分并保存。")
                webbrowser.open(val.as_uri())
            else:
                self.status.set("生成失败，请检查输入文件。")
                messagebox.showerror("生成失败",val)
        self.ui.after(100,self.poll)


def run():
    ui=tk.Tk()
    Window(ui)
    ui.mainloop()
