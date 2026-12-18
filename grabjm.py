from pathlib import Path
import base64, ctypes, json, os, queue, re, threading, tkinter as tk
from ctypes import wintypes
from tkinter import filedialog, messagebox, ttk

BASE = Path(__file__).resolve().parent
VENDOR = BASE / "vendor"
DEFAULT_DOWNLOAD = BASE / "download"
SETTINGS = BASE / "settings.json"

def protect(data: bytes) -> str:
    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]
    raw = ctypes.create_string_buffer(data)
    inp = BLOB(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_byte)))
    out = BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(inp), "grabjm", None, None, None, 0, ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return base64.b64encode(ctypes.string_at(out.pbData, out.cbData)).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)

def unprotect(value: str) -> str:
    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]
    data=base64.b64decode(value); raw=ctypes.create_string_buffer(data)
    inp=BLOB(len(data),ctypes.cast(raw,ctypes.POINTER(ctypes.c_byte))); out=BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(inp),None,None,None,None,0,ctypes.byref(out)):
        raise ctypes.WinError()
    try: return ctypes.string_at(out.pbData,out.cbData).decode("utf-8")
    finally: ctypes.windll.kernel32.LocalFree(out.pbData)

class App:
    def __init__(self, root):
        self.root=root; root.title("JM 漫画下载与 PDF 转换"); root.geometry("680x455"); root.minsize(620,420)
        self.events=queue.Queue(); cfg=self.load_settings()
        self.album=tk.StringVar()
        self.pdf_folder=tk.StringVar(value=cfg.get("pdf_folder",str(DEFAULT_DOWNLOAD)))
        self.username=tk.StringVar(value=cfg.get("username","")); self.password=tk.StringVar(value=cfg.get("password",""))
        self.status=tk.StringVar(value="输入专辑 ID 后开始。")
        box=ttk.Frame(root,padding=20); box.pack(fill="both",expand=True)
        ttk.Label(box,text="JM 漫画下载与 PDF 转换",font=("Microsoft YaHei UI",17,"bold")).pack(anchor="w",pady=(0,14))
        ttk.Label(box,text="专辑 ID").pack(anchor="w"); ttk.Entry(box,textvariable=self.album).pack(fill="x",pady=(3,10))
        ttk.Label(box,text="PDF 保存目录").pack(anchor="w"); pdfrow=ttk.Frame(box); pdfrow.pack(fill="x",pady=(3,10))
        ttk.Entry(pdfrow,textvariable=self.pdf_folder).pack(side="left",fill="x",expand=True); ttk.Button(pdfrow,text="浏览…",command=self.browse_pdf).pack(side="left",padx=6)
        ttk.Label(box,text="登录账号（可选，记忆在本机）").pack(anchor="w"); ttk.Entry(box,textvariable=self.username).pack(fill="x",pady=(3,8))
        ttk.Label(box,text="密码（可选，使用 Windows 用户加密记忆）").pack(anchor="w"); ttk.Entry(box,textvariable=self.password,show="•").pack(fill="x",pady=(3,12))
        self.btn=ttk.Button(box,text="下载并转换为 PDF",command=self.start); self.btn.pack(anchor="w")
        ttk.Separator(box).pack(fill="x",pady=12); ttk.Label(box,textvariable=self.status,wraplength=620).pack(anchor="w")
        self.log=tk.Text(box,height=9,wrap="word",state="disabled"); self.log.pack(fill="both",expand=True,pady=8)
        root.after(150,self.poll)

    def load_settings(self):
        try:
            cfg=json.loads(SETTINGS.read_text(encoding="utf-8")); enc=cfg.pop("password_dpapi","")
            if enc: cfg["password"]=unprotect(enc)
            return cfg
        except Exception: return {}

    def save_settings(self):
        SETTINGS.write_text(json.dumps({"pdf_folder":self.pdf_folder.get(),"username":self.username.get(),"password_dpapi":protect(self.password.get().encode("utf-8"))},ensure_ascii=False,indent=2),encoding="utf-8")

    def browse_pdf(self):
        p=filedialog.askdirectory(initialdir=self.pdf_folder.get() or str(BASE))
        if p: self.pdf_folder.set(p)

    def logmsg(self,s):
        self.log.configure(state="normal"); self.log.insert("end",s+"\n"); self.log.see("end"); self.log.configure(state="disabled")

    def start(self):
        aid=self.album.get().strip(); pdf_dest=Path(self.pdf_folder.get()).expanduser()
        if not re.fullmatch(r"\d+",aid): messagebox.showerror("ID 无效","请输入纯数字专辑 ID。",parent=self.root); return
        if not pdf_dest.is_absolute(): messagebox.showerror("路径无效","PDF 保存目录必须是绝对路径。",parent=self.root); return
        try: self.save_settings()
        except Exception as e: messagebox.showerror("无法保存设置",str(e),parent=self.root); return
        self.btn.configure(state="disabled"); self.status.set("正在下载…"); self.logmsg(f"开始处理专辑 {aid}")
        threading.Thread(target=self.worker,args=(aid,pdf_dest,self.username.get(),self.password.get()),daemon=True).start()

    def worker(self,aid,pdf_dest,user,pwd):
        try:
            import tempfile, shutil, zipfile
            import requests
            from bs4 import BeautifulSoup
            from urllib.parse import urljoin
            stage=Path(tempfile.mkdtemp(prefix=f"grabjm_{aid}_",dir=str(BASE)))
            self.events.put(("log","正在登录 comic18j-fufi.com…"))
            session=requests.Session()
            base="https://comic18j-fufi.com"
            login_page=session.get(base+"/",timeout=30)
            soup=BeautifulSoup(login_page.content,"html.parser")
            form=next((f for f in soup.select("form") if (f.get("action") or "").rstrip("/")=="/login"),None)
            if not form: raise RuntimeError("找不到站点登录表单。")
            fields={x.get("name"):x.get("value","") for x in form.select("input[name]") if x.get("type") not in ("submit","button")}
            fields["username"]=user; fields["password"]=pwd
            response=session.post(urljoin(base,form.get("action") or "/login"),data=fields,headers={"Referer":base+"/"},allow_redirects=True,timeout=30)
            post_soup=BeautifulSoup(response.content,"html.parser")
            still_has_login=any((f.get("action") or "").rstrip("/")=="/login" and f.select_one('input[type="password"]') for f in post_soup.select("form"))
            if "/login" in response.url or still_has_login:
                raise RuntimeError("网站未接受登录信息；请先在浏览器确认该账号可登录。")
            album_page=session.get(f"{base}/album/{aid}/",timeout=30)
            if album_page.status_code!=200: raise RuntimeError(f"专辑页请求失败：HTTP {album_page.status_code}")
            download_url=f"{base}/album_download/{aid}"
            self.events.put(("log","正在下载专辑压缩包…"))
            archive_path=stage/f"{aid}.zip"
            with session.get(download_url,headers={"Referer":album_page.url},stream=True,allow_redirects=True,timeout=60) as resp:
                resp.raise_for_status()
                if "login" in resp.url.lower(): raise RuntimeError("下载入口要求登录；网站没有接受当前会话。")
                with archive_path.open("wb") as out:
                    for chunk in resp.iter_content(1024*256):
                        if chunk: out.write(chunk)
            if not zipfile.is_zipfile(archive_path): raise RuntimeError("站点返回内容不是 ZIP 文件；可能需要网页验证或该专辑不支持打包下载。")
            extracted=stage/f"album_{aid}"; extracted.mkdir()
            with zipfile.ZipFile(archive_path) as zf:
                root=extracted.resolve()
                for info in zf.infolist():
                    target=(extracted/info.filename).resolve()
                    if target != root and root not in target.parents: raise RuntimeError("ZIP 内含非法路径，已停止解压。")
                zf.extractall(extracted)
            self.events.put(("log","压缩包已下载，正在转换 PDF…"))
            import importlib.util
            spec=importlib.util.spec_from_file_location("grabjm_converter", BASE / "webp_to_pdf.py")
            converter=importlib.util.module_from_spec(spec); spec.loader.exec_module(converter)
            create_pdf=converter.create_pdf
            count=create_pdf(extracted,output_dir=pdf_dest)
            if not count: raise RuntimeError("ZIP 中没有可转换的 WebP 页面。暂存文件已保留，便于检查。")
            desired=pdf_dest/f"{aid}.pdf"
            if desired.exists() and desired.stat().st_size>0:
                shutil.rmtree(stage)
                self.events.put(("done",f"任务完成，PDF 已保存：{desired}；暂存文件已清理。"))
            else:
                raise RuntimeError(f"PDF 未能确认生成，暂存文件保留：{stage}")
        except Exception as e: self.events.put(("error",f"下载/转换失败：{type(e).__name__}: {e}"))
        finally: user=pwd=""

    def poll(self):
        try:
            while True:
                kind,msg=self.events.get_nowait(); self.logmsg(msg); self.status.set(msg)
                if kind in ("done","error"): self.btn.configure(state="normal")
        except queue.Empty: pass
        self.root.after(150,self.poll)

if __name__=="__main__":
    root=tk.Tk(); App(root); root.mainloop()

