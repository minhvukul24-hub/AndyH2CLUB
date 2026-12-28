"""AndyH2CLUB - tải và dọn thư viện nhạc. Mã nguồn mở (MIT), không cần key."""
import time, json, os, re, shutil, subprocess, sys, threading, queue, unicodedata, html, base64
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

VERSION = "3.3.0"
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))   # nơi chứa file kèm trong exe
os.environ["PATH"] = str(RES) + os.pathsep + os.environ.get("PATH", "")
if sys.stdout is None: sys.stdout = open(os.devnull, "w")    # exe không có cửa sổ cmd
if sys.stderr is None: sys.stderr = open(os.devnull, "w")
AUDIO = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg"}
DATA = Path.home() / ".andyh2club.json"
FLAGS = (getattr(subprocess, "CREATE_NO_WINDOW", 0)          # không hiện cmd, nhường CPU cho giao diện
         | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
WEAK = (os.cpu_count() or 2) <= 4
AUTO_SPEED = "Nhẹ" if WEAK else "Chuẩn"
JUNK = "Fix, Rmx, Remaster, Remastered, Tune"
LINK = re.compile(r"https?://[^\s\"'<>]+")

def load():
    try: return json.loads(DATA.read_text(encoding="utf-8"))
    except Exception: return {"history": [], "undo": []}

def songs(folder):
    if not str(folder).strip() or not Path(folder).is_dir():
        raise ValueError("Hãy chọn thư mục nhạc hợp lệ.")
    return sorted(p for p in Path(folder).rglob("*")
                  if p.suffix.lower() in AUDIO and not {"_Trung", "_DoiNhip"} & set(p.parts))

def plain(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c))

def clean_name(stem, words):
    out = stem
    for w in filter(None, (plain(x.strip()) for x in words.split(","))):
        low = plain(unicodedata.normalize("NFC", out))
        out = unicodedata.normalize("NFC", out)
        for m in reversed(list(re.finditer(rf"(?<!\w){re.escape(w)}(?!\w)", low))):
            out = out[:m.start()] + out[m.end():]
    out = re.sub(r"\(\s*\)|\[\s*\]", "", out)
    return re.sub(r"\s+", " ", out).strip(" -_") or stem

def free_path(p):
    q, i = p, 2
    while q.exists():
        q = p.with_name(f"{p.stem} ({i}){p.suffix}"); i += 1
    return q

CACHE_FILE = Path.home() / ".andyh2club_bpm.json"
try: CACHE = json.loads(CACHE_FILE.read_text())
except Exception: CACHE = {}
SPEEDS = {"Nhẹ": 1, "Chuẩn": 2, "Turbo": max(2, min(8, os.cpu_count() or 2))}

def bpm_of(path):
    """Nhớ kết quả theo dung lượng và giờ sửa file, nên đổi tên không phải đo lại."""
    st = Path(path).stat(); key = f"{st.st_size}:{st.st_mtime_ns}"
    if key not in CACHE: CACHE[key] = measure_bpm(path)
    return CACHE[key]

def measure_bpm(path):
    """Đo BPM bằng FFmpeg + NumPy (tự tương quan trên đường năng lượng)."""
    import numpy as np
    sr, hop = 11025, 128
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-t", "120", "-ac", "1",
                          "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True,
                         creationflags=FLAGS).stdout
    y = np.frombuffer(raw, np.float32)
    if len(y) < sr * 8: return 0
    frames = np.lib.stride_tricks.sliding_window_view(y, 512)[::hop]
    mag = np.log1p(10 * np.abs(np.fft.rfft(frames * np.hanning(512))))
    env = np.maximum(np.diff(mag, axis=0), 0).sum(axis=1)
    env -= env.mean()
    ac = np.fft.irfft(np.abs(np.fft.rfft(env, 2 * len(env))) ** 2)[:len(env)]
    fps = sr / hop
    bpms = np.arange(70, 180.5, 0.5)
    score = sum(np.interp(60 * fps / bpms * k, np.arange(len(ac)), ac) for k in (1, 2, 4))
    return round(float(bpms[score.argmax()])) if score.max() > 0 else 0

def key_of(path):
    """Tông nhạc theo mã Camelot (ước lượng), dùng để mix hòa âm."""
    st = Path(path).stat(); ck = f"k:{st.st_size}:{st.st_mtime_ns}"
    if ck in CACHE: return CACHE[ck]
    import numpy as np
    sr, size = 11025, 8192
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-t", "180", "-ac", "1",
                          "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True,
                         creationflags=FLAGS).stdout
    y = np.frombuffer(raw, np.float32)
    key = ""
    if len(y) >= size:
        frames = np.lib.stride_tricks.sliding_window_view(y, size)[::size // 2]
        mag = np.abs(np.fft.rfft(frames * np.hanning(size))).sum(0)
        hz = np.fft.rfftfreq(size, 1 / sr)
        use = (hz >= 55) & (hz <= 2000)
        pc = np.round(69 + 12 * np.log2(hz[use] / 440)).astype(int) % 12
        chroma = np.bincount(pc, mag[use], 12)
        if chroma.std() > 0:
            major = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
            minor = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
            _, root, mode = max((np.corrcoef(chroma, np.roll(prof, i))[0, 1], i, m)
                                for m, prof in (("B", major), ("A", minor)) for i in range(12))
            rel = root if mode == "B" else (root + 3) % 12
            key = f"{(rel * 7 + 7) % 12 + 1}{mode}"
    CACHE[ck] = key
    return key

# (dòng nhạc, từ khóa, màu trên rekordbox). Xếp dòng cụ thể trước dòng chung.
GENRES = [("Vinahouse", "vinahouse|vina house|viet ?mix", "FF0000"),
    ("Tech House", "tech ?house", "FFA500"), ("Deep House", "deep ?house", "0000FF"),
    ("Afro House", "afro", "FFFF00"), ("Future House", "future ?house", "25FDE9"),
    ("Bass House", "bass ?house", "660099"), ("Hardstyle", "hardstyle", "FF007F"),
    ("Techno", "techno", "660099"), ("Trance", "trance|psy", "25FDE9"),
    ("Big Room", "big ?room", "FF007F"), ("Drum & Bass", "drum ?(and|&|n) ?bass|dnb", "00FF00"),
    ("Dubstep", "dubstep", "00FF00"), ("Trap", "trap", "660099"),
    ("Hip Hop", "hip ?hop|rap", "FFA500"), ("House", "house", "0000FF")]

def genre_of(path):
    """Chỉ dựa vào tag thể loại, rồi đến tên file. Không có căn cứ thì là Open."""
    try:
        import mutagen
        tag = " ".join((mutagen.File(path, easy=True) or {}).get("genre", []))
    except Exception:
        tag = ""
    for text in (tag, path.stem):
        low = plain(text).replace("_", " ")
        for name, words, color in GENRES:
            if re.search(rf"(?<![a-z])(?:{words})(?![a-z])", low): return name, color
    return "Open", None

BANDS = [("Bass", "#2f6bff"), ("Mid", "#ff9a2e"), ("Treble", "#f5f5f5")]

def waveform(path, cols=2400):
    """Mảng (cột, 3): độ mạnh bass < 200 Hz, mid < 2500 Hz và treble, từ 0 đến 1."""
    import numpy as np
    sr, size, hop = 22050, 1024, 512
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True,
                         creationflags=FLAGS).stdout
    y = np.frombuffer(raw, np.float32)
    if len(y) < size * 4: raise ValueError("bài quá ngắn")
    frames = np.lib.stride_tricks.sliding_window_view(y, size)[::hop]
    win, hz = np.hanning(size), np.fft.rfftfreq(size, 1 / sr)
    masks = (hz < 200, (hz >= 200) & (hz < 2500), hz >= 2500)
    out = []
    for i in range(0, len(frames), 2048):
        power = np.abs(np.fft.rfft(frames[i:i + 2048] * win)) ** 2
        out.append(np.stack([np.sqrt(power[:, m].sum(1)) for m in masks], 1))
    a = np.concatenate(out)
    a = np.array([c.max(0) for c in np.array_split(a, min(cols, len(a)))])
    return a / (a.max() or 1)

