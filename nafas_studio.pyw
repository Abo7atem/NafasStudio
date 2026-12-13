"""Nafas Studio — native Windows desktop speech-cleanup application."""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import tempfile
import tkinter as tk
import wave
import webbrowser
from difflib import SequenceMatcher
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_DIR = Path(__file__).resolve().parent
FFMPEG_HINTS = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/CodexTools/ffmpeg/ffmpeg-9.0.2-essentials_build/bin/ffmpeg.exe",
    Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
]
MODEL_PATHS = [
    Path.home() / ".cache/huggingface/hub/models--mobiuslabsgmbh--faster-whisper-large-v3-turbo/snapshots",
    Path.home() / ".cache/huggingface/hub/models--Systran--faster-whisper-large-v3/snapshots",
    Path.home() / ".cache/huggingface/hub/models--Systran--faster-whisper-small/snapshots",
]


def resource_path(relative: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", APP_DIR))
    return root / relative


def find_binary(name: str) -> str | None:
    packaged_runtime = resource_path(f"runtime/{name}.exe")
    if packaged_runtime.is_file():
        return str(packaged_runtime)
    packaged = resource_path(f"{name}.exe")
    if packaged.is_file():
        return str(packaged)
    found = shutil.which(name)
    if found:
        return found
    for p in FFMPEG_HINTS:
        candidate = p if name == "ffmpeg" else p.with_name("ffprobe.exe" if name == "ffprobe" else "ffplay.exe")
        if candidate.is_file():
            return str(candidate)
    return None


def cached_model() -> str | None:
    packaged = resource_path("whisper-model")
    if (packaged / "model.bin").is_file():
        return str(packaged)
    for folder in MODEL_PATHS:
        if folder.is_dir():
            snapshots = sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            for snap in snapshots:
                if (snap / "model.bin").exists() or (snap / "model.bin").is_file():
                    return str(snap)
    return None


def normalize_arabic_tokens(text: str) -> list[str]:
    """Normalize common Arabic spelling differences before comparing utterances."""
    text = re.sub(r"[\u064b-\u065f\u0670ـ]", "", text.casefold())
    text = text.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"}))
    return [token for token in re.findall(r"[\w\u0600-\u06ff]+", text) if len(token) > 1]


def utterance_similarity(left: list[str], right: list[str]) -> tuple[float, int]:
    """Return whole-utterance similarity and the longest shared word sequence."""
    ratio = SequenceMatcher(None, " ".join(left), " ".join(right), autojunk=False).ratio()
    matcher = SequenceMatcher(None, left, right, autojunk=False)
    longest = max((block.size for block in matcher.get_matching_blocks()), default=0)
    return ratio, longest


class NafasStudio:
    BG = "#f3f6f4"
    PANEL = "#ffffff"
    PANEL2 = "#edf2ee"
    LINE = "#dce5df"
    TEXT = "#17251d"
    MUTED = "#66766c"
    LIME = "#19784a"
    ORANGE = "#d0713f"

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("نَفَس Studio — تنظيف الصوت")
        self.root.geometry("1140x790")
        self.root.minsize(900, 680)
        self.root.configure(bg=self.BG)
        icon=resource_path("assets/nafas.ico")
        if icon.is_file():
            try: self.root.iconbitmap(str(icon))
            except tk.TclError: pass
        self.ffmpeg = find_binary("ffmpeg")
        self.ffprobe = find_binary("ffprobe")
        self.ffplay = find_binary("ffplay")
        self.file: Path | None = None
        self.duration = 0.0
        self.has_video = False
        self.has_audio = True
        self.audio_sample_rate = 48000
        self.items: list[dict] = []
        self.wave: list[float] = []
        self.caption_words: list[dict] = []
        self._caption_srt: Path | None = None
        self._project_path: Path | None = None
        self._pending_session: dict | None = None
        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self.play_proc: subprocess.Popen | None = None
        self._style()
        self._build()
        self.root.after(80, self._poll)
        if not self.ffmpeg:
            self.root.after(250, lambda: messagebox.showerror("FFmpeg غير موجود", "لم أجد ffmpeg. ثبّت FFmpeg أو أضف ffmpeg.exe إلى PATH."))

    def _style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("Treeview", background=self.PANEL, fieldbackground=self.PANEL, foreground=self.TEXT,
                    rowheight=32, borderwidth=0, font=("Segoe UI", 9))
        s.configure("Treeview.Heading", background="#edf2ee", foreground="#405348", relief="flat",
                    font=("Segoe UI", 9, "bold"))
        s.map("Treeview", background=[("selected", "#d8eee0")], foreground=[("selected", self.TEXT)])
        s.configure("TCombobox", fieldbackground=self.PANEL2, background=self.PANEL2, foreground=self.TEXT)
        s.configure("Green.Horizontal.TProgressbar", troughcolor="#e7eee9", background=self.LIME,
                    bordercolor="#e7eee9", lightcolor=self.LIME, darkcolor=self.LIME)

    def _build(self):
        top = tk.Frame(self.root, bg=self.BG, padx=28, pady=16)
        top.pack(fill="x")
        mark = tk.Label(top, text="▏▎▌▎▏", fg=self.LIME, bg=self.BG, font=("Consolas", 18, "bold"))
        mark.pack(side="right", padx=(0, 10))
        brand = tk.Frame(top, bg=self.BG); brand.pack(side="right")
        tk.Label(brand, text="نَفَس", fg=self.TEXT, bg=self.BG, font=("Segoe UI", 20, "bold")).pack(anchor="e")
        tk.Label(brand, text="STUDIO  ·  محرر صوت مكتبي", fg=self.MUTED, bg=self.BG, font=("Segoe UI", 9)).pack(anchor="e")
        left= tk.Frame(top,bg=self.BG); left.pack(side="left",padx=8)
        logo_path=resource_path("assets/syria-made.png")
        if logo_path.is_file():
            try:
                self.logo_image=tk.PhotoImage(file=str(logo_path)).subsample(4,4)
                tk.Label(left,image=self.logo_image,bg=self.BG).pack(side="left",padx=(0,12))
            except tk.TclError: pass
        website=tk.Label(left,text="creators.sa/a7atem",fg="#19784a",bg=self.BG,cursor="hand2",
                         font=("Segoe UI",9,"underline"))
        website.pack(side="left",padx=(0,12)); website.bind("<Button-1>",lambda _e:webbrowser.open("https://creators.sa/a7atem"))
        tk.Label(left,text="●  يعمل على جهازك",fg="#28794f",bg="#e6f3ea",padx=9,pady=5,
                 font=("Segoe UI",9,"bold")).pack(side="left")

        self.body = tk.Frame(self.root, bg=self.BG, padx=28)
        self.body.pack(fill="both", expand=True)
        row = tk.Frame(self.body, bg=self.BG); row.pack(fill="x", pady=(8, 12))
        title = tk.Frame(row, bg=self.BG); title.pack(side="right", fill="x", expand=True)
        tk.Label(title, text="نظّف تسجيلك بسهولة", fg=self.TEXT, bg=self.BG, font=("Segoe UI", 23, "bold")).pack(anchor="e")
        tk.Label(title, text="اختر ملفًا، راجع المقاطع المقترحة، ثم احفظ النسخة النظيفة.", fg=self.MUTED, bg=self.BG, font=("Segoe UI", 10)).pack(anchor="e", pady=(3, 0))
        self.open_project_btn = tk.Button(row, text="فتح مشروع", command=self.open_project,
                                          bg=self.PANEL2, fg=self.TEXT, activebackground="#e1ebe4", relief="flat",
                                          padx=11, pady=9, font=("Segoe UI", 9))
        self.open_project_btn.pack(side="left", padx=(0, 6))
        self.save_project_btn = tk.Button(row, text="حفظ المشروع", command=self.save_project, state="disabled",
                                          bg=self.PANEL2, fg=self.TEXT, activebackground="#e1ebe4", relief="flat",
                                          padx=11, pady=9, font=("Segoe UI", 9))
        self.save_project_btn.pack(side="left", padx=(0, 6))
        self.pick_btn = tk.Button(row, text="＋  اختر ملف صوت أو فيديو", command=self.pick_file,
                                  bg=self.LIME, fg="#ffffff", activebackground="#12643d", activeforeground="#ffffff", relief="flat",
                                  padx=16, pady=10, font=("Segoe UI", 10, "bold"), cursor="hand2")
        self.pick_btn.pack(side="left", padx=(0, 3))

        self.card = tk.Frame(self.body, bg=self.PANEL, highlightbackground=self.LINE, highlightthickness=1, padx=20, pady=16)
        self.card.pack(fill="both", expand=True)
        head = tk.Frame(self.card, bg=self.PANEL); head.pack(fill="x")
        self.file_label = tk.Label(head, text="لا يوجد ملف محدد", fg=self.TEXT, bg=self.PANEL, font=("Segoe UI", 11, "bold"))
        self.file_label.pack(side="right")
        self.file_meta = tk.Label(head, text="MP3 · WAV · M4A · MP4 · MOV", fg=self.MUTED, bg=self.PANEL, font=("Segoe UI", 9))
        self.file_meta.pack(side="left")

        self.wave_canvas = tk.Canvas(self.card, height=106, bg="#f8faf8", highlightthickness=1,
                                     highlightbackground=self.LINE)
        self.wave_canvas.pack(fill="x", pady=(14, 4))
        self.wave_canvas.bind("<Configure>", lambda _e: self._draw_wave())
        controls = tk.Frame(self.card, bg=self.PANEL); controls.pack(fill="x")
        self.play_btn = tk.Button(controls, text="◉ معاينة", command=self.play, bg=self.PANEL2, fg=self.TEXT,
                                  activebackground="#e1eee5", relief="flat", padx=10, pady=5, font=("Segoe UI", 9))
        self.play_btn.pack(side="right")
        self.time_label = tk.Label(controls, text="00:00 / 00:00", fg=self.MUTED, bg=self.PANEL, font=("Consolas", 9))
        self.time_label.pack(side="right", padx=12)
        tk.Label(controls, text="مظلّل = مقطع مقترح للقص", fg=self.MUTED, bg=self.PANEL,
                 font=("Segoe UI", 8)).pack(side="right", fill="x", expand=True, padx=10)

        sep = tk.Frame(self.card, bg=self.LINE, height=1); sep.pack(fill="x", pady=(11, 10))
        opts = tk.Frame(self.card, bg=self.PANEL); opts.pack(fill="x")
        self.silence_var = tk.BooleanVar(value=True)
        self._check(opts, "قص السكتات الطويلة", self.silence_var).pack(side="right", padx=(0, 16))
        self.caption_var = tk.BooleanVar(value=False)
        self.caption_check = self._check(opts, "إنشاء كابتشن عربي (كلمتان/سطر)", self.caption_var)
        self.caption_check.pack(side="right", padx=(0, 18))
        self.caption_check.config(state="disabled")
        tk.Label(opts, text="مدة السكتة الدنيا", fg=self.MUTED, bg=self.PANEL, font=("Segoe UI", 9)).pack(side="right", padx=(12, 5))
        self.min_silence = tk.StringVar(value="0.60")
        ttk.Combobox(opts, textvariable=self.min_silence, values=("0.45", "0.60", "0.80", "1.00", "1.50"),
                     width=6, state="readonly", justify="center").pack(side="right")
        tk.Label(opts, text="عتبة الصمت", fg=self.MUTED, bg=self.PANEL, font=("Segoe UI", 9)).pack(side="right", padx=(12, 5))
        self.threshold = tk.StringVar(value="-36 dB")
        ttk.Combobox(opts, textvariable=self.threshold, values=("-36 dB", "-42 dB", "-48 dB", "-54 dB"),
                     width=8, state="readonly", justify="center").pack(side="right")
        tk.Label(opts, text="الفاصل بين الكلام", fg=self.MUTED, bg=self.PANEL, font=("Segoe UI", 9)).pack(side="right", padx=(12, 5))
        self.gap_var = tk.StringVar(value="0.25")
        ttk.Combobox(opts, textvariable=self.gap_var, values=("0.10", "0.20", "0.25", "0.35", "0.50"),
                     width=6, state="readonly", justify="center").pack(side="right")
        tk.Label(opts, text="حماية طرف الكلمة", fg=self.MUTED, bg=self.PANEL, font=("Segoe UI", 9)).pack(side="right", padx=(12, 5))
        self.edge_var = tk.StringVar(value="0.15")
        ttk.Combobox(opts, textvariable=self.edge_var, values=("0.08", "0.12", "0.15", "0.20", "0.25"),
                     width=6, state="readonly", justify="center").pack(side="right")

        actions = tk.Frame(self.card, bg=self.PANEL); actions.pack(fill="x", pady=(12, 4))
        self.export_btn = tk.Button(actions, text="↓  تصدير وتنظيف", command=self.export, state="disabled",
                                    bg=self.LIME, fg="#ffffff", activebackground="#12643d", activeforeground="#ffffff", relief="flat",
                                    padx=15, pady=8, font=("Segoe UI", 9, "bold"))
        self.export_btn.pack(side="left")
        self.ai_btn = tk.Button(actions, text="✳  تحليل ذكي للنص", command=self.transcribe, state="disabled",
                                bg="#e7f2e9", fg="#176d43", activebackground="#d9ebdf", relief="flat",
                                padx=13, pady=8, font=("Segoe UI", 9, "bold"))
        self.ai_btn.pack(side="left", padx=(8, 0))
        self.analyze_btn = tk.Button(actions, text="⌕  تحليل السكتات", command=self.analyze, state="disabled",
                                     bg=self.PANEL2, fg=self.TEXT, activebackground="#e1ebe4", relief="flat",
                                     padx=13, pady=8, font=("Segoe UI", 9))
        self.analyze_btn.pack(side="left", padx=(8, 0))
        self.progress_text = tk.Label(actions, text="جاهز", fg=self.MUTED, bg=self.PANEL, font=("Segoe UI", 9))
        self.progress_text.pack(side="right", padx=(0, 10))
        self.progress = ttk.Progressbar(actions, mode="determinate", maximum=100, length=180, style="Green.Horizontal.TProgressbar")
        self.progress.pack(side="right")

        results_head = tk.Frame(self.body, bg=self.BG); results_head.pack(fill="x", pady=(13, 6))
        tk.Label(results_head, text="المقاطع المقترحة", fg=self.TEXT, bg=self.BG, font=("Segoe UI", 11, "bold")).pack(side="right")
        self.result_count = tk.Label(results_head, text="0", fg=self.LIME, bg=self.BG, font=("Consolas", 9))
        self.result_count.pack(side="right", padx=8)
        self.toggle_btn = tk.Button(results_head, text="تبديل الإجراء", command=self.toggle_item, state="disabled",
                                    bg=self.BG, fg=self.LIME, activebackground=self.PANEL2, relief="flat", font=("Segoe UI", 9))
        self.toggle_btn.pack(side="left")
        table = tk.Frame(self.body, bg=self.PANEL, highlightbackground=self.LINE, highlightthickness=1)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("keep", "kind", "time", "description"), show="headings", height=7)
        self.tree.heading("keep", text="الإجراء"); self.tree.heading("kind", text="النوع")
        self.tree.heading("time", text="الوقت"); self.tree.heading("description", text="المقطع")
        self.tree.column("keep", width=100, anchor="center", stretch=False); self.tree.column("kind", width=110, anchor="center", stretch=False)
        self.tree.column("time", width=150, anchor="center", stretch=False); self.tree.column("description", width=600, anchor="e", stretch=True)
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="right", fill="both", expand=True); scrollbar.pack(side="left", fill="y")
        self.tree.bind("<Double-1>", lambda _e: self.toggle_item())
        self.tree.bind("<<TreeviewSelect>>", self._selection_changed)
        self.status = tk.Label(self.body, text="ابدأ باختيار ملف. راجع المقاطع قبل قصّها.",
                               fg=self.MUTED, bg=self.BG, anchor="e", font=("Segoe UI", 9))
        self.status.pack(fill="x", pady=(7, 0))

    def _check(self, parent, text, var):
        return tk.Checkbutton(parent, text=text, variable=var, bg=self.PANEL, fg=self.TEXT, selectcolor=self.PANEL2,
                              activebackground=self.PANEL, activeforeground=self.TEXT, font=("Segoe UI", 9),
                              highlightthickness=0, borderwidth=0)

    def pick_file(self):
        p = filedialog.askopenfilename(title="اختر تسجيلًا", filetypes=[
            ("صوت وفيديو", "*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.mp4 *.mov *.mkv *.webm"),
            ("كل الملفات", "*.*")])
        if not p:
            return
        self.file = Path(p)
        self.caption_words.clear(); self.caption_var.set(False); self.caption_check.config(state="disabled")
        self._project_path=None; self._pending_session=None
        self.items.clear(); self.wave.clear(); self._refresh_items(); self._draw_wave()
        self.file_label.config(text=self.file.name)
        self.file_meta.config(text="جارٍ قراءة بيانات الملف…")
        self.status.config(text="جارٍ تجهيز الملف الصوتي…")
        self._set_busy(True)
        self._worker(self._load_media)

    def save_project(self):
        if not self.file or self.busy: return
        initial=(self._project_path.name if self._project_path else self.file.stem+".nafas")
        path=filedialog.asksaveasfilename(title="حفظ مشروع نَفَس",initialfile=initial,defaultextension=".nafas",
                                          filetypes=[("مشروع نَفَس","*.nafas")])
        if not path: return
        data={"version":1,"media_path":str(self.file),"duration":self.duration,
              "items":self.items,"caption_words":self.caption_words,
              "settings":{"silence":self.silence_var.get(),"caption":self.caption_var.get(),
                          "min_silence":self.min_silence.get(),"threshold":self.threshold.get(),
                          "gap":self.gap_var.get(),"edge":self.edge_var.get()}}
        try:
            Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
            self._project_path=Path(path)
            self.status.config(text=f"تم حفظ المشروع: {path}")
        except OSError as e:
            messagebox.showerror("تعذر حفظ المشروع",str(e))

    def open_project(self):
        if self.busy: return
        path=filedialog.askopenfilename(title="فتح مشروع نَفَس",filetypes=[("مشروع نَفَس","*.nafas"),("كل الملفات","*.*")])
        if not path: return
        try:
            data=json.loads(Path(path).read_text(encoding="utf-8"))
            media=Path(data["media_path"])
            if not media.is_file(): raise FileNotFoundError(f"ملف التسجيل الأصلي غير موجود:\n{media}")
            if int(data.get("version",0))>1: raise ValueError("إصدار المشروع أحدث من التطبيق الحالي")
        except Exception as e:
            messagebox.showerror("تعذر فتح المشروع",str(e)); return
        settings=data.get("settings",{})
        self.file=media; self._project_path=Path(path); self._pending_session=data
        self.items=[]; self.caption_words=[]; self.wave=[]
        self.caption_var.set(False); self.caption_check.config(state="disabled")
        self.file_label.config(text=media.name); self.file_meta.config(text="جارٍ فتح المشروع وقراءة الملف…")
        self.min_silence.set(settings.get("min_silence","0.60")); self.threshold.set(settings.get("threshold","-36 dB"))
        self.gap_var.set(settings.get("gap","0.25")); self.edge_var.set(settings.get("edge","0.15"))
        self.silence_var.set(settings.get("silence",True))
        self._refresh_items(); self._set_busy(True); self._worker(self._load_media)

    def _load_media(self):
        if not self.ffmpeg or not self.ffprobe:
            raise RuntimeError("لم يتم العثور على FFmpeg وFFprobe")
        cmd = [self.ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,sample_rate",
               "-of", "json", str(self.file)]
        data = json.loads(subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, creationflags=self._no_window()))
        self.duration = float(data.get("format", {}).get("duration", 0))
        types = [x.get("codec_type") for x in data.get("streams", [])]
        self.has_video, self.has_audio = "video" in types, "audio" in types
        audio_stream = next((x for x in data.get("streams", []) if x.get("codec_type") == "audio"), {})
        try: self.audio_sample_rate = int(audio_stream.get("sample_rate", 48000))
        except (TypeError, ValueError): self.audio_sample_rate = 48000
        if not self.has_audio:
            raise RuntimeError("الملف لا يحتوي على مسار صوتي")
        # Low-rate PCM gives a lightweight waveform without decoding the whole recording into RAM.
        proc = subprocess.run([self.ffmpeg, "-v", "error", "-i", str(self.file), "-vn", "-ac", "1", "-ar", "800", "-f", "s16le", "-"],
                              capture_output=True, creationflags=self._no_window())
        import array
        values = array.array("h"); values.frombytes(proc.stdout[:len(proc.stdout)//2*2])
        if os.sys.byteorder != "little": values.byteswap()
        block = max(1, len(values)//900)
        peaks = []
        for i in range(0, len(values), block):
            chunk = values[i:i+block]
            peaks.append(max((abs(v) for v in chunk), default=0)/32768)
        self.wave = peaks
        self.events.put(("loaded", None))

    def analyze(self):
        if not self.file or self.busy: return
        self._min_silence = float(self.min_silence.get())
        self._threshold_db = self.threshold.get().split()[0]
        self.items.clear(); self._refresh_items(); self._set_busy(True)
        self.status.config(text="FFmpeg يفحص مستوى الصوت ويحدد الصمت…")
        self._worker(self._analyze_worker)

    def _analyze_worker(self):
        minimum = self._min_silence
        db = self._threshold_db
        # Short silence windows let us identify isolated throat-clear-like bursts;
        # only longer intervals become pause cuts.
        cmd = [self.ffmpeg, "-hide_banner", "-progress", "pipe:1", "-nostats", "-i", str(self.file), "-vn", "-af",
               f"silencedetect=noise={db}dB:d=0.10", "-f", "null", "-"]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             encoding="utf-8", errors="replace", creationflags=self._no_window())
        log = []
        threading.Thread(target=lambda: log.extend(p.stderr), daemon=True).start()
        for line in p.stdout:
            if line.startswith("out_time_ms=") and self.duration:
                try:
                    at = int(line.split("=",1)[1])/1_000_000
                    self.events.put(("progress", ("تحليل السكتات…", min(99, at/self.duration*100))))
                except ValueError: pass
        code = p.wait()
        if code: raise RuntimeError("FFmpeg لم يتمكن من تحليل الملف")
        txt = "".join(log)
        starts = [float(x) for x in re.findall(r"silence_start:\s*(-?\d+(?:\.\d+)?)", txt)]
        ends = [float(x) for x in re.findall(r"silence_end:\s*(-?\d+(?:\.\d+)?)", txt)]
        silence_spans=[]
        for i, start in enumerate(starts):
            end = ends[i] if i < len(ends) else self.duration
            silence_spans.append((max(0,start), min(self.duration,end)))
        found=[]
        for start,end in silence_spans:
            if end-start >= minimum:
                found.append({"start": max(0, start), "end": min(self.duration, end), "kind": "سكتة",
                              "text": "صمت طويل", "include": True, "source": "silence"})
        for left,right in zip(silence_spans,silence_spans[1:]):
            a,b=left[1],right[0]
            if .10 <= b-a <= .48 and left[1]-left[0] >= .10 and right[1]-right[0] >= .10:
                found.append({"start":a,"end":b,"kind":"نحنحة محتملة",
                              "text":"صوت قصير بين سكتتين — استمع قبل القص", "include":True,"source":"throat"})
        found.sort(key=lambda x:(x["start"],x["end"]))
        self.items = found
        self.events.put(("analyzed", len(found)))

    def transcribe(self):
        if not self.file or self.busy: return
        self.items=[item for item in self.items if item["source"] not in ("filler","repeat")]
        self._refresh_items()
        self.ai_btn.config(state="disabled")
        self._set_busy(True)
        self.status.config(text="Whisper يفرّغ الكلام بالعربية ويبحث عن بدايات معادة…")
        self._worker(self._transcribe_worker)

    def _transcribe_worker(self):
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise RuntimeError("حزمة faster-whisper غير مثبّتة في Python الحالي") from e
        model_path = cached_model()
        if not model_path:
            raise RuntimeError("لم أعثر على نموذج Whisper محمّل. نزّل faster-whisper large-v3-turbo أولًا.")
        self.events.put(("progress", ("تحميل نموذج Whisper المحلي…", 4)))
        # Use CPU by default. It avoids CUDA DLL failures when a GPU driver is
        # present but the matching CUDA/cuBLAS runtime is missing.
        device = "cpu"
        compute = "int8"
        self.events.put(("progress", ("تشغيل Whisper على المعالج…", 5)))
        model = WhisperModel(model_path, device=device, compute_type=compute, cpu_threads=max(2, (os.cpu_count() or 4)-2))
        segments, _info = model.transcribe(str(self.file), language="ar", beam_size=5,
                                            vad_filter=True, word_timestamps=True,
                                            condition_on_previous_text=False,
                                            initial_prompt="اممم، آآ، آه، إممم. خلّ التفريغ حرفيًا ولا تحذف الترددات.")
        transcript=[]; words=[]; fillers={"امم","اممم","إمم","إممم","آه","اه","آآ","ممم","مم","ههم","همم","يعني"}
        for seg in segments:
            text = seg.text.strip()
            if text:
                transcript.append({"start": float(seg.start), "end": float(seg.end), "text": text})
                pct = 5 + (float(seg.end)/self.duration*90 if self.duration else 0)
                self.events.put(("progress", ("Whisper يراجع التسجيل…", min(96, pct))))
            for word in (seg.words or []):
                raw=word.word.strip()
                if not raw: continue
                try: wstart,wend=float(word.start),float(word.end)
                except (TypeError,ValueError): continue
                for token in raw.split():
                    words.append({"start":wstart,"end":wend,"text":token})
                    normalized=re.sub(r"[^\w\u0600-\u06ff]+","",token.casefold())
                    if normalized in fillers:
                        unsure=normalized=="يعني"
                        self.items.append({"start":wstart,"end":wend,"kind":"حشو محتمل" if unsure else "تردد لفظي",
                                           "text":f"راجع كلمة التردد: {token}","include":not unsure,"source":"filler"})
        # Compare nearby utterances even when Whisper split them differently or
        # Arabic spelling (hamza/taa marbuta/diacritics) differs between takes.
        suggestions=[]
        for index,left in enumerate(transcript):
            a=normalize_arabic_tokens(left["text"]); matches=[]
            for right in transcript[index+1:index+4]:
                if right["start"]-left["end"]>7: break
                b=normalize_arabic_tokens(right["text"])
                if len(a)<3 or len(b)<3: continue
                score, shared_run=utterance_similarity(a,b)
                shorter=min(len(a),len(b))
                # A long shared sequence catches a restarted sentence even if
                # Whisper transcribed the first few stumbled words differently.
                repeated_phrase=(shared_run>=min(4,shorter) and shared_run/shorter>=.55)
                if score>=.52 or repeated_phrase:
                    matches.append((score + shared_run/max(1,shorter)*.2,right))
            if matches:
                right=max(matches,key=lambda match:match[0])[1]
                # Whisper can emit overlapping chunks; keep only one suggestion
                # for the same first take instead of stacking duplicate cuts.
                if any(item["start"] < left["end"] and item["end"] > left["start"] for item in suggestions):
                    continue
                suggestions.append({"start": left["start"], "end": left["end"], "kind": "لعثمة / تصحيح",
                                    "text": f"الأولى (مقترح حذف): {left['text']}  ←  التصحيح: {right['text']}",
                                    "include": True, "source": "repeat"})
        # Short non-speech bursts between silences may be a throat-clear. Do not
        # auto-delete a burst if Whisper recognized a spoken word in that span.
        for item in self.items:
            if item["source"]=="throat" and any(
                w["start"] < item["end"]+.04 and w["end"] > item["start"]-.04 for w in words):
                item["include"]=False
                item["text"]="قد تكون كلمة أو نحنحة — استمع قبل القص"
        self.items.extend(suggestions)
        self.caption_words=words
        self.events.put(("transcribed", (len(transcript), len(suggestions))))

    def toggle_item(self):
        sel = self.tree.selection()
        if not sel: return
        idx = int(sel[0])
        item = self.items[idx]
        item["include"] = not item["include"]
        self._refresh_items()
        self.tree.selection_set(str(idx))

    def _selection_changed(self, _event=None):
        selected=self.tree.selection()
        self.play_btn.config(text="▶ معاينة المقطع المحدد" if selected else "▶ معاينة التسجيل")

    def _refresh_items(self):
        for row in self.tree.get_children(): self.tree.delete(row)
        for i, item in enumerate(self.items):
            action = "قص" if item["include"] else "إبقاء"
            kind = item["kind"]
            tag = "repeat" if item["source"] in ("repeat", "filler") else "possible" if item["source"] == "throat" else "silence"
            self.tree.insert("", "end", iid=str(i), values=(action, kind,
                f"{self._stamp(item['start'])} – {self._stamp(item['end'])}", item["text"]), tags=(tag,))
        self.tree.tag_configure("repeat", foreground="#a65023")
        self.tree.tag_configure("possible", foreground="#a05c21")
        self.tree.tag_configure("silence", foreground="#315d43")
        self.result_count.config(text=str(len(self.items)))
        self.toggle_btn.config(state="normal" if self.items else "disabled")
        can_export=bool(self.items or (self.caption_var.get() and self.caption_words))
        self.export_btn.config(state="normal" if can_export and not self.busy else "disabled")
        self._draw_wave()

    def export(self):
        if not self.file or self.busy: return
        chosen = [x for x in self.items if x["include"] and (x["source"] != "silence" or self.silence_var.get())]
        wants_captions=self.caption_var.get() and bool(self.caption_words)
        if not chosen and not wants_captions:
            messagebox.showinfo("لا يوجد قص", "لم تحدد أي مقطع للقص. حلّل التسجيل أولًا أو اختر مقاطع من القائمة.")
            return
        default = self.file.stem + ("-nafas.mp4" if self.has_video else "-nafas.wav")
        out = filedialog.asksaveasfilename(title="حفظ النسخة المنظّفة", initialfile=default,
                    defaultextension=".mp4" if self.has_video else ".wav",
                    filetypes=[("MP4", "*.mp4")] if self.has_video else [("WAV", "*.wav"), ("FLAC", "*.flac")])
        if not out: return
        self._keep_gap = float(self.gap_var.get())
        self._edge_protect = float(self.edge_var.get())
        self._captions_on = wants_captions
        self._set_busy(True)
        self.status.config(text="جارٍ قص المقاطع وترميز الملف… لا تغلق التطبيق")
        self._worker(lambda: self._export_worker(Path(out), chosen))

    def _export_worker(self, out: Path, chosen: list[dict]):
        # Keep a user-controlled pause between neighboring speech after trimming.
        cuts=[]
        for item in chosen:
            if item["source"]=="silence":
                half=self._keep_gap/2
                a=item["start"]+half; b=item["end"]-half
            else:
                margin=self._edge_protect
                a=item["start"]-margin; b=item["end"]+margin
                previous=[w["end"] for w in self.caption_words if w["end"]<=item["start"]+.01]
                following=[w["start"] for w in self.caption_words if w["start"]>=item["end"]-.01]
                if previous and a<max(previous): a=item["start"]
                if following and b>min(following): b=item["end"]
            a=max(0.0,a); b=min(self.duration,b)
            if b>a: cuts.append((a,b))
        cuts.sort()
        merged=[]
        for a,b in cuts:
            if merged and a <= merged[-1][1]+.015: merged[-1]=(merged[-1][0], max(merged[-1][1],b))
            else: merged.append((a,b))
        keep=[]; cursor=0.0
        for a,b in merged:
            if a>cursor: keep.append((cursor,a))
            cursor=max(cursor,b)
        if cursor<self.duration: keep.append((cursor,self.duration))
        if not keep: raise RuntimeError("المقاطع المحددة تغطي التسجيل بالكامل")
        srt_path=None
        caption_events=[]
        if self._captions_on and self.caption_words:
            caption_events=self._make_captions(keep)
            if caption_events:
                srt_path=out.with_suffix(".srt")
                srt_path.write_text(self._srt_text(caption_events),encoding="utf-8-sig")
        elif self._captions_on:
            raise RuntimeError("أعد تحليل الكلام أولًا لإنشاء توقيتات الكابتشن")
        n=len(keep); graph=[]; labels=[]
        for i,(a,b) in enumerate(keep):
            if self.has_video:
                graph.append(f"[0:v:0]trim=start={a:.6f}:end={b:.6f},setpts=PTS-STARTPTS[v{i}]")
            graph.append(f"[0:a:0]atrim=start={a:.6f}:end={b:.6f},asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"{('[v'+str(i)+']') if self.has_video else ''}[a{i}]")
        if self.has_video:
            graph.append("".join(labels)+f"concat=n={n}:v=1:a=1[vout][aout]")
            if srt_path:
                sub_path=str(srt_path).replace("\\","/").replace(":",r"\:").replace("'",r"\'")
                font_path=str(Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts").replace("\\","/").replace(":",r"\:")
                graph.append(f"[vout]subtitles=filename='{sub_path}':fontsdir='{font_path}':force_style='FontName=Arial,FontSize=24,Outline=2,Shadow=1,Alignment=2,MarginV=76'[vcap]")
        else:
            graph.append("".join(labels)+f"concat=n={n}:v=0:a=1[aout]")
        cmd=[self.ffmpeg,"-y","-hide_banner","-i",str(self.file),"-filter_complex",";".join(graph)]
        if self.has_video:
            # The filter graph does not scale video, so the source frame size is
            # retained. Use a slower, higher-quality encode and preserve the
            # source audio sample rate to avoid needless quality reduction.
            cmd += ["-map","[vcap]" if srt_path else "[vout]","-map","[aout]","-c:v","libx264","-preset","slow","-crf","16","-c:a","aac","-b:a","320k","-ar",str(self.audio_sample_rate),"-movflags","+faststart"]
        else:
            ext=out.suffix.lower()
            cmd += ["-map","[aout]","-c:a",("flac" if ext==".flac" else "pcm_s16le")]
        cmd += ["-progress","pipe:1","-nostats",str(out)]
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",errors="replace",
                           creationflags=self._no_window())
        stderr=[]
        threading.Thread(target=lambda: stderr.extend(p.stderr),daemon=True).start()
        for line in p.stdout:
            if line.startswith("out_time_ms=") and self.duration:
                try:
                    sec=int(line.split("=",1)[1])/1_000_000
                    out_dur=sum(b-a for a,b in keep)
                    self.events.put(("progress",("ترميز الملف الناتج…",min(99,sec/max(.1,out_dur)*100))))
                except ValueError: pass
        code=p.wait()
        if code: raise RuntimeError("فشل FFmpeg في إنشاء الملف. " + " ".join(stderr[-5:])[-600:])
        self.events.put(("exported",(str(out),str(srt_path) if srt_path else None)))

    def _make_captions(self, keep_intervals):
        mapped=[]
        for word in self.caption_words:
            start,end=word["start"],word["end"]
            for a,b in keep_intervals:
                x,y=max(start,a),min(end,b)
                if y>x:
                    offset=sum(v-u for u,v in keep_intervals if v<=a)
                    mapped.append((offset+x-a,offset+y-a,word["text"]))
        mapped.sort(key=lambda x:x[0])
        events=[]
        for i in range(0,len(mapped),2):
            group=mapped[i:i+2]
            if group:
                events.append((group[0][0],group[-1][1]," ".join(x[2] for x in group)))
        return events

    @staticmethod
    def _srt_stamp(seconds):
        ms=max(0,round(seconds*1000)); h,ms=divmod(ms,3_600_000); m,ms=divmod(ms,60_000); s,ms=divmod(ms,1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    def _srt_text(self,events):
        return "\n\n".join(f"{i}\n{self._srt_stamp(a)} --> {self._srt_stamp(b)}\n{text}"
                            for i,(a,b,text) in enumerate(events,1))+"\n"

    def play(self):
        if not self.file: return
        if self.play_proc and self.play_proc.poll() is None:
            self.play_proc.terminate(); self.play_proc=None; self.play_btn.config(text="▶ معاينة التسجيل")
            self.status.config(text="تم إيقاف المعاينة."); return
        try:
            if not self.ffplay:
                if os.name=="nt": os.startfile(str(self.file))
                else: subprocess.Popen(["xdg-open",str(self.file)])
                return
            selection=self.tree.selection()
            if selection:
                item=self.items[int(selection[0])]
                start=max(0,item["start"]-.8); end=min(self.duration,item["end"]+.8)
            else:
                start=0; end=self.duration
            self.play_proc=subprocess.Popen([self.ffplay,"-hide_banner","-loglevel","error","-autoexit",
                    "-ss",f"{start:.3f}","-t",f"{max(.1,end-start):.3f}","-window_title","نَفَس — معاينة المقطع",str(self.file)],
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=self._no_window())
            self.play_btn.config(text="■ إيقاف المعاينة")
            self.status.config(text=f"معاينة من {self._stamp(start)} إلى {self._stamp(end)}…")
            self.root.after(250,self._check_preview)
        except Exception as e: messagebox.showerror("تعذر التشغيل",str(e))

    def _check_preview(self):
        if self.play_proc and self.play_proc.poll() is None:
            self.root.after(250,self._check_preview)
        else:
            self.play_proc=None; self.play_btn.config(text="▶ معاينة المقطع المحدد" if self.tree.selection() else "▶ معاينة التسجيل")

    def seek_click(self, event):
        if not self.duration: return
        frac=max(0,min(1,event.x/max(1,event.widget.winfo_width())))
        self.time_label.config(text=f"{self._stamp(frac*self.duration)} / {self._stamp(self.duration)}")

    def _draw_wave(self):
        c=self.wave_canvas; c.delete("all")
        w=max(10,c.winfo_width()); h=max(10,c.winfo_height()); mid=h//2
        if not self.wave:
            c.create_text(w//2,mid,text="اختر ملفًا لعرض الموجة الصوتية",fill="#75857a",font=("Segoe UI",10))
            return
        stride=max(1,len(self.wave)//w)
        for x in range(w):
            ix=min(len(self.wave)-1,x*stride); val=self.wave[ix]
            amp=max(2,int(val*(h*.42)))
            c.create_line(x,mid-amp,x,mid+amp,fill="#70a982",width=1)
        for item in self.items:
            x1=int(item["start"]/max(.001,self.duration)*w); x2=int(item["end"]/max(.001,self.duration)*w)
            c.create_rectangle(x1,3,max(x1+2,x2),h-3,fill="#f4e7dc",outline="")
        c.create_line(0,mid,w,mid,fill="#d8e4dc")

    def _worker(self, fn):
        def run():
            try: fn()
            except Exception as e: self.events.put(("error",str(e)))
        threading.Thread(target=run,daemon=True).start()

    def _set_busy(self, value):
        self.busy=value
        self.pick_btn.config(state="disabled" if value else "normal")
        self.open_project_btn.config(state="disabled" if value else "normal")
        self.save_project_btn.config(state="normal" if self.file and not value else "disabled")
        available="normal" if self.file and not value else "disabled"
        self.analyze_btn.config(state=available); self.ai_btn.config(state=available)
        self.caption_check.config(state="disabled" if value or not self.caption_words else "normal")
        can_export=bool(self.items or (self.caption_var.get() and self.caption_words))
        self.export_btn.config(state="normal" if can_export and not value else "disabled")
        if value: self.progress.configure(value=0)

    def _poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=="progress": self.progress_text.config(text=data[0]); self.progress.configure(value=data[1])
                elif kind=="loaded":
                    self._set_busy(False); self.file_meta.config(text=f"{self._stamp(self.duration)} · {'فيديو' if self.has_video else 'صوت'} · الموجة جاهزة")
                    self.time_label.config(text=f"00:00 / {self._stamp(self.duration)}")
                    self.analyze_btn.config(state="normal"); self.ai_btn.config(state="normal")
                    if self._pending_session:
                        session=self._pending_session; settings=session.get("settings",{})
                        self.items=session.get("items",[]); self.caption_words=session.get("caption_words",[])
                        self.caption_var.set(bool(settings.get("caption",False) and self.caption_words))
                        self.caption_check.config(state="normal" if self.caption_words else "disabled")
                        self._pending_session=None; self._refresh_items()
                        self.status.config(text="تم فتح المشروع واستعادة المقاطع والإعدادات المحفوظة.")
                    else:
                        self.status.config(text="اختر تحليل السكتات أو التفريغ الذكي، ثم راجع المقاطع قبل التصدير.")
                    self._draw_wave()
                elif kind=="analyzed":
                    self._set_busy(False); self._refresh_items(); self.progress.configure(value=100); self.progress_text.config(text="اكتمل تحليل الصمت")
                    self.export_btn.config(state="normal"); self.status.config(text=f"تم العثور على {data} مقطعًا. اختر صفًا ثم عاينه، أو انقر مرتين للتبديل بين القص والإبقاء.")
                elif kind=="transcribed":
                    self._set_busy(False); self._refresh_items(); self.progress.configure(value=100); self.progress_text.config(text="اكتمل تفريغ Whisper")
                    self.caption_check.config(state="normal" if self.caption_words else "disabled")
                    self.export_btn.config(state="normal" if self.items or self.caption_words else "disabled")
                    self.status.config(text=f"تم تفريغ {len(self.caption_words)} كلمة؛ ظهرت {data[1]} إعادة محتملة. فعّل الكابتشن لإضافته للفيديو.")
                elif kind=="exported":
                    self._set_busy(False); self.progress.configure(value=100); self.progress_text.config(text="اكتمل التصدير")
                    out_path,srt_path=data
                    self.status.config(text=f"تم حفظ الملف: {out_path}"+(f" · الكابتشن: {srt_path}" if srt_path else ""))
                    messagebox.showinfo("اكتمل التصدير",f"تم حفظ الملف المنظّف بنجاح:\n{out_path}"+(f"\n\nالكابتشن العربي: {srt_path}" if srt_path else ""))
                elif kind=="error":
                    self._set_busy(False); self.status.config(text="توقف الإجراء بسبب خطأ."); messagebox.showerror("تعذر إكمال العملية",data)
        except queue.Empty: pass
        self.root.after(80,self._poll)

    @staticmethod
    def _stamp(seconds):
        s=max(0,int(seconds)); return f"{s//60:02d}:{s%60:02d}"

    @staticmethod
    def _no_window():
        return getattr(subprocess,"CREATE_NO_WINDOW",0)


def main():
    if "--self-check" in sys.argv:
        result=[]
        try:
            result.append(f"ffmpeg={find_binary('ffmpeg') or 'missing'}")
            result.append(f"ffprobe={find_binary('ffprobe') or 'missing'}")
            result.append(f"ffplay={find_binary('ffplay') or 'missing'}")
            model_path=cached_model()
            result.append(f"model={model_path or 'missing'}")
            if not model_path: raise RuntimeError("Whisper model not found")
            from faster_whisper import WhisperModel
            model=WhisperModel(model_path,device="cpu",compute_type="int8",cpu_threads=2)
            temp_wav=Path(tempfile.gettempdir())/"nafas_whisper_self_check.wav"
            with wave.open(str(temp_wav),"wb") as wav_file:
                wav_file.setnchannels(1); wav_file.setsampwidth(2); wav_file.setframerate(16000)
                wav_file.writeframes(b"\0"*32000)
            segments,_=model.transcribe(str(temp_wav),language="ar",vad_filter=False,beam_size=1)
            list(segments)
            temp_wav.unlink(missing_ok=True)
            result.append("whisper_inference=ok")
            code=0
        except Exception as e:
            result.append(f"error={type(e).__name__}: {e}")
            code=1
        report=Path(tempfile.gettempdir())/"nafas_self_check.txt"
        report.write_text("\n".join(result)+"\n",encoding="utf-8")
        raise SystemExit(code)
    root=tk.Tk()
    NafasStudio(root)
    root.mainloop()


if __name__=="__main__":
    main()