def find_cues(path):
    """Trả về (bpm, phách đầu, thời lượng, [(tên, giây)]) theo lưới nhịp và độ mạnh tiếng bass."""
    import numpy as np
    sr, hop, size = 11025, 128, 512
    rough = bpm_of(path)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True,
                         creationflags=FLAGS).stdout
    y = np.frombuffer(raw, np.float32)
    if not rough or len(y) < sr * 30: raise ValueError("bài quá ngắn hoặc không đo được nhịp")
    win = np.hanning(size)
    frames = np.lib.stride_tricks.sliding_window_view(y, size)[::hop]
    env, bass, prev = [], [], None
    for i in range(0, len(frames), 4096):          # chia khối để đỡ tốn RAM
        mag = np.abs(np.fft.rfft(frames[i:i + 4096] * win))
        lg = np.log1p(10 * mag)
        env.append(np.maximum(np.diff(lg, axis=0, prepend=lg[:1] if prev is None else prev), 0).sum(1))
        bass.append(np.sqrt((mag[:, 1:10] ** 2).mean(1))); prev = lg[-1:]
    env, bass = np.concatenate(env), np.concatenate(bass)
    fps, t = sr / hop, np.arange(len(env))
    def comb(bpm):
        step = 60 * fps / bpm
        grid = np.arange(int((len(env) - step) / step))[:, None] * step + np.arange(0, step)[None, :]
        score = np.interp(grid, t, env).sum(0)
        return score.max() / len(grid), int(score.argmax())
    bpm = max(np.arange(rough - 1, rough + 1.01, 0.02), key=lambda b: comb(b)[0])
    beat = 60 / bpm
    first = ((comb(bpm)[1] * hop + size / 2) / sr) % beat
    if first > 0.9 * beat: first = max(0.0, first - beat)   # phách nằm ngay đầu bài
    times = np.arange(first, len(y) / sr - beat, beat)
    level = np.array([bass[int(a * fps):int((a + beat) * fps)].mean() for a in times])
    jump = np.zeros(len(level))
    for i in range(8, len(level) - 8):
        jump[i] = level[i:i + 8].mean() - level[i - 8:i].mean()
    edge = np.diff(level, prepend=level[0]) ** 2                  # chỗ bass bật/tắt đột ngột
    down = max(range(4), key=lambda k: edge[k::4].sum())   # phách đầu ô nhịp
    bars = np.arange(down, len(level), 4)
    limit = 0.25 * np.percentile(level, 90)
    picked = []
    for i in sorted(bars, key=lambda i: -abs(jump[i])):
        if abs(jump[i]) > limit and all(abs(i - j) >= 32 for j in picked): picked.append(i)
    picked.sort()
    cues, drops, breaks = [("Intro", float(times[down]))], 0, 0
    for i in picked:
        if jump[i] > 0: drops += 1; name = f"Drop {drops}"
        else: breaks += 1; name = f"Break {breaks}"
        cues.append((name, float(times[i])))
    if len(cues) > 1 and cues[-1][0].startswith("Break"): cues[-1] = ("Outro", cues[-1][1])
    return float(bpm), float(times[down]), len(y) / sr, cues[:8]

def rekordbox_xml(tracks, out):
    """tracks: [(Path, bpm, phách đầu, thời lượng, cues)]"""
    import xml.etree.ElementTree as ET
    from urllib.parse import quote
    root = ET.Element("DJ_PLAYLISTS", Version="1.0.0")
    ET.SubElement(root, "PRODUCT", Name="AndyH2CLUB", Version=VERSION, Company="AndyH2CLUB")
    col = ET.SubElement(root, "COLLECTION", Entries=str(len(tracks)))
    lists = ET.SubElement(ET.SubElement(root, "PLAYLISTS"), "NODE", Type="0", Name="ROOT", Count="1")
    pl = ET.SubElement(lists, "NODE", Name="AndyH2CLUB Cue", Type="1", KeyType="0", Entries=str(len(tracks)))
    colors = {"I": (40, 226, 20), "D": (230, 40, 40), "B": (48, 90, 255), "O": (224, 100, 27)}
    for n, (p, bpm, start, length, cues) in enumerate(tracks, 1):
        tr = ET.SubElement(col, "TRACK", TrackID=str(n), Name=p.stem, TotalTime=str(int(length)),
                           AverageBpm=f"{bpm:.2f}",
                           Location="file://localhost/" + quote(p.resolve().as_posix().lstrip("/"), safe="/:"))
        genre, color = genre_of(p)
        tr.set("Genre", genre)
        key = key_of(p)
        if key: tr.set("Tonality", key)
        if color: tr.set("Colour", "0x" + color)
        ET.SubElement(tr, "TEMPO", Inizio=f"{start:.3f}", Bpm=f"{bpm:.2f}", Metro="4/4", Battito="1")
        for num, (name, sec) in enumerate(cues):
            r, g, b = colors[name[0]]
            ET.SubElement(tr, "POSITION_MARK", Name=name, Type="0", Start=f"{sec:.3f}", Num=str(num),
                          Red=str(r), Green=str(g), Blue=str(b))
            ET.SubElement(tr, "POSITION_MARK", Name=name, Type="0", Start=f"{sec:.3f}", Num="-1")
        ET.SubElement(pl, "TRACK", Key=str(n))
    ET.ElementTree(root).write(out, encoding="UTF-8", xml_declaration=True)

def stretch(src, dst, ratio):
    """Đổi tốc độ, giữ nguyên cao độ."""
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-i", str(src), "-vn", "-filter:a",
                    f"atempo={ratio:.6f}", "-b:a", "320k", str(dst)], check=True, capture_output=True,
                   creationflags=FLAGS)

def unzip(src, dest):
    """Chỉ lấy file nhạc, bỏ đường dẫn bên trong để không ghi ra ngoài thư mục."""
    import zipfile
    n = 0
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            name = re.sub(r'[<>:"|?*]', "_", info.filename.replace("\\", "/").rsplit("/", 1)[-1])
            if Path(name).suffix.lower() in AUDIO and not name.startswith("._"):
                with z.open(info) as a, open(free_path(Path(dest) / name), "wb") as b:
                    shutil.copyfileobj(a, b)
                n += 1
    return n

def mediafire(url, dest):
    import requests
    page = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
    m = re.search(r'data-scrambled-url="([^"]+)"', page)
    if m: direct = base64.b64decode(m[1]).decode()
    else:
        m = re.search(r'href="(https?://download[^"]+)"', page)
        if not m: raise RuntimeError("Không tìm thấy file (link hỏng hoặc là thư mục).")
        direct = html.unescape(m[1])
    with requests.get(direct, stream=True, timeout=60) as r:
        r.raise_for_status()
        from urllib.parse import unquote
        name = re.sub(r'[<>:"/\\|?*]', "_", unquote(direct.split("?")[0].rsplit("/", 1)[-1]))
        target = Path(dest) / name
        if target.exists(): return
        part = target.with_name(target.name + ".part")
        with open(part, "wb") as f:
            for chunk in r.iter_content(1 << 16): f.write(chunk)
        part.replace(target)

def download(url, dest):
    if "mediafire.com" in url: return mediafire(url, dest)
    if "drive.google.com" in url:
        import gdown
        if "/folders/" in url: ok = gdown.download_folder(url, output=str(dest), quiet=True)
        else:
            m = re.search(r"(?:/d/|[?&]id=)([\w-]+)", url)
            ok = m and gdown.download(id=m[1], output=str(dest) + os.sep, quiet=True)
        if not ok: raise RuntimeError("Drive từ chối (hết lượt hoặc không công khai).")
        return
    import yt_dlp   # Facebook, SoundCloud, YouTube...
    opts = {"format": "bestaudio/best", "outtmpl": str(Path(dest) / "%(title).120s.%(ext)s"),
            "windowsfilenames": True, "quiet": True,
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                "preferredquality": "0"}]}
    with yt_dlp.YoutubeDL(opts) as y: y.download([url])

BG, CARD = ("#ffffff", "#1c1c1e"), ("#f5f5f7", "#2a2a2d")
TEXT, LINE, HOVER = ("#1d1d1f", "#f5f5f7"), ("#e3e3e8", "#3a3a3e"), ("#e8e8ed", "#38383c")
ACCENTS = {"Xanh": "#0a7aff", "Tím": "#9d5cd6", "Đỏ": "#e5484d", "Vàng": "#c8963c"}
GOLD, DIM = ACCENTS.get(load().get("accent"), "#0a7aff"), "#86868b"
SIDE, S_TEXT, S_HOVER = ("#ececef", "#252528"), ("#1d1d1f", "#f5f5f7"), ("#dddde2", "#37373b")
ICONS = dict(zip(("Tổng quan", "Tải xuống", "Dò nhịp", "Đổi nhịp", "Dạng sóng", "Auto cue", "Phân loại",
                  "Dọn tên", "Công cụ", "Lịch sử", "Giới thiệu"),
                 ("⌂", "↓", "♩", "⇄", "≈", "◉", "▤", "✎", "⚙", "↺", "ⓘ")))
UI = "Segoe UI Variable Text" if sys.platform == "win32" and sys.getwindowsversion().build >= 22000 else "Segoe UI"
THEMES = {"Tối": "dark", "Sáng": "light", "Theo máy": "system"}
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND = (TkinterDnD.DnDWrapper,)
except ImportError:
    DND = ()

ABOUT = """ANDYH2CLUB – TRỢ THỦ DÀNH CHO DJ

Phần mềm giúp DJ tải, sắp xếp và xử lý thư viện nhạc trên Windows, tiết kiệm thời gian chuẩn bị.

TÍNH NĂNG NỔI BẬT
•  Tải xuống: dán link hoặc bài viết có link MediaFire, Google Drive, Facebook, SoundCloud; chọn thư mục lưu, theo dõi tiến trình, dừng khi cần.
•  Dò nhịp: đo BPM, ghi vào tên bài, xếp thư mục theo nhịp.
•  Đổi nhịp: tạo bản sao ở BPM mới, giữ nguyên cao độ.
•  Dọn tên: bỏ chữ thừa trong tên file, có xem trước và hoàn tác.
•  Dò tông: mã Camelot (ước lượng) để mix hòa âm, đưa vào XML rekordbox.
•  Auto cue: đặt sẵn điểm cue, xuất XML cho rekordbox.
•  Phân loại: phân dòng, gắn màu; không rõ thì ghi Open.
•  Dạng sóng: xem bass, mid, treble theo màu kèm điểm cue.
•  Kéo thả file, ZIP, thư mục; chế độ nền Tối, Sáng.
•  Tổng quan, xử lý nhiều bài cùng lúc, 3 chế độ tốc độ, 4 màu chủ đạo.
•  Công cụ: tìm bài trùng, xem bitrate, giải nén ZIP.
•  Lịch sử: xem lại các link đã tải.

TỐI ƯU CÔNG VIỆC, BỨT PHÁ ĐAM MÊ, LÀM CHỦ ÂM NHẠC!
MADE FOR DJ – DEVELOPED BY ANDYH2CLUB

Chỉ tải và chia sẻ nhạc mà bạn có quyền sử dụng. Phần mềm không liên kết với Facebook, Google, MediaFire hay SoundCloud."""

class App(ctk.CTk, *DND):
    def __init__(self):
        super().__init__(fg_color=BG)
        ctk.set_appearance_mode(THEMES.get(load().get("theme"), "dark"))
        self.title("AndyH2CLUB"); self.geometry("1080x780"); self.minsize(900, 700)
        self.data, self.q, self.busy = load(), queue.Queue(), False
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.grid_columnconfigure(1, weight=1); self.grid_rowconfigure(0, weight=1)
        side = ctk.CTkFrame(self, width=200, corner_radius=0, fg_color=SIDE)
        side.grid(row=0, column=0, sticky="ns"); side.pack_propagate(False)
        self.mac = self.data.get("mac_buttons", True)
        if self.mac: self.traffic_lights(side)
        logo = next((RES / n for n in ("logo.jpg", "logo.jpeg", "logo.png") if (RES / n).exists()), None)
        if logo:
            from PIL import Image
            img = Image.open(logo).convert("RGB")
            img = img.crop(img.convert("L").point(lambda v: 255 if v > 60 else 0).getbbox())
            mask = img.convert("L")
            light, night = (Image.new("RGBA", img.size, c) for c in ("#1d1d1f", "#f5f5f7"))
            light.putalpha(mask); night.putalpha(mask)
            size = (132, int(132 * img.height / img.width))
            ctk.CTkLabel(side, text="", image=ctk.CTkImage(light, night, size=size)).pack(pady=(6 if self.mac else 20, 4))
        self.label(side, "AndyH2CLUB", 18, S_TEXT, True).pack()
        self.label(side, "ALL IN ONE FOR DJ", 11, GOLD, True).pack(pady=(0, 20))
        self.side, self.pages, self.navs = side, {}, {}
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=24, pady=18)
        row = ctk.CTkFrame(main, fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE); row.pack(fill="x")
        self.folder = tk.StringVar(value=self.data.get("folder", str(Path.home() / "Music")))
        self.label(row, "Thư mục nhạc", 13, DIM).pack(side="left", padx=14)
        ctk.CTkEntry(row, textvariable=self.folder, border_width=0, fg_color=BG, height=34
                     ).pack(side="left", fill="x", expand=True, pady=10)
        ctk.CTkButton(row, text="Chọn thư mục", command=self.pick, text_color=TEXT, width=120, height=34,
                      fg_color=HOVER, hover_color=LINE, corner_radius=12).pack(side="left", padx=10)
        self.count = self.label(row, "", 13, GOLD, True)
        self.count.pack(side="left", padx=(4, 16))
        bottom = ctk.CTkFrame(main, fg_color="transparent"); bottom.pack(side="bottom", fill="x")
        bar = ctk.CTkFrame(bottom, fg_color="transparent"); bar.pack(fill="x", pady=8)
        self.bar = ctk.CTkProgressBar(bar, progress_color=TEXT, fg_color=LINE, height=3, corner_radius=0)
        self.bar.pack(side="left", fill="x", expand=True); self.bar.set(0)
        ctk.CTkButton(bar, text="Dừng", text_color=TEXT, width=80, command=self.stop.set, fg_color="transparent",
                      border_width=1, border_color=LINE, hover_color=HOVER, corner_radius=12).pack(side="left", padx=(12, 0))
        self.log = ctk.CTkTextbox(bottom, height=100, fg_color=CARD, text_color=DIM,
                                  corner_radius=12, font=("Consolas", 12), border_width=1, border_color=LINE, state="disabled")
        self.log.pack(fill="x")
        self.body = ctk.CTkFrame(main, fg_color="transparent")
        self.body.pack(fill="both", expand=True, pady=(18, 0))

        t = self.tab("Tổng quan", "Thư viện của bạn trong một màn hình.")
        cards = ctk.CTkFrame(t, fg_color="transparent"); cards.pack(fill="x")
        self.stats = []
        for i, title in enumerate(("Số bài", "Đã có BPM", "Dung lượng")):
            card = ctk.CTkFrame(cards, fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE)
            card.grid(row=0, column=i, sticky="ew", padx=(0, 8)); cards.grid_columnconfigure(i, weight=1)
            value = self.label(card, "0", 34, TEXT, True); value.pack(anchor="w", padx=16, pady=(12, 0))
            self.label(card, title, 12, DIM).pack(anchor="w", padx=16, pady=(0, 12))
            self.stats.append(value)
        self.label(t, "Phân bố BPM (bài đã dò nhịp)", 13, DIM).pack(anchor="w", pady=(10, 2))
        self.chart = tk.Canvas(t, height=90, highlightthickness=0)
        self.chart.pack(fill="x", pady=(0, 6))
        self.bpms = []
        self.chart.bind("<Configure>", lambda e: self.later("chart", self.draw_chart))
        self.button(t, "Chuẩn bị set: dò nhịp + tông + phân dòng + cue", self.do_prepare)
        self.button(t, "Tải nhạc mới", lambda: self.show("Tải xuống"), False)
        opts = ctk.CTkFrame(t, fg_color="transparent"); opts.pack(fill="x")
        for title, key, values, default in (("Chế độ tốc độ", "speed", SPEEDS, AUTO_SPEED),
                                            ("Màu chủ đạo (đổi sau khi mở lại)", "accent", ACCENTS, "Xanh")):
            col = ctk.CTkFrame(opts, fg_color="transparent"); col.pack(side="left", padx=(0, 32))
            self.label(col, title, 13, DIM).pack(anchor="w", pady=(8, 2))
            seg = ctk.CTkSegmentedButton(col, values=list(values), text_color=TEXT, fg_color=HOVER,
                                         unselected_color=HOVER, unselected_hover_color=LINE, selected_color=GOLD, selected_hover_color=GOLD,
                                         command=lambda v, k=key: (self.data.update({k: v}), self.save()))
            seg.set(self.data.get(key, default)); seg.pack(anchor="w")
        t = self.tab("Tải xuống", "Dán link hoặc cả bài viết (MediaFire, Drive, Facebook, SoundCloud).")
        self.button(t, "Bắt đầu tải", self.do_download).pack_configure(side="bottom")
        self.links = self.box(t)
        t = self.tab("Dò nhịp", "Đo BPM và đổi tên thành “140 - Tên bài”.")
        self.sort = tk.BooleanVar()
        ctk.CTkSwitch(t, text="Xếp bài vào thư mục theo nhịp (ví dụ: 120-129 BPM)", variable=self.sort,
                      progress_color=GOLD).pack(anchor="w", pady=8)
        self.button(t, "Bắt đầu dò nhịp", self.do_bpm)
        t = self.tab("Đổi nhịp", "Tạo bản sao ở nhịp mới, giữ nguyên cao độ. File gốc không đổi.")
        self.target = tk.StringVar(value="128")
        self.label(t, "BPM muốn đổi sang", 13, DIM).pack(anchor="w")
        ctk.CTkEntry(t, textvariable=self.target, height=40, width=140, fg_color=CARD,
                     border_color=LINE, corner_radius=12).pack(anchor="w", pady=(2, 10))
        self.button(t, "Chọn bài và đổi nhịp", self.do_stretch)
        t = self.tab("Dạng sóng", "Xem bass, mid, treble và các điểm cue của một bài. Bấm lên sóng để xem thời gian.")
        self.button(t, "Chọn bài", self.do_wave)
        self.info = self.label(t, "Chưa chọn bài.", 13, DIM); self.info.pack(anchor="w", pady=4)
        key = ctk.CTkFrame(t, fg_color="transparent"); key.pack(anchor="w")
        for name, color in BANDS:
            self.label(key, f"■ {name}", 13, color).pack(side="left", padx=(0, 16))
        self.canvas = tk.Canvas(t, bg="#000000", highlightthickness=1, highlightbackground="#262626", height=200)
        self.canvas.pack(fill="both", expand=True, pady=(6, 0))
        self.wave = None
        self.canvas.bind("<Configure>", lambda e: self.later("wave", self.draw_wave))
        self.canvas.bind("<Button-1>", self.seek)
        t = self.tab("Auto cue", "Tìm Intro, Drop, Break, Outro và xuất file XML cho rekordbox. File nhạc không bị sửa.")
        self.button(t, "Tạo cue cho cả thư mục", self.do_cue)
        self.button(t, "Chuẩn bị set: dò nhịp + tông + phân dòng + cue", self.do_prepare, False)
        t = self.tab("Phân loại", "Phân dòng và gắn màu theo tag hoặc tên bài. Không rõ thì ghi Open.")
        self.group = tk.BooleanVar()
        ctk.CTkSwitch(t, text="Xếp bài vào thư mục theo dòng nhạc", variable=self.group,
                      progress_color=GOLD).pack(anchor="w", pady=8)
        self.button(t, "Phân tích thư mục", self.do_genre)
        self.result = self.box(t); self.result.configure(state="disabled", fg_color="#000000")
        t = self.tab("Dọn tên", "Chữ cần bỏ khỏi tên bài, cách nhau bằng dấu phẩy.")
        self.words = tk.StringVar(value=self.data.get("words", JUNK))
        ctk.CTkEntry(t, textvariable=self.words, height=40, fg_color=CARD, border_color=LINE, corner_radius=12).pack(fill="x", pady=(0, 8))
        self.button(t, "Xem trước và đổi tên", self.do_clean)
        self.button(t, "Hoàn tác lần đổi tên gần nhất", self.do_undo, False)
        self.button(t, "Xóa tag và ảnh bìa (không hoàn tác được)", self.do_tags, False)
        t = self.tab("Công cụ", "Bài trùng tên được chuyển vào thư mục _Trung, không xóa.")
        self.button(t, "Tìm bài trùng", self.do_dupes)
        self.button(t, "Kiểm tra bitrate", self.do_quality, False)
        self.button(t, "Giải nén file ZIP nhạc", self.do_unzip, False)
        t = self.tab("Lịch sử", "Các link đã xử lý, mới nhất ở trên.")
        self.hist = self.box(t); self.show_history()
        t = self.tab("Giới thiệu", f"Phiên bản {VERSION}")
        about = self.box(t)
        about.insert("end", ABOUT); about.configure(state="disabled", wrap="word")
        self.button(t, "Mở thư mục nhạc", self.open_folder, False)
        self.mac_var = tk.BooleanVar(value=self.mac)
        ctk.CTkSwitch(t, text="Ba nút kiểu macOS (đổi sau khi mở lại)", variable=self.mac_var, progress_color=GOLD,
                      command=lambda: (self.data.update(mac_buttons=self.mac_var.get()), self.save())
                      ).pack(anchor="w", pady=6)
        if (RES / "icon.ico").exists(): self.iconbitmap(str(RES / "icon.ico"))
        if not shutil.which("ffmpeg"): self.say("Chưa có FFmpeg: chưa tải được từ Facebook/SoundCloud.")
        self.show("Tổng quan")
        self.label(side, f"VERSION {VERSION}", 10, DIM).pack(side="bottom", pady=16)
        theme = ctk.CTkSegmentedButton(side, values=list(THEMES), command=self.set_theme,
                                       fg_color=S_HOVER, unselected_color=S_HOVER, unselected_hover_color=SIDE, selected_color=GOLD,
                                       selected_hover_color=GOLD, text_color=S_TEXT)
        theme.set(self.data.get("theme", "Tối")); theme.pack(side="bottom", padx=10)
        if DND:
            try:
                self.TkdndVersion = TkinterDnD._require(self); self.enable_drop(self)
            except (RuntimeError, tk.TclError) as e:
                self.say(f"Không bật được kéo thả: {e}")
        else:
            self.say("Chưa cài tkinterdnd2 nên chưa kéo thả được.")
        self.recount()
        self.after(300, self.title_bar)
        if self.mac: self.after(400, self.hide_caption)
        self.after(100, self.poll)

    def later(self, key, fn, ms=120):
        """Gộp nhiều lần gọi liên tiếp (khi kéo cỡ cửa sổ) thành một lần vẽ."""
        jobs = self.__dict__.setdefault("jobs", {})
        if key in jobs: self.after_cancel(jobs[key])
        jobs[key] = self.after(ms, fn)

    def set_theme(self, name):
        ctk.set_appearance_mode(THEMES[name]); self.data["theme"] = name; self.save()
        self.draw_chart(); self.after(200, self.title_bar)
        if self.mac:
            self.lights.configure(bg=SIDE[ctk.get_appearance_mode() == "Dark"])
            self.after(300, self.hide_caption)

    def traffic_lights(self, side):
        k = ctk.ScalingTracker.get_widget_scaling(self)
        dark = ctk.get_appearance_mode() == "Dark"
        c = self.lights = tk.Canvas(side, width=int(76 * k), height=int(26 * k), highlightthickness=0, bg=SIDE[dark])
        c.pack(anchor="w", padx=10, pady=(8, 0))
        for i, (color, sign, cmd) in enumerate((("#ff5f57", "×", self.destroy), ("#febc2e", "−", self.iconify),
                                                ("#28c840", "+", self.zoom))):
            x, tag = (6 + i * 22) * k, f"b{i}"
            c.create_oval(x, 6 * k, x + 13 * k, 19 * k, fill=color, width=0, tags=tag)
            c.create_text(x + 6.5 * k, 12 * k, text=sign, fill="#4d2a00", font=("Segoe UI", 9, "bold"),
                          state="hidden", tags=(tag, "sign"))
            c.tag_bind(tag, "<ButtonRelease-1>", lambda e, f=cmd: self.after(50, f))
        c.bind("<Enter>", lambda e: c.itemconfigure("sign", state="normal"))
        c.bind("<Leave>", lambda e: c.itemconfigure("sign", state="hidden"))
        side.bind("<ButtonPress-1>", self.drag_start); side.bind("<B1-Motion>", self.drag)
        side.bind("<Double-Button-1>", lambda e: self.zoom())

    def zoom(self):
        try: self.state("normal" if self.state() == "zoomed" else "zoomed")
        except tk.TclError: self.attributes("-zoomed", not self.attributes("-zoomed"))

    def drag_start(self, e):
        self.grab = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())

    def drag(self, e):
        if sys.platform == "win32" and getattr(self, "grab", None):
            import ctypes          # giao việc kéo cho Windows: mượt và có Snap
            u = ctypes.windll.user32
            self.grab = None
            u.ReleaseCapture()
            u.PostMessageW(u.GetParent(self.winfo_id()), 0x0112, 0xF012, 0)   # WM_SYSCOMMAND, SC_MOVE
        elif self.state() != "zoomed" and getattr(self, "grab", None):
            self.geometry(f"+{e.x_root - self.grab[0]}+{e.y_root - self.grab[1]}")

    def hide_caption(self):
        """Chỉ bỏ thanh tiêu đề, giữ viền kéo cỡ và biểu tượng trên taskbar."""
        if sys.platform != "win32": return
        import ctypes
        u = ctypes.windll.user32
        hwnd = u.GetParent(self.winfo_id())
        u.SetWindowLongW(hwnd, -16, u.GetWindowLongW(hwnd, -16) & ~0x00C00000)   # bỏ WS_CAPTION
        u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x27)

    def title_bar(self):
        """Windows 11: tô thanh tiêu đề cùng màu nền cho liền khối kiểu macOS."""
        if sys.platform != "win32": return
        try:
            import ctypes
            color = BG[ctk.get_appearance_mode() == "Dark"]
            ref = ctypes.c_int(int(color[5:7] + color[3:5] + color[1:3], 16))   # BGR
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(ref), 4)
        except (OSError, AttributeError):
            pass

    def draw_chart(self):
        c, dark = self.chart, ctk.get_appearance_mode() == "Dark"
        c.delete("all"); c.configure(bg=CARD[dark])
        w, h = c.winfo_width(), c.winfo_height()
        marks = range(70, 180, 10)
        counts = [sum(m <= b < m + 10 or (m == 170 and b == 180) for b in self.bpms) for m in marks]
        step, top = w / len(counts), max(counts) or 1
        for i, (m, n) in enumerate(zip(marks, counts)):
            x = i * step
            if n:
                y = h - 18 - n / top * (h - 36)
                c.create_rectangle(x + 8, y, x + step - 8, h - 18, fill=GOLD, width=0)
                c.create_text(x + step / 2, y - 8, text=n, fill=TEXT[dark])
            c.create_text(x + step / 2, h - 8, text=m, fill=DIM)

    def enable_drop(self, widget):
        try:
            widget.drop_target_register(DND_FILES); widget.dnd_bind("<<Drop>>", self.on_drop)
        except (AttributeError, tk.TclError):
            pass
        for child in widget.winfo_children(): self.enable_drop(child)

    def on_drop(self, event):
        if self.busy: return self.say("Đang chạy việc khác, hãy thả lại sau.")
        paths = [Path(p) for p in self.tk.splitlist(event.data)]
        dirs = [p for p in paths if p.is_dir()]
        if dirs:
            self.folder.set(str(dirs[0])); self.recount(); return self.say(f"Đã chọn thư mục {dirs[0]}")
        for p in (p for p in paths if p.suffix.lower() == ".txt"):
            self.links.insert("end", p.read_text(encoding="utf-8", errors="ignore") + "\n"); self.show("Tải xuống")
        music = [p for p in paths if p.suffix.lower() in AUDIO]
        zips = [p for p in paths if p.suffix.lower() == ".zip"]
        dest = Path(self.folder.get().strip() or Path.home() / "Music")
        if music and self.pages["Dạng sóng"].winfo_ismapped(): return self.load_wave(music[0])
        if not music and not zips: return
        dest.mkdir(parents=True, exist_ok=True)
        def one(p):
            if p.suffix.lower() == ".zip": return f"đã lấy {unzip(p, dest)} bài"
            if p.parent.resolve() == dest.resolve(): return "đã có trong thư mục"
            shutil.copy2(p, free_path(dest / p.name)); return "đã chép vào thư mục nhạc"
        self.run(music + zips, one)

    def recount(self):
        folder = self.folder.get()
        def scan():
            try:
                files = songs(folder)
                size = sum(p.stat().st_size for p in files) / 1e9
            except (ValueError, OSError):
                files, size = [], 0
            self.q.put(lambda: self.show_count(files, size))
        threading.Thread(target=scan, daemon=True).start()

    def show_count(self, files, size):
        self.count.configure(text=f"{len(files)} BÀI")
        self.bpms = [int(m[1]) for p in files if (m := re.match(r"(\d{2,3}) - ", p.name))]
        done = len(self.bpms)
        self.draw_chart()
        for label, value in zip(self.stats, (len(files), done, f"{size:.1f} GB")):
            label.configure(text=str(value))
    def label(self, parent, text, size, color, bold=False):
        return ctk.CTkLabel(parent, text=text, text_color=color,
                            font=(UI, size, "bold" if bold else "normal"))
    def box(self, parent):
        b = ctk.CTkTextbox(parent, height=80, fg_color=CARD, corner_radius=12, border_width=1, border_color=LINE, font=("Segoe UI", 13))
        b.pack(fill="both", expand=True); return b
    def tab(self, name, hint):
        page = ctk.CTkFrame(self.body, fg_color="transparent"); self.pages[name] = page
        self.label(page, name, 28, TEXT, True).pack(anchor="w")
        self.label(page, hint, 13, DIM).pack(anchor="w", pady=(0, 12))
        nav = ctk.CTkButton(self.side, text=f"{ICONS[name]}   {name}", anchor="w", height=32, corner_radius=8,
                            font=(UI, 13), hover_color=S_HOVER, command=lambda: self.show(name))
        nav.pack(fill="x", padx=10, pady=1)
        self.navs[name] = nav
        return page
    def show(self, name):
        for key, page in self.pages.items():
            page.pack_forget()
            on = key == name
            self.navs[key].configure(fg_color=GOLD if on else "transparent",
                                     hover_color=GOLD if on else S_HOVER,
                                     text_color="#ffffff" if on else S_TEXT)
        self.pages[name].pack(fill="both", expand=True)
    def button(self, parent, text, cmd, main=True):
        b = ctk.CTkButton(parent, text=text, command=cmd, height=40 if main else 34, corner_radius=10,
                          fg_color=GOLD if main else CARD, text_color="#ffffff" if main else TEXT,
                          hover_color=GOLD if main else HOVER, font=(UI, 14 if main else 13, "bold"))
        b.pack(fill="x", pady=5); return b
    def open_folder(self):
        if Path(self.folder.get()).is_dir() and hasattr(os, "startfile"): os.startfile(self.folder.get())
        else: self.say("Thư mục chưa tồn tại.")
    def pick(self):
        d = filedialog.askdirectory()
        if d: self.folder.set(d); self.recount()
    def say(self, msg): self.q.put(msg)
    def save(self):
        DATA.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
    def show_history(self):
        self.hist.configure(state="normal"); self.hist.delete("1.0", "end")
        self.hist.insert("end", "\n".join(reversed(self.data["history"][-500:])) or "Chưa có link nào.")
        self.hist.configure(state="disabled")
    def poll(self):
        lines = []
        while not self.q.empty():
            item = self.q.get()
            if callable(item): item()
            else: lines.append(item)
        if lines:
            self.log.configure(state="normal"); self.log.insert("end", "\n".join(lines) + "\n")
            self.log.delete("1.0", "end-300l"); self.log.see("end"); self.log.configure(state="disabled")
        self.after(150, self.poll)

    def run(self, items, fn, fast=False, done=None):
        if self.busy: return self.say("Đang chạy việc khác.")
        self.busy = True; self.stop.clear(); self.bar.set(0)
        workers = SPEEDS.get(self.data.get("speed", AUTO_SPEED), 1) if fast else 1
        def task(x):
            if self.stop.is_set(): return
            label = x.name if isinstance(x, Path) else x
            try: self.say(f"{label}: {fn(x) or 'xong'}")
            except Exception as e: self.say(f"Lỗi {label}: {e}")
        def work():
            from concurrent.futures import ThreadPoolExecutor, as_completed
            start = time.time()
            with ThreadPoolExecutor(workers) as pool:
                for i, _ in enumerate(as_completed([pool.submit(task, x) for x in items]), 1):
                    self.after(0, self.bar.set, i / len(items))
            if done:
                try: done()
                except Exception as e: self.say(f"Lỗi ghi file: {e}")
            self.busy = False; self.say(f"Kết thúc sau {time.time() - start:.1f} giây.")
            self.after(0, self.finish)
        threading.Thread(target=work, daemon=True).start()
    def finish(self):
        self.data.update(folder=self.folder.get(), words=self.words.get())
        CACHE_FILE.write_text(json.dumps(CACHE.copy()))
        self.save(); self.show_history(); self.recount()

    def files(self):
        try: return songs(self.folder.get())
        except ValueError as e: messagebox.showwarning("AndyH2CLUB", str(e)); return []
    def rename(self, old, new):
        with self.lock:
            new = free_path(new); old.rename(new)
            self.data["undo"][-1].append([str(new), str(old)])
        return new

    def do_download(self):
        urls = list(dict.fromkeys(u.rstrip(".,)") for u in LINK.findall(self.links.get("1.0", "end"))))
        dest = self.folder.get().strip()
        if not urls or not dest: return self.say("Cần link và thư mục lưu.")
        Path(dest).mkdir(parents=True, exist_ok=True)
        def one(u):
            try: download(u, dest)
            except Exception:
                self.data["history"].append("LỖI  " + u); raise
            self.data["history"].append("OK   " + u)
        self.run(urls, one, fast=True)

    def do_bpm(self):
        files, sort, root = self.files(), self.sort.get(), Path(self.folder.get())
        if not files or self.busy: return
        self.data["undo"].append([])
        def one(p):
            m = re.match(r"(\d{2,3}) - ", p.name)
            bpm = int(m[1]) if m else bpm_of(p)
            if not bpm: return "không đo được"
            name = p.name if m else f"{bpm} - {p.name}"
            low = bpm // 10 * 10
            box = root / f"{low}-{low + 9} BPM" if sort else p.parent
            if box / name != p:
                box.mkdir(exist_ok=True); self.rename(p, box / name)
            return f"{bpm} BPM"
        self.run(files, one, fast=True)

    def do_wave(self):
        if self.busy: return
        f = filedialog.askopenfilename(initialdir=self.folder.get(),
                                       filetypes=[("Nhạc", " ".join("*" + e for e in AUDIO))])
        if f: self.load_wave(Path(f))

    def load_wave(self, path):
        def one(p):
            data = waveform(p)
            try: bpm, _, length, cues = find_cues(p)
            except ValueError: bpm, length, cues = 0, 0, []
            self.wave = (p.stem, data, bpm, length, cues)
            self.after(0, self.draw_wave)
        self.run([path], one)

    def draw_wave(self):
        if not self.wave: return
        import numpy as np
        name, data, bpm, length, cues = self.wave
        c = self.canvas; c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20: return
        cols = np.array([x.max(0) for x in np.array_split(data, min(w, len(data)))])
        for band, (_, color) in enumerate(BANDS):
            scale = (0.95, 0.7, 0.45)[band]
            x = np.linspace(0, w, len(cols))
            half = cols[:, band] ** 0.6 * scale * h / 2 + 0.5
            pts = np.concatenate([np.stack([x, h / 2 - half], 1), np.stack([x, h / 2 + half], 1)[::-1]])
            c.create_polygon(pts.ravel().tolist(), fill=color, outline="")
        for n, (cue, sec) in enumerate(cues):
            x = sec / length * w
            c.create_line(x, 0, x, h, fill=GOLD, width=2)
            c.create_text(x + 4, 10 + 16 * (n % 2), text=cue, anchor="w", fill=GOLD)
        self.info.configure(text=f"{name}   |   {bpm:.1f} BPM" if bpm else name)

    def seek(self, event):
        if not self.wave or not self.wave[3]: return
        sec = event.x / max(1, self.canvas.winfo_width()) * self.wave[3]
        self.info.configure(text=f"{self.wave[0]}   |   {int(sec // 60)}:{sec % 60:04.1f}")

    def show_genre(self, line, color):
        self.result.configure(state="normal")
        tag = "c" + (color or "open")
        self.result.tag_config(tag, foreground="#" + (color if color and color != "0000FF" else
                                                      "5c8dff" if color else "9a9a9a"))
        self.result.insert("end", line + "\n", tag); self.result.configure(state="disabled")

    def do_genre(self):
        files, group, root = self.files(), self.group.get(), Path(self.folder.get())
        if not files or self.busy: return
        self.data["undo"].append([])
        self.result.configure(state="normal"); self.result.delete("1.0", "end")
        def one(p):
            genre, color = genre_of(p)
            m = re.match(r"(\d{2,3}) - ", p.name)
            bpm = int(m[1]) if m else bpm_of(p)
            self.after(0, self.show_genre, f"●  {genre:<14}{bpm or '?':<6}{key_of(p) or '?':<5}{p.stem}", color)
            if group and p.parent != root / genre:
                (root / genre).mkdir(exist_ok=True); self.rename(p, root / genre / p.name)
            return genre
        self.run(files, one, fast=True)

    def do_cue(self):
        files = self.files()
        if not files or self.busy: return
        out, found = Path(self.folder.get()) / "AndyH2CLUB_cue.xml", []
        def one(p):
            bpm, start, length, cues = find_cues(p)
            key_of(p)                          # đo sẵn trong lúc chạy song song
            with self.lock: found.append((p, bpm, start, length, cues))
            return "  ".join(f"{n} {int(c // 60)}:{int(c % 60):02d}" for n, c in cues)
        self.run(files, one, fast=True, done=lambda: found and rekordbox_xml(found, out))

    def do_prepare(self):
        files = self.files()
        if not files or self.busy: return
        out, found = Path(self.folder.get()) / "AndyH2CLUB_cue.xml", []
        self.data["undo"].append([])
        def one(p):
            bpm, start, length, cues = find_cues(p)
            if not re.match(r"\d{2,3} - ", p.name):
                p = self.rename(p, p.with_name(f"{round(bpm)} - {p.name}"))
            with self.lock: found.append((p, bpm, start, length, cues))
            return f"{bpm:.0f} BPM, {key_of(p) or '?'}, {genre_of(p)[0]}, {len(cues)} cue"
        self.run(files, one, fast=True, done=lambda: found and rekordbox_xml(found, out))

    def do_stretch(self):
        if self.busy: return
        try: target = float(self.target.get().replace(",", "."))
        except ValueError: target = 0
        if not 60 <= target <= 200: return self.say("BPM phải từ 60 đến 200.")
        files = [Path(f) for f in filedialog.askopenfilenames(
            initialdir=self.folder.get(), filetypes=[("Nhạc", " ".join("*" + e for e in AUDIO))])]
        def one(p):
            m = re.match(r"(\d{2,3}) - ", p.name)
            bpm = int(m[1]) if m else bpm_of(p)
            if not bpm: return "không đo được nhịp gốc"
            ratio = target / bpm
            if not 0.75 <= ratio <= 1.33: return f"bỏ qua, chênh quá lớn so với {bpm} BPM"
            box = p.parent / "_DoiNhip"; box.mkdir(exist_ok=True)
            title = p.stem[m.end():] if m else p.stem
            stretch(p, free_path(box / f"{target:g} - {title}.mp3"), ratio)
            return f"{bpm} → {target:g} BPM"
        if files: self.run(files, one)

    def do_unzip(self):
        if self.busy: return
        files = [Path(f) for f in filedialog.askopenfilenames(filetypes=[("ZIP", "*.zip")])]
        dest = self.folder.get().strip()
        if not files or not dest: return
        Path(dest).mkdir(parents=True, exist_ok=True)
        self.run(files, lambda p: f"đã lấy {unzip(p, dest)} bài")

    def do_clean(self):
        plan = [(p, p.with_name(n + p.suffix)) for p in self.files()
                if (n := clean_name(p.stem, self.words.get())) != p.stem]
        if not plan: return self.say("Không có tên nào cần đổi.")
        if self.busy: return
        preview = "\n".join(f"{a.name} → {b.name}" for a, b in plan[:15])
        if not messagebox.askyesno("Xem trước", f"{preview}\n\nĐổi {len(plan)} file?"): return
        self.data["undo"].append([])
        for a, b in plan:
            try: self.rename(a, b)
            except OSError as e: self.say(f"Lỗi {a.name}: {e}")
        self.say("Đã đổi tên."); self.finish()

    def do_undo(self):
        if self.busy: return
        while self.data["undo"] and not self.data["undo"][-1]: self.data["undo"].pop()
        if not self.data["undo"]: return self.say("Không có gì để hoàn tác.")
        for new, old in reversed(self.data["undo"].pop()):
            if Path(new).exists() and not Path(old).exists(): Path(new).rename(old)
            else: self.say(f"Bỏ qua: {new}")
        self.say("Đã hoàn tác."); self.save(); self.recount()

    def do_tags(self):
        files = self.files()
        if not files or not messagebox.askyesno("AndyH2CLUB", f"Xóa tag của {len(files)} file?"): return
        def one(p):
            import mutagen
            m = mutagen.File(p)
            if m is None: return "không hỗ trợ"
            if hasattr(m, "clear_pictures"): m.clear_pictures(); m.save()
            m.delete()
        self.run(files, one)

    def do_dupes(self):
        groups = {}
        for p in self.files():
            key = re.sub(r"^\d{2,3} - |\s*\(\d+\)$", "", p.stem)
            groups.setdefault(plain(clean_name(key, self.words.get())), []).append(p)
        extra = [p for g in groups.values() for p in sorted(g, key=lambda x: -x.stat().st_size)[1:]]
        if not extra: return self.say("Không thấy bài trùng.")
        names = "\n".join(p.name for p in extra[:15])
        if not messagebox.askyesno("Bài trùng", f"{names}\n\nChuyển {len(extra)} file (bản nhỏ hơn) vào _Trung?"): return
        box = Path(self.folder.get()) / "_Trung"; box.mkdir(exist_ok=True)
        self.run(extra, lambda p: shutil.move(p, free_path(box / p.name)) and "đã chuyển")

    def do_quality(self):
        def one(p):
            import mutagen
            rate = getattr(getattr(mutagen.File(p), "info", None), "bitrate", 0)
            return f"{rate // 1000} kbps" if rate else "không đọc được"
        self.run(self.files(), one, fast=True)

if __name__ == "__main__":
    App().mainloop()
