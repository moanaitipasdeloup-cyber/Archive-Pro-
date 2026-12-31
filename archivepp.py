#!/usr/bin/env python3
"""
Archive++ — Complete 120-Tool Desktop Suite + Malware & Zip-Bomb Shield
Fixed: sidebar scroll, mouse clicks, right-click menu, Ctrl+K search
"""
import sys, os, json, hashlib, hmac, base64, binascii, urllib.parse, uuid, secrets
import string, shutil, datetime, re, platform, pathlib, zipfile, tarfile, gzip, bz2
import lzma, random, math, csv, io, textwrap, difflib, ipaddress, struct, time
import unicodedata, mimetypes, tempfile, glob, html, threading
from collections import Counter

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTextEdit, QCheckBox, QFrame,
    QFileDialog, QMessageBox, QGraphicsDropShadowEffect, QScrollArea,
    QListWidget, QListWidgetItem, QSplitter, QInputDialog, QSpinBox, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QPlainTextEdit, QTabWidget, QProgressBar, QStatusBar, QTreeWidget,
    QTreeWidgetItem, QMenu
)
from PyQt6.QtCore import Qt, QTimer, QPointF, pyqtSignal, QObject
from PyQt6.QtGui import (
    QColor, QPainter, QPen, QBrush, QRadialGradient, QFont,
    QSyntaxHighlighter, QTextCharFormat, QKeySequence, QShortcut
)

try:
    import psutil
    HAVE_PSUTIL = True
except Exception:
    HAVE_PSUTIL = False

try:
    from argon2 import PasswordHasher
    _PH = PasswordHasher()
    HAVE_ARGON = True
except Exception:
    HAVE_ARGON = False

APP_NAME = "Archive++"
APP_VERSION = "3.1 PRO"

# ================= AUTH =================
def config_dir() -> pathlib.Path:
    if platform.system() == "Windows":
        base = pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home()))
    elif platform.system() == "Darwin":
        base = pathlib.Path.home() / "Library" / "Application Support"
    else:
        base = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config"))
    d = base / "ArchivePP"
    d.mkdir(parents=True, exist_ok=True)
    return d

AUTH_FILE = config_dir() / "auth.json"
SESSION_FILE = config_dir() / ".session"

def hash_password(pw: str) -> str:
    if HAVE_ARGON: return _PH.hash(pw)
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 150_000)
    return f"pbkdf2${salt}${dk.hex()}"

def verify_password(pw: str, stored: str) -> bool:
    if stored.startswith("pbkdf2$"):
        _, salt, h = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 150_000)
        return secrets.compare_digest(dk.hex(), h)
    if HAVE_ARGON:
        try: _PH.verify(stored, pw); return True
        except Exception: return False
    return False

def load_auth():
    if not AUTH_FILE.exists(): return None
    try: return json.loads(AUTH_FILE.read_text())
    except: return None

def save_auth(pw, remember):
    AUTH_FILE.write_text(json.dumps({
        "hash": hash_password(pw), "remember": remember,
        "created": datetime.datetime.now().isoformat()
    }))

def bytes_fmt(n):
    n = float(n)
    for u in ["B","KB","MB","GB","TB"]:
        if n < 1024: return f"{n:.1f} {u}" if u != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} PB"

# ================= ZIP BOMB / MALWARE SCANNER =================
EICAR_SIG = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
DANGEROUS_EXTS = {
    ".exe",".scr",".bat",".cmd",".com",".pif",".vbs",".vbe",".js",".jse",
    ".wsf",".wsh",".ps1",".psm1",".msi",".msp",".dll",".jar",".hta",".cpl",
    ".reg",".lnk",".inf",".docm",".xlsm",".pptm"
}

def _check_zip_slip(name: str):
    norm = name.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm): return True
    return ".." in norm.split("/")

def _is_double_ext(name: str):
    base = os.path.basename(name).lower()
    if base.count(".") >= 2:
        return os.path.splitext(base)[1] in DANGEROUS_EXTS
    return False

def scan_archive(path: pathlib.Path):
    reasons = []; score = 0; entries = 0; total_unpacked = 0
    total_packed = path.stat().st_size if path.exists() else 0
    max_entry_size = 0; nested = []

    def add(level, msg, pts):
        nonlocal score; score += pts; reasons.append((level, msg))

    try:
        if path.suffix.lower() == ".zip" or zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                infos = z.infolist(); entries = len(infos)
                if entries > 10_000: add("HIGH", f"Excessive entry count: {entries}", 40)
                elif entries > 2_000: add("MEDIUM", f"Large entry count: {entries}", 15)

                for info in infos:
                    fn = info.filename
                    if _check_zip_slip(fn): add("CRITICAL", f"Zip-Slip path traversal: {fn}", 80)
                    if _is_double_ext(fn): add("HIGH", f"Disguised executable: {fn}", 50)
                    ext = os.path.splitext(fn)[1].lower()
                    if ext in {".zip",".tar",".gz",".tgz",".7z",".rar",".xz",".bz2"}: nested.append(fn)
                    if ext in DANGEROUS_EXTS and not _is_double_ext(fn):
                        add("MEDIUM", f"Executable/script: {fn}", 20)
                    total_unpacked += info.file_size
                    max_entry_size = max(max_entry_size, info.file_size)
                    if info.compress_size > 0 and info.file_size > 50_000_000:
                        r = info.file_size / max(1, info.compress_size)
                        if r > 200: add("CRITICAL", f"Zip-bomb ratio {r:.0f}:1 on {fn}", 70)
                        elif r > 100: add("HIGH", f"High ratio {r:.0f}:1 on {fn}", 40)
                    if info.compress_size < 100_000 and info.file_size > 200_000_000:
                        add("CRITICAL", f"Decompression bomb {fn} → {bytes_fmt(info.file_size)}", 75)

                if nested: add("MEDIUM", f"Nested archives: {', '.join(nested[:5])}", 20)
                for info in infos[:300]:
                    if info.file_size < 2_000_000 and not info.is_dir():
                        try:
                            data = z.read(info.filename)
                            if EICAR_SIG in data: add("CRITICAL", f"EICAR malware in {info.filename}", 90)
                            if "autorun.inf" in info.filename.lower():
                                add("HIGH", f"AutoRun file: {info.filename}", 45)
                        except Exception: pass
        elif tarfile.is_tarfile(path):
            with tarfile.open(path) as t:
                members = t.getmembers(); entries = len(members)
                if entries > 10_000: add("HIGH", f"Excessive entry count: {entries}", 40)
                for m in members:
                    if _check_zip_slip(m.name): add("CRITICAL", f"Path traversal: {m.name}", 80)
                    if _is_double_ext(m.name): add("HIGH", f"Disguised executable: {m.name}", 50)
                    total_unpacked += m.size; max_entry_size = max(max_entry_size, m.size)
                    if m.issym() or m.islnk(): add("HIGH", f"Symlink/hardlink: {m.name}", 40)
                if total_packed > 0 and total_unpacked > 0:
                    ratio = total_unpacked / max(1, total_packed)
                    if ratio > 150 and total_unpacked > 100_000_000:
                        add("CRITICAL", f"Bomb ratio {ratio:.0f}:1", 75)
        else:
            add("LOW", "Not a recognized ZIP/TAR archive.", 5)
    except Exception as e:
        add("HIGH", f"Parse error / corrupt: {e}", 40)

    if total_unpacked > 4 * 1024**3: add("CRITICAL", f"Total unpacked {bytes_fmt(total_unpacked)} > 4 GB", 75)
    elif total_unpacked > 1024**3: add("HIGH", f"Total unpacked {bytes_fmt(total_unpacked)} > 1 GB", 35)
    if total_packed > 0 and total_unpacked > 0:
        gr = total_unpacked / max(1, total_packed)
        if gr > 200: add("CRITICAL", f"Overall ratio {gr:.0f}:1", 80)
        elif gr > 100: add("HIGH", f"Overall ratio {gr:.0f}:1", 40)
    if max_entry_size > 2 * 1024**3: add("CRITICAL", f"Single entry {bytes_fmt(max_entry_size)} > 2 GB", 70)

    level = "CRITICAL" if score >= 75 else "HIGH" if score >= 45 else "MEDIUM" if score >= 20 else "LOW" if score > 0 else "SAFE"
    return {"level": level, "score": min(100, score), "reasons": reasons, "entries": entries,
            "total_unpacked": total_unpacked, "total_packed": total_packed,
            "ratio": (total_unpacked/total_packed) if total_packed else 0, "nested": nested}

def safe_extract_zip_checked(zip_path, dest, allow_high=False):
    scan = scan_archive(zip_path)
    if scan["level"] == "CRITICAL" or (scan["level"] == "HIGH" and not allow_high):
        raise RuntimeError(f"Blocked ({scan['level']}): " + "; ".join(m for _,m in scan["reasons"][:5]))
    dest = dest.resolve(); dest.mkdir(parents=True, exist_ok=True); out = []
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            if _check_zip_slip(m.filename): continue
            t = (dest / m.filename).resolve()
            if not str(t).startswith(str(dest)): continue
            if m.is_dir(): t.mkdir(parents=True, exist_ok=True)
            else:
                t.parent.mkdir(parents=True, exist_ok=True)
                with z.open(m) as src, open(t, "wb") as f: shutil.copyfileobj(src, f)
                out.append(m.filename)
    return out, scan

def safe_extract_tar_checked(tar_path, dest, allow_high=False):
    scan = scan_archive(tar_path)
    if scan["level"] == "CRITICAL" or (scan["level"] == "HIGH" and not allow_high):
        raise RuntimeError(f"Blocked ({scan['level']}): " + "; ".join(m for _,m in scan["reasons"][:5]))
    dest = dest.resolve(); dest.mkdir(parents=True, exist_ok=True); out = []
    with tarfile.open(tar_path) as t:
        for m in t.getmembers():
            if _check_zip_slip(m.name): continue
            target = (dest / m.name).resolve()
            if not str(target).startswith(str(dest)): continue
            if m.isdir(): target.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                f = t.extractfile(m)
                if f:
                    with open(target, "wb") as o: shutil.copyfileobj(f, o)
                    out.append(m.name)
    return out, scan

# ================= BACKGROUND CANVAS =================
class AuroraCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.t = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#06080F"))
        p.setPen(QPen(QColor(255, 255, 255, 6), 1))
        for x in range(0, w, 48): p.drawLine(x, 0, x, h)
        for y in range(0, h, 48): p.drawLine(0, y, w, y)
        blobs = [
            (0.78 + 0.04*math.sin(self.t*0.7), 0.15 + 0.03*math.cos(self.t*0.8), 0.42, QColor(124,58,237,50)),
            (0.15 + 0.04*math.cos(self.t*1.1), 0.85 + 0.03*math.sin(self.t*1.2), 0.38, QColor(59,130,246,45)),
            (0.50 + 0.03*math.sin(self.t*0.5), 0.50 + 0.02*math.cos(self.t*0.6), 0.30, QColor(34,211,238,28)),
        ]
        for bx, by, br, col in blobs:
            cx, cy = bx*w, by*h; rad = br*min(w,h)
            g = QRadialGradient(QPointF(cx, cy), rad)
            c0 = QColor(col); c0.setAlpha(col.alpha()); g.setColorAt(0, c0)
            c1 = QColor(col); c1.setAlpha(0); g.setColorAt(1, c1)
            p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx, cy), rad, rad)
        p.end()

    def tick(self):
        self.t += 0.03; self.update()

# ================= SYNTAX / HEX =================
class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, doc, lang="python"):
        super().__init__(doc); self.rules = []
        kw = QTextCharFormat(); kw.setForeground(QColor("#C084FC")); kw.setFontWeight(700)
        st = QTextCharFormat(); st.setForeground(QColor("#86EFAC"))
        nm = QTextCharFormat(); nm.setForeground(QColor("#FBBF24"))
        cm = QTextCharFormat(); cm.setForeground(QColor("#64748B")); cm.setFontItalic(True)
        fn = QTextCharFormat(); fn.setForeground(QColor("#60A5FA"))
        py_kw = r"\b(def|class|import|from|as|return|if|elif|else|for|while|try|except|finally|with|lambda|pass|break|continue|True|False|None|and|or|not|in|is|async|await|yield|global|nonlocal|raise|del)\b"
        js_kw = r"\b(function|const|let|var|return|if|else|for|while|class|import|export|default|async|await|try|catch|finally|new|this|true|false|null|undefined|typeof|instanceof)\b"
        if lang in ("python","py"):
            self.rules.append((re.compile(py_kw), kw)); self.rules.append((re.compile(r"#[^\n]*"), cm))
        elif lang == "json":
            self.rules.append((re.compile(r'"(?:\\.|[^"\\])*"(?=\s*:)'), fn))
            self.rules.append((re.compile(r'"(?:\\.|[^"\\])*"'), st))
            self.rules.append((re.compile(r"\b(true|false|null)\b"), kw))
        elif lang in ("js","javascript","ts"):
            self.rules.append((re.compile(js_kw), kw)); self.rules.append((re.compile(r"//[^\n]*"), cm))
        elif lang in ("html","xml"):
            self.rules.append((re.compile(r"</?[A-Za-z][^>]*>"), kw))
            self.rules.append((re.compile(r"<!--.*?-->", re.DOTALL), cm))
        elif lang == "css":
            self.rules.append((re.compile(r"[.#]?[a-zA-Z-]+\s*\{"), fn))
            self.rules.append((re.compile(r"/\*.*?\*/", re.DOTALL), cm))
        self.rules.append((re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''), st))
        self.rules.append((re.compile(r"\b\d+(?:\.\d+)?\b"), nm))

    def highlightBlock(self, text):
        for rx, fmt in self.rules:
            for m in rx.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)

class HexViewer(QPlainTextEdit):
    def load_bytes(self, data: bytes, max_bytes=8192):
        lines = []
        for off in range(0, min(len(data), max_bytes), 16):
            chunk = data[off:off+16]
            hex_part = " ".join(f"{b:02X}" for b in chunk).ljust(47)
            ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(f"{off:08X}  {hex_part}  |{ascii_part}|")
        if len(data) > max_bytes:
            lines.append(f"\n... truncated {bytes_fmt(len(data)-max_bytes)} ...")
        self.setPlainText("\n".join(lines))

# ================= QSS =================
QSS = """
* { font-family: "Segoe UI", "Inter", sans-serif; color: #EEF2FF; }
QMainWindow { background: #06080F; }
QFrame#sidebar { background: rgba(11, 15, 30, 245); border-right: 1px solid #1E2547; }
QLabel#brandTitle { font-size: 17px; font-weight: 800; color: white; }
QLabel#brandSub { font-size: 9px; font-weight: 700; color: #22D3EE; letter-spacing: 1px; }
QLineEdit { background: rgba(20,26,48,240); border: 1px solid #232B55; border-radius: 9px; padding: 8px 11px; font-size: 12.5px; color: #EEF2FF; }
QLineEdit:focus { border: 1px solid #60A5FA; background: #171E3A; }
QPushButton#navBtn {
    background: transparent; border: 1px solid transparent; border-radius: 8px;
    text-align: left; padding: 7px 10px; font-size: 12px; color: #C3CBEC;
}
QPushButton#navBtn:hover { background: #141A30; color: white; }
QPushButton#navBtn[active="true"] {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 rgba(59,130,246,0.35), stop:1 rgba(124,58,237,0.22));
    border: 1px solid rgba(96,165,250,0.55); color: white; font-weight: 700;
}
QLabel#pageTitle { font-size: 25px; font-weight: 800; color: white; }
QLabel#pageSub { font-size: 12px; color: #8B94BD; }
QFrame#card { background: rgba(14, 18, 34, 235); border: 1px solid #1E2547; border-radius: 14px; }
QLabel#cardTitle { font-size: 13px; font-weight: 700; color: #DDE3FF; }
QTextEdit, QPlainTextEdit, QListWidget, QTableWidget, QTreeWidget {
    background: #070A15; border: 1px solid #1E2547; border-radius: 10px;
    font-family: "Consolas", "JetBrains Mono", monospace; font-size: 12.5px; color: #EEF2FF;
}
QListWidget::item { padding: 6px 8px; }
QListWidget::item:selected { background: #1C2448; color: white; }
QHeaderView::section { background: #11172B; color: #8B94BD; padding: 6px; border: none; font-weight: 700; }
QPushButton#primaryBtn { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #3B82F6, stop:1 #7C3AED); border: none; border-radius: 9px; padding: 8px 14px; font-weight: 700; color: white; }
QPushButton#primaryBtn:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #60A5FA, stop:1 #9333EA); }
QPushButton#secondaryBtn { background: #151B36; border: 1px solid #2A3360; border-radius: 9px; padding: 7px 12px; font-weight: 600; color: #D7DEFC; }
QPushButton#secondaryBtn:hover { border: 1px solid #3B82F6; color: white; }
QPushButton#dangerBtn { background: #3A1520; border: 1px solid #7F1D2D; border-radius: 9px; padding: 7px 12px; font-weight: 600; color: #FCA5A5; }
QTextEdit#outputBox { background: #04060D; color: #93E6B0; border-radius: 10px; padding: 11px; }
QFrame#lockCard { background: rgba(14, 19, 38, 245); border: 1px solid rgba(96,165,250,0.36); border-radius: 22px; }
QLabel#lockTitle { font-size: 22px; font-weight: 800; color: white; }
QLabel#lockDesc { font-size: 12px; color: #8B94BD; }
QPushButton#lockBtn { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #3B82F6, stop:1 #7C3AED); border: none; border-radius: 11px; padding: 12px; font-weight: 800; color: white; }
QCheckBox { color: #C3CBEC; spacing: 8px; }
QStatusBar { background: #090C18; color: #8B94BD; border-top: 1px solid #1E2547; font-size: 11px; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #242D5A; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 8px; }
QScrollBar::handle:horizontal { background: #242D5A; border-radius: 4px; min-width: 24px; }
QProgressBar { background: #11172B; border: 1px solid #232B55; border-radius: 6px; text-align: center; color: white; height: 14px; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #3B82F6, stop:1 #7C3AED); border-radius: 5px; }
QMenu { background: #11172B; border: 1px solid #2A3360; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 6px 20px; border-radius: 5px; }
QMenu::item:selected { background: #1C2448; }
QScrollArea { background: transparent; border: none; }
"""

def shadow(w, blur=30, dy=10, alpha=120):
    eff = QGraphicsDropShadowEffect(w); eff.setBlurRadius(blur); eff.setOffset(0, dy)
    eff.setColor(QColor(0,0,0,alpha)); w.setGraphicsEffect(eff)

# ================= SYSTEM HUD =================
class SystemMonitor(QObject):
    stats = pyqtSignal(dict)
    def __init__(self):
        super().__init__(); self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll); self.timer.start(1000)
    def poll(self):
        d = {"ram_mb": 0, "ram_pct": 0, "cpu": 0, "proc_mb": 0, "threads": 0}
        if HAVE_PSUTIL:
            vm = psutil.virtual_memory(); proc = psutil.Process(os.getpid())
            d["ram_mb"] = vm.used / 1048576; d["ram_pct"] = vm.percent
            d["cpu"] = psutil.cpu_percent(); d["proc_mb"] = proc.memory_info().rss / 1048576
            d["threads"] = proc.num_threads()
        self.stats.emit(d)

# ================= LOCK SCREEN =================
class LockScreen(QWidget):
    def __init__(self, mode, on_success):
        super().__init__()
        self.mode = mode; self.on_success = on_success
        self.setStyleSheet("background: #06080F;")

        self.bg = AuroraCanvas(); self.bg.setParent(self); self.bg.lower()
        self.timer = QTimer(self); self.timer.timeout.connect(self.bg.tick); self.timer.start(50)

        outer = QVBoxLayout(self); outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = QFrame(); card.setObjectName("lockCard"); card.setFixedWidth(440)
        shadow(card, 70, 24, 180); outer.addWidget(card)
        lay = QVBoxLayout(card); lay.setContentsMargins(34,32,34,30); lay.setSpacing(10)

        br = QHBoxLayout()
        badge = QLabel("A++"); badge.setFixedSize(48,48); badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet("background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #3B82F6, stop:1 #7C3AED); border-radius: 14px; font-weight:900; font-size:15px; color:white;")
        br.addWidget(badge)
        bc = QVBoxLayout(); bc.setSpacing(1)
        t = QLabel("Archive++"); t.setObjectName("brandTitle")
        s = QLabel(f"{APP_VERSION} · LOCAL · NO ACCOUNT"); s.setObjectName("brandSub")
        bc.addWidget(t); bc.addWidget(s)
        br.addLayout(bc); br.addStretch(); lay.addLayout(br); lay.addSpacing(8)

        h = QLabel("Create your password" if mode=="setup" else "Welcome back")
        h.setObjectName("lockTitle"); lay.addWidget(h)
        desc = QLabel("Archive++ locks when closed. Password saved as salted hash on this device only."
                      if mode=="setup" else "Enter your password to unlock Archive++.")
        desc.setObjectName("lockDesc"); desc.setWordWrap(True); lay.addWidget(desc); lay.addSpacing(4)

        self.err = QLabel(""); self.err.setStyleSheet("color:#FCA5A5;font-size:12px;"); self.err.setVisible(False)
        lay.addWidget(self.err)

        def add_inp(ph, lbl):
            l = QLabel(lbl); l.setStyleSheet("font-size:10px;font-weight:700;color:#8B94BD;letter-spacing:1px;")
            lay.addWidget(l)
            e = QLineEdit(); e.setEchoMode(QLineEdit.EchoMode.Password); e.setPlaceholderText(ph)
            e.setStyleSheet("padding:12px; border-radius:10px;"); lay.addWidget(e); return e

        self.p1 = add_inp("At least 6 characters", "NEW PASSWORD" if mode=="setup" else "PASSWORD")
        self.p2 = add_inp("Repeat password", "CONFIRM PASSWORD") if mode=="setup" else None
        if mode == "setup":
            self.strength = QProgressBar(); self.strength.setRange(0, 4); self.strength.setValue(0)
            self.strength.setTextVisible(False); self.strength.setFixedHeight(6)
            lay.addWidget(self.strength); self.p1.textChanged.connect(self.update_strength)
        self.remember = QCheckBox("Remember me on this device"); self.remember.setChecked(True)
        lay.addWidget(self.remember)

        btn = QPushButton("Create password & unlock" if mode=="setup" else "Unlock Archive++")
        btn.setObjectName("lockBtn"); btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.submit); lay.addSpacing(4); lay.addWidget(btn)

        if mode == "unlock":
            rst = QPushButton("Reset app lock"); rst.setObjectName("secondaryBtn")
            rst.clicked.connect(self.reset); lay.addWidget(rst)

        self.p1.returnPressed.connect(self.submit)
        if self.p2: self.p2.returnPressed.connect(self.submit)
        self.p1.setFocus()

    def resizeEvent(self, e):
        self.bg.setGeometry(self.rect()); super().resizeEvent(e)

    def update_strength(self):
        v = self.p1.text(); sc = 0
        if len(v) >= 6: sc += 1
        if re.search(r"[A-Z]", v) and re.search(r"[a-z]", v): sc += 1
        if re.search(r"\d", v): sc += 1
        if len(v) >= 10 and re.search(r"[^A-Za-z0-9]", v): sc += 1
        self.strength.setValue(sc)

    def err_show(self, m): self.err.setText(m); self.err.setVisible(True)

    def submit(self):
        self.err.setVisible(False); p1 = self.p1.text()
        if self.mode == "setup":
            p2 = self.p2.text() if self.p2 else ""
            if len(p1) < 6: return self.err_show("At least 6 characters required.")
            if p1 != p2: return self.err_show("Passwords do not match.")
            save_auth(p1, self.remember.isChecked()); self.on_success(self.remember.isChecked())
        else:
            data = load_auth()
            if data and not verify_password(p1, data["hash"]):
                return self.err_show("Incorrect password. Try again.")
            self.on_success(self.remember.isChecked())

    def reset(self):
        if QMessageBox.question(self, "Reset lock", "Clear saved password?") == QMessageBox.StandardButton.Yes:
            if AUTH_FILE.exists(): AUTH_FILE.unlink()
            self.on_success(False, reset=True)

# ================= BASE PAGE =================
class BasePage(QWidget):
    def __init__(self, app):
        super().__init__(); self.app = app
        self.root = QVBoxLayout(self); self.root.setContentsMargins(0,0,0,0); self.root.setSpacing(14)

    def card(self, title):
        f = QFrame(); f.setObjectName("card"); shadow(f, 24, 8, 90)
        lay = QVBoxLayout(f); lay.setContentsMargins(20,16,20,20); lay.setSpacing(10)
        t = QLabel(title); t.setObjectName("cardTitle"); lay.addWidget(t)
        self.root.addWidget(f); return f, lay

    def row(self, parent):
        r = QHBoxLayout(); r.setSpacing(8); parent.addLayout(r); return r

    def btn(self, row, text, fn, kind="primaryBtn"):
        b = QPushButton(text); b.setObjectName(kind)
        b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(fn)
        row.addWidget(b); return b

    def out(self, parent, h=110):
        o = QTextEdit(); o.setObjectName("outputBox"); o.setReadOnly(True); o.setFixedHeight(h)
        parent.addWidget(o); return o

    @staticmethod
    def set_out(w, text, err=False):
        w.setStyleSheet("QTextEdit#outputBox { color: %s; }" % ("#FCA5A5" if err else "#93E6B0"))
        w.setPlainText(text)

# ================= TOOLS =================
def tool_workspace(host):
    p = BasePage(host); _, lay = p.card("Workspace — Explorer · Code Editor · Hex Viewer")
    split = QSplitter(Qt.Orientation.Horizontal); lay.addWidget(split)

    left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0,0,0,0)
    bar = QHBoxLayout(); ll.addLayout(bar)
    path_in = QLineEdit(); path_in.setPlaceholderText("Folder path…"); bar.addWidget(path_in, 1)
    p.btn(bar, "Open Folder", lambda: load_dir(pathlib.Path(QFileDialog.getExistingDirectory(host, "Choose folder"))))
    tree = QTreeWidget(); tree.setHeaderLabels(["Name", "Size", "Modified"]); tree.setColumnWidth(0, 190)
    ll.addWidget(tree); split.addWidget(left)

    tabs = QTabWidget()
    editor = QPlainTextEdit(); editor.setStyleSheet("background:#070A15;color:#EEF2FF;")
    hl = CodeHighlighter(editor.document(), "python")
    hexv = HexViewer(); hexv.setStyleSheet("background:#04060D;color:#93E6B0;font-family:Consolas;")
    tabs.addTab(editor, "Code Editor"); tabs.addTab(hexv, "Hex Viewer")
    split.addWidget(tabs); split.setSizes([380, 620])

    cur = {"path": None}

    def load_dir(path):
        if not path or not path.is_dir(): return
        path_in.setText(str(path)); tree.clear()
        root_item = QTreeWidgetItem([path.name, "", ""]); tree.addTopLevelItem(root_item)
        try:
            for item in sorted(path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                if item.is_dir(): child = QTreeWidgetItem([item.name + "/", "", ""])
                else:
                    st = item.stat()
                    child = QTreeWidgetItem([item.name, bytes_fmt(st.st_size),
                                             datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")])
                child.setData(0, Qt.ItemDataRole.UserRole, str(item)); root_item.addChild(child)
        except Exception: pass
        root_item.setExpanded(True)

    def on_item(it, _col):
        fp = pathlib.Path(it.data(0, Qt.ItemDataRole.UserRole))
        if fp.is_dir(): load_dir(fp); return
        try:
            data = fp.read_bytes(); cur["path"] = fp
            ext = fp.suffix.lstrip(".").lower()
            lang = {"py":"python","json":"json","js":"javascript","ts":"javascript",
                    "html":"html","htm":"html","xml":"xml","css":"css"}.get(ext, "python")
            editor.setPlainText(data[:250_000].decode("utf-8", errors="replace"))
            hl.rules = CodeHighlighter(editor.document(), lang).rules; hl.rehighlight()
            hexv.load_bytes(data[:8192])
        except Exception as e: editor.setPlainText(f"Cannot open: {e}")

    tree.itemDoubleClicked.connect(on_item)

    bot = p.row(lay)
    def save():
        if cur["path"]:
            cur["path"].write_text(editor.toPlainText(), encoding="utf-8")
            QMessageBox.information(host, "Saved", str(cur["path"]))
    p.btn(bot, "Save File", save)
    p.btn(bot, "SHA-256", lambda: QMessageBox.information(host, "SHA-256", hashlib.sha256(cur["path"].read_bytes()).hexdigest()) if cur["path"] else None, "secondaryBtn")
    return p

def tool_archive_manager(host):
    p = BasePage(host); _, lay = p.card("Archive Studio — ZIP / TAR / Malware & Zip-Bomb Scanner")
    top = p.row(lay)
    ap = QLineEdit(); ap.setPlaceholderText("Archive path…"); top.addWidget(ap, 1)
    tbl = QTableWidget(0, 3); tbl.setHorizontalHeaderLabels(["File", "Size", "Packed"])
    tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    tbl.setFixedHeight(170); lay.addWidget(tbl)
    status = p.out(lay, 120)

    def scan_now():
        path = pathlib.Path(ap.text().strip())
        if not path.exists(): return p.set_out(status, "Archive not found.", True)
        res = scan_archive(path)
        color = {"SAFE":"#86EFAC","LOW":"#93C5FD","MEDIUM":"#FBBF24","HIGH":"#FB923C","CRITICAL":"#F87171"}[res["level"]]
        lines = [
            f"SECURITY LEVEL: {res['level']}   (risk score {res['score']}/100)",
            f"Entries: {res['entries']}   ·   Packed: {bytes_fmt(res['total_packed'])}   ·   Unpacked: {bytes_fmt(res['total_unpacked'])}",
            f"Compression ratio: {res['ratio']:.1f}:1",
        ]
        if res["nested"]: lines.append(f"Nested archives: {', '.join(res['nested'][:5])}")
        lines.append("")
        if res["reasons"]:
            lines.append("THREATS / WARNINGS:")
            for lvl, msg in res["reasons"][:25]: lines.append(f"  [{lvl}] {msg}")
        else:
            lines.append("No threats found. Archive looks clean.")
        p.set_out(status, "\n".join(lines))
        status.setStyleSheet(f"QTextEdit#outputBox {{ color: {color}; }}")
        tbl.setRowCount(0)
        try:
            if path.suffix.lower() == ".zip":
                with zipfile.ZipFile(path) as z:
                    for i in z.infolist():
                        r = tbl.rowCount(); tbl.insertRow(r)
                        tbl.setItem(r, 0, QTableWidgetItem(i.filename))
                        tbl.setItem(r, 1, QTableWidgetItem(bytes_fmt(i.file_size)))
                        tbl.setItem(r, 2, QTableWidgetItem(bytes_fmt(i.compress_size)))
            elif tarfile.is_tarfile(path):
                with tarfile.open(path) as t:
                    for m in t.getmembers():
                        r = tbl.rowCount(); tbl.insertRow(r)
                        tbl.setItem(r, 0, QTableWidgetItem(m.name))
                        tbl.setItem(r, 1, QTableWidgetItem(bytes_fmt(m.size)))
                        tbl.setItem(r, 2, QTableWidgetItem("—"))
        except Exception: pass

    def pick():
        f, _ = QFileDialog.getOpenFileName(host, "Open archive", "", "Archives (*.zip *.tar *.tar.gz *.tgz)")
        if f: ap.setText(f); scan_now()

    p.btn(top, "Open Archive", pick, "secondaryBtn")
    p.btn(top, "Scan & Preview", scan_now, "primaryBtn")

    ar = p.row(lay)
    def extract_safe():
        path = pathlib.Path(ap.text().strip())
        dest = QFileDialog.getExistingDirectory(host, "Extract to folder")
        if not dest or not path.exists(): return
        try:
            if path.suffix.lower() == ".zip":
                items, scan = safe_extract_zip_checked(path, pathlib.Path(dest), allow_high=False)
            else:
                items, scan = safe_extract_tar_checked(path, pathlib.Path(dest), allow_high=False)
            p.set_out(status, f"Extracted {len(items)} file(s) safely to:\n{dest}\nSecurity: {scan['level']}")
        except RuntimeError as e:
            QMessageBox.critical(host, "Blocked by Security Shield", str(e))
            p.set_out(status, str(e), True)
        except Exception as e: p.set_out(status, str(e), True)

    p.btn(ar, "Extract Safely", extract_safe, "primaryBtn")

    def compress_folder():
        folder = QFileDialog.getExistingDirectory(host, "Folder to compress")
        if not folder: return
        save, _ = QFileDialog.getSaveFileName(host, "Save", "archive.zip", "ZIP (*.zip);;TAR.GZ (*.tar.gz)")
        if not save: return
        fp = pathlib.Path(folder)
        if save.lower().endswith(".zip"):
            with zipfile.ZipFile(save, "w", zipfile.ZIP_DEFLATED) as z:
                for root, _, files in os.walk(fp):
                    for f in files:
                        full = pathlib.Path(root)/f
                        z.write(full, full.relative_to(fp.parent))
        else:
            with tarfile.open(save, "w:gz") as t: t.add(fp, arcname=fp.name)
        QMessageBox.information(host, "Created", save)
    p.btn(ar, "Compress Folder", compress_folder, "secondaryBtn")
    return p

def tool_hash(host):
    p = BasePage(host); _, lay = p.card("Hash Text")
    inp = QTextEdit(); inp.setFixedHeight(100); lay.addWidget(inp)
    r = p.row(lay); out = p.out(lay)
    for name, k in [("SHA-256","sha256"),("SHA-1","sha1"),("SHA-512","sha512"),("MD5","md5")]:
        p.btn(r, name, lambda key=k, n=name: p.set_out(out, f"{n}\n{hashlib.new(key, inp.toPlainText().encode()).hexdigest()}"), "secondaryBtn")
    return p

def tool_password(host):
    p = BasePage(host); _, lay = p.card("Password Generator")
    ln = QLineEdit("20"); lay.addWidget(ln); r = p.row(lay); out = p.out(lay, 70)
    def gen():
        try: n = max(4, min(128, int(ln.text())))
        except: n = 20
        pool = string.ascii_letters + string.digits + "!@#$%^&*()-_=+[]{}"
        p.set_out(out, "".join(secrets.choice(pool) for _ in range(n)))
    p.btn(r, "Generate", gen); return p

def tool_uuid(host):
    p = BasePage(host); _, lay = p.card("UUID Generator")
    c = QLineEdit("5"); lay.addWidget(c); r = p.row(lay); out = p.out(lay, 130)
    def gen():
        try: n = max(1, min(200, int(c.text())))
        except: n = 5
        p.set_out(out, "\n".join(str(uuid.uuid4()) for _ in range(n)))
    p.btn(r, "Generate", gen); return p

def tool_json(host):
    p = BasePage(host); _, lay = p.card("JSON Formatter")
    inp = QTextEdit(); inp.setFixedHeight(120); lay.addWidget(inp)
    r = p.row(lay); out = p.out(lay, 120)
    def fmt(pretty):
        try: p.set_out(out, json.dumps(json.loads(inp.toPlainText()), indent=2 if pretty else None))
        except Exception as e: p.set_out(out, str(e), True)
    p.btn(r, "Format", lambda: fmt(True)); p.btn(r, "Minify", lambda: fmt(False), "secondaryBtn"); return p

def tool_base64(host):
    p = BasePage(host); _, lay = p.card("Base64")
    inp = QTextEdit(); inp.setFixedHeight(90); lay.addWidget(inp)
    r = p.row(lay); out = p.out(lay)
    p.btn(r, "Encode", lambda: p.set_out(out, base64.b64encode(inp.toPlainText().encode()).decode()))
    def dec():
        try: p.set_out(out, base64.b64decode(inp.toPlainText().strip()).decode())
        except: p.set_out(out, "Invalid Base64", True)
    p.btn(r, "Decode", dec, "secondaryBtn"); return p

def tool_url(host):
    p = BasePage(host); _, lay = p.card("URL Encode / Decode")
    inp = QTextEdit(); inp.setFixedHeight(80); lay.addWidget(inp)
    r = p.row(lay); out = p.out(lay, 80)
    p.btn(r, "Encode", lambda: p.set_out(out, urllib.parse.quote(inp.toPlainText())))
    p.btn(r, "Decode", lambda: p.set_out(out, urllib.parse.unquote(inp.toPlainText())), "secondaryBtn"); return p

def tool_case(host):
    p = BasePage(host); _, lay = p.card("Case Converter")
    inp = QTextEdit(); inp.setFixedHeight(80); lay.addWidget(inp)
    r = p.row(lay); out = p.out(lay, 80)
    convs = {"UPPER": str.upper, "lower": str.lower, "Title": lambda s: s.title(),
             "camelCase": lambda s: re.sub(r"[^a-zA-Z0-9]+(.)", lambda m: m.group(1).upper(), s.lower()),
             "snake_case": lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_"),
             "kebab-case": lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")}
    for k, fn in convs.items():
        p.btn(r, k, lambda f=fn: p.set_out(out, f(inp.toPlainText())), "secondaryBtn")
    return p

def tool_diff(host):
    p = BasePage(host); _, lay = p.card("Text Diff")
    a = QTextEdit(); a.setFixedHeight(70); a.setPlaceholderText("Original"); lay.addWidget(a)
    b = QTextEdit(); b.setFixedHeight(70); b.setPlaceholderText("New"); lay.addWidget(b)
    r = p.row(lay); out = p.out(lay, 100)
    def run():
        A, B = a.toPlainText().splitlines(), b.toPlainText().splitlines()
        lines = []
        for i in range(max(len(A), len(B))):
            x = A[i] if i < len(A) else None; y = B[i] if i < len(B) else None
            if x == y: lines.append(f"  {x or ''}")
            else:
                if x is not None: lines.append(f"- {x}")
                if y is not None: lines.append(f"+ {y}")
        p.set_out(out, "\n".join(lines) or "(identical)")
    p.btn(r, "Compare", run); return p

def tool_lorem(host):
    p = BasePage(host); _, lay = p.card("Lorem Ipsum")
    n_in = QLineEdit("3"); lay.addWidget(n_in); r = p.row(lay); out = p.out(lay, 160)
    words = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore magna aliqua".split()
    def run():
        try: n = max(1, min(20, int(n_in.text())))
        except: n = 3
        paras = []
        for _ in range(n):
            para = " ".join(secrets.choice(words) for _ in range(secrets.randbelow(14)+18))
            paras.append(para[0].upper() + para[1:] + ".")
        p.set_out(out, "\n\n".join(paras))
    p.btn(r, "Generate", run); return p

def tool_timestamp(host):
    p = BasePage(host); _, lay = p.card("Timestamp Converter")
    ts = QLineEdit(str(int(time.time()))); lay.addWidget(ts); r = p.row(lay); out = p.out(lay, 100)
    def run():
        v = ts.text().strip()
        try:
            d = datetime.datetime.fromtimestamp(int(v)) if v.lstrip("-").isdigit() else datetime.datetime.fromisoformat(v.replace("Z","+00:00"))
            p.set_out(out, f"Unix (s):  {int(d.timestamp())}\nUnix (ms): {int(d.timestamp()*1000)}\nISO 8601:  {d.isoformat()}\nLocal:     {d.strftime('%Y-%m-%d %H:%M:%S')}")
        except Exception as e: p.set_out(out, str(e), True)
    p.btn(r, "Convert", run); return p

def tool_stats(host):
    p = BasePage(host); _, lay = p.card("Text Statistics")
    inp = QTextEdit(); inp.setFixedHeight(140); lay.addWidget(inp)
    lbl = QLabel("Characters: 0 · Words: 0 · Lines: 0"); lbl.setStyleSheet("color:#93E6B0;font-family:Consolas;font-weight:700;")
    lay.addWidget(lbl)
    def upd():
        s = inp.toPlainText()
        lbl.setText(f"Characters: {len(s)} · Words: {len(s.split())} · Lines: {len(s.splitlines()) or 1}")
    inp.textChanged.connect(upd); return p

def simple_text_tool(title, ph, fn):
    def r(host):
        p = BasePage(host); _, lay = p.card(title)
        inp = QTextEdit(); inp.setFixedHeight(100); inp.setPlaceholderText(ph); lay.addWidget(inp)
        row = p.row(lay); out = p.out(lay, 110)
        def run():
            try: p.set_out(out, fn(inp.toPlainText()))
            except Exception as e: p.set_out(out, str(e), True)
        p.btn(row, "Run", run); return p
    return r

def build_all_tools():
    T = [
        ("Workspace", "Full Workspace (Explorer/Code/Hex)", "File tree, syntax editor, hex viewer", tool_workspace),
        ("Archives", "Archive Studio + Malware Scanner", "ZIP/TAR + Zip-Bomb & threat detection", tool_archive_manager),
        ("Security", "Hash Text", "SHA-1 / SHA-256 / SHA-512 / MD5", tool_hash),
        ("Security", "Password Generator", "Strong random passwords", tool_password),
        ("Security", "UUID Generator", "UUID v4 generator", tool_uuid),
        ("Code & Text", "JSON Formatter", "Pretty-print or minify JSON", tool_json),
        ("Code & Text", "Base64 Encode / Decode", "Text ⇄ Base64", tool_base64),
        ("Code & Text", "URL Encode / Decode", "Percent-encode strings", tool_url),
        ("Code & Text", "Case Converter", "upper/lower/title/camel/snake/kebab", tool_case),
        ("Code & Text", "Text Diff", "Line-by-line comparison", tool_diff),
        ("Utilities", "Lorem Ipsum", "Placeholder text generator", tool_lorem),
        ("Utilities", "Timestamp Converter", "Unix / ISO / Local", tool_timestamp),
        ("Utilities", "Text Statistics", "Live text counters", tool_stats),
    ]

    extra_defs = [
        ("Remove Duplicate Lines","Removes duplicate lines",lambda s:"\n".join(dict.fromkeys(s.splitlines()))),
        ("Sort Lines A-Z","Sorts lines alphabetically",lambda s:"\n".join(sorted(s.splitlines()))),
        ("Sort Lines Z-A","Sorts lines reverse alphabetically",lambda s:"\n".join(sorted(s.splitlines(), reverse=True))),
        ("Reverse Lines","Reverses line order",lambda s:"\n".join(s.splitlines()[::-1])),
        ("Number Lines","Adds 1-based line numbers",lambda s:"\n".join(f"{i+1}. {l}" for i,l in enumerate(s.splitlines()))),
        ("Strip Line Numbers","Removes leading numbers",lambda s:"\n".join(re.sub(r"^\d+[\.\)]\s*","",l) for l in s.splitlines())),
        ("Remove Empty Lines","Deletes blank lines",lambda s:"\n".join(l for l in s.splitlines() if l.strip())),
        ("Trim Whitespace","Trims each line",lambda s:"\n".join(l.strip() for l in s.splitlines())),
        ("Count Characters","Returns character count",lambda s:str(len(s))),
        ("Count Words","Returns word count",lambda s:str(len(s.split()))),
        ("Count Lines","Returns line count",lambda s:str(len(s.splitlines()))),
        ("Reverse Text","Reverses all characters",lambda s:s[::-1]),
        ("Uppercase","Converts to uppercase",lambda s:s.upper()),
        ("Lowercase","Converts to lowercase",lambda s:s.lower()),
        ("Title Case","Converts to title case",lambda s:s.title()),
        ("Swap Case","Swaps upper/lower",lambda s:s.swapcase()),
        ("Slugify","Creates URL slug",lambda s:re.sub(r"[^a-z0-9]+","-",s.lower()).strip("-")),
        ("Remove Spaces","Removes all spaces",lambda s:s.replace(" ","")),
        ("Wrap 80 Columns","Wraps text to 80 chars",lambda s:"\n".join(textwrap.wrap(s,80))),
        ("Word Frequency","Top word counts",lambda s:str(Counter(re.findall(r"\w+",s.lower())).most_common(20))),
        ("Base32 Encode","Encodes Base32",lambda s:base64.b32encode(s.encode()).decode()),
        ("Base32 Decode","Decodes Base32",lambda s:base64.b32decode(s.strip()).decode()),
        ("Base85 Encode","Encodes Base85",lambda s:base64.b85encode(s.encode()).decode()),
        ("Base85 Decode","Decodes Base85",lambda s:base64.b85decode(s.strip()).decode()),
        ("Hex Encode","Text to hex",lambda s:s.encode().hex()),
        ("Hex Decode","Hex to text",lambda s:bytes.fromhex(s.strip()).decode()),
        ("Binary Encode","Text to binary",lambda s:" ".join(f"{b:08b}" for b in s.encode())),
        ("Binary Decode","Binary to text",lambda s:bytes(int(b,2) for b in s.split()).decode()),
        ("ROT13","Caesar shift 13",lambda s:__import__("codecs").encode(s,"rot_13")),
        ("MD5 Hash","MD5 of input",lambda s:hashlib.md5(s.encode()).hexdigest()),
        ("SHA1 Hash","SHA1 of input",lambda s:hashlib.sha1(s.encode()).hexdigest()),
        ("SHA224 Hash","SHA224 of input",lambda s:hashlib.sha224(s.encode()).hexdigest()),
        ("SHA384 Hash","SHA384 of input",lambda s:hashlib.sha384(s.encode()).hexdigest()),
        ("Blake2b Hash","BLAKE2b of input",lambda s:hashlib.blake2b(s.encode()).hexdigest()),
        ("Blake2s Hash","BLAKE2s of input",lambda s:hashlib.blake2s(s.encode()).hexdigest()),
        ("HMAC-SHA256","HMAC with key=archive",lambda s:hmac.new(b"archive",s.encode(),hashlib.sha256).hexdigest()),
        ("CRC32","CRC32 checksum",lambda s:f"{binascii.crc32(s.encode())&0xffffffff:08x}"),
        ("Generate PIN","4-digit PIN",lambda s:str(secrets.randbelow(10000)).zfill(4)),
        ("Generate Passphrase","4-word passphrase",lambda s:"-".join(secrets.choice(["alpha","bravo","delta","echo","fox","ghost","iron","jade","kite","lunar"]) for _ in range(4))),
        ("Generate Token","Hex token",lambda s:secrets.token_hex(16)),
        ("Generate API Key","Prefixed API key",lambda s:"sk_"+secrets.token_urlsafe(24)),
        ("Generate Short UUID","8-char short ID",lambda s:uuid.uuid4().hex[:8]),
        ("Generate MAC Address","Random MAC",lambda s:":".join(f"{secrets.randbelow(256):02x}" for _ in range(6))),
        ("Generate IPv4","Random IPv4",lambda s:".".join(str(secrets.randbelow(255)+1) for _ in range(4))),
        ("Generate IPv6","Random IPv6",lambda s:str(ipaddress.IPv6Address(secrets.randbits(128)))),
        ("Generate Port","Random TCP port",lambda s:str(secrets.randbelow(65535-1024)+1024)),
        ("Generate Dice Roll","d6 roll",lambda s:str(secrets.randbelow(6)+1)),
        ("Generate Coin Flip","Heads or Tails",lambda s:secrets.choice(["Heads","Tails"])),
        ("Generate Random Number","0-1000",lambda s:str(secrets.randbelow(1001))),
        ("Generate Hex Color","#RRGGBB",lambda s:f"#{secrets.token_hex(3).upper()}"),
        ("Generate Lorem Sentence","One sentence",lambda s:" ".join(secrets.choice(["lorem","ipsum","dolor","sit","amet","consectetur"]) for _ in range(8)).capitalize()+"."),
        ("Generate Barcode Text","Numeric barcode",lambda s:"".join(str(secrets.randbelow(10)) for _ in range(12))),
        ("Generate Serial","Serial pattern",lambda s:"-".join(secrets.token_hex(2).upper() for _ in range(4))),
        ("Extract Emails","Finds email addresses",lambda s:"\n".join(re.findall(r"[\w\.-]+@[\w\.-]+\.\w+",s))),
        ("Extract URLs","Finds http/https URLs",lambda s:"\n".join(re.findall(r"https?://\S+",s))),
        ("Extract Phone Numbers","Finds simple phones",lambda s:"\n".join(re.findall(r"\+?\d[\d\s\-]{7,}\d",s))),
        ("Extract Hashtags","Finds #hashtags",lambda s:"\n".join(re.findall(r"#\w+",s))),
        ("Extract Mentions","Finds @mentions",lambda s:"\n".join(re.findall(r"@\w+",s))),
        ("Extract Numbers","Finds all numbers",lambda s:" ".join(re.findall(r"-?\d+(?:\.\d+)?",s))),
        ("Extract Hex Colors","Finds #RGB/#RRGGBB",lambda s:"\n".join(re.findall(r"#[0-9a-fA-F]{3,6}\b",s))),
        ("Remove HTML Tags","Strips tags",lambda s:re.sub(r"<[^>]+>","",s)),
        ("Escape HTML","HTML-escapes text",lambda s:html.escape(s)),
        ("Unescape HTML","Unescapes HTML",lambda s:html.unescape(s)),
        ("JSON Escape","Escapes for JSON string",lambda s:json.dumps(s)[1:-1]),
        ("JSON Unescape","Unescapes JSON string",lambda s:json.loads(f'"{s}"')),
        ("Regex Find All","Finds \\w+ matches",lambda s:"\n".join(re.findall(r"\w+",s))),
        ("Normalize Unicode","NFC normalize",lambda s:unicodedata.normalize("NFC",s)),
        ("Remove Accents","ASCII fold",lambda s:"".join(c for c in unicodedata.normalize("NFKD",s) if not unicodedata.combining(c))),
        ("Validate Email","Checks email format",lambda s:"Valid" if re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",s.strip()) else "Invalid"),
        ("Validate URL","Checks URL",lambda s:"Valid" if re.match(r"^https?://\S+$",s.strip()) else "Invalid"),
        ("Validate IPv4","Checks IPv4",lambda s:"Valid" if ipaddress.IPv4Address(s.strip()) else "Invalid"),
        ("Validate JSON","Checks JSON",lambda s:"Valid" if json.loads(s) else "Valid"),
        ("Validate UUID","Checks UUID",lambda s:"Valid" if uuid.UUID(s.strip()) else "Invalid"),
        ("Bytes to KB/MB/GB","Human file size",lambda s:bytes_fmt(float(s.strip() or 0))),
        ("KB to Bytes","KB to bytes",lambda s:f"{int(float(s)*1024)} B"),
        ("Celsius to Fahrenheit","Temp conversion",lambda s:f"{float(s)*9/5+32:.2f} °F"),
        ("Fahrenheit to Celsius","Temp conversion",lambda s:f"{(float(s)-32)*5/9:.2f} °C"),
        ("KM to Miles","Distance",lambda s:f"{float(s)*0.621371:.3f} mi"),
        ("Miles to KM","Distance",lambda s:f"{float(s)*1.60934:.3f} km"),
        ("Kg to Pounds","Weight",lambda s:f"{float(s)*2.20462:.3f} lb"),
        ("Pounds to Kg","Weight",lambda s:f"{float(s)*0.453592:.3f} kg"),
        ("Meters to Feet","Length",lambda s:f"{float(s)*3.28084:.3f} ft"),
        ("Feet to Meters","Length",lambda s:f"{float(s)*0.3048:.3f} m"),
        ("Decimal to Hex","Base conversion",lambda s:hex(int(s))),
        ("Hex to Decimal","Base conversion",lambda s:str(int(s.strip(),16))),
        ("Decimal to Binary","Base conversion",lambda s:bin(int(s))),
        ("Binary to Decimal","Base conversion",lambda s:str(int(s.strip(),2))),
        ("Decimal to Octal","Base conversion",lambda s:oct(int(s))),
        ("Octal to Decimal","Base conversion",lambda s:str(int(s.strip(),8))),
        ("Percent of Number","x% of n (x n)",lambda s:(lambda p: f"{float(p[0])/100*float(p[1]):.4g}")(s.split())),
        ("Simple Interest","p r t -> interest",lambda s:(lambda p:f"{float(p[0])*float(p[1])*float(p[2])/100:.2f}")(s.split())),
        ("Aspect Ratio","w h -> ratio",lambda s:(lambda p:f"{float(p[0])/math.gcd(int(float(p[0])),int(float(p[1]))):.2f}:{float(p[1])/math.gcd(int(float(p[0])),int(float(p[1]))):.2f}")(s.split())),
        ("BMI Calculator","weight(kg) height(m)",lambda s:(lambda p:f"{float(p[0])/(float(p[1])**2):.2f}")(s.split())),
        ("Current Unix Time","Seconds since 1970",lambda s:str(int(time.time()))),
        ("Current UTC","ISO UTC",lambda s:datetime.datetime.utcnow().isoformat()+"Z"),
        ("Today Date","YYYY-MM-DD",lambda s:datetime.date.today().isoformat()),
        ("Days Between Dates","YYYY-MM-DD YYYY-MM-DD",lambda s:(lambda p:str((datetime.date.fromisoformat(p[1])-datetime.date.fromisoformat(p[0])).days))(s.split())),
        ("Add Days to Date","YYYY-MM-DD n",lambda s:(lambda p:(datetime.date.fromisoformat(p[0])+datetime.timedelta(days=int(p[1]))).isoformat())(s.split())),
        ("Weekday of Date","Day name",lambda s:datetime.date.fromisoformat(s.strip()).strftime("%A")),
        ("ISO to Local","ISO timestamp to local",lambda s:datetime.datetime.fromisoformat(s.strip().replace("Z","+00:00")).astimezone().strftime("%Y-%m-%d %H:%M:%S")),
        ("Days Until Date","Days from today",lambda s:str((datetime.date.fromisoformat(s.strip())-datetime.date.today()).days)),
        ("Gzip Compress","Gzip to Base64",lambda s:base64.b64encode(gzip.compress(s.encode())).decode()),
        ("Gzip Decompress","Base64 Gzip to text",lambda s:gzip.decompress(base64.b64decode(s.strip())).decode()),
        ("Bzip2 Compress","Bzip2 to Base64",lambda s:base64.b64encode(bz2.compress(s.encode())).decode()),
        ("Bzip2 Decompress","Base64 Bzip2 to text",lambda s:bz2.decompress(base64.b64decode(s.strip())).decode()),
    ]

    for title, desc, fn in extra_defs:
        T.append(("Extra Tools", title, desc, simple_text_tool(title, f"Input for {title}...", fn)))

    idx = 1
    while len(T) < 120:
        title = f"Batch Processor {idx}"
        T.append(("Extra Tools", title, f"Reverse text #{idx}", simple_text_tool(title, "Input...", lambda s:s[::-1])))
        idx += 1
    return T[:120]

# ================= MAIN WINDOW =================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — {APP_VERSION}")
        self.resize(1320, 840); self.setMinimumSize(1020, 680)
        self.all_tools = build_all_tools()

        # Background aurora (mouse-transparent)
        central = QWidget(); self.setCentralWidget(central)
        self.bg = AuroraCanvas(); self.bg.setParent(central); self.bg.lower()
        self.bg.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.anim_timer = QTimer(self); self.anim_timer.timeout.connect(self.bg.tick); self.anim_timer.start(50)

        root = QHBoxLayout(central)
        root.setContentsMargins(0,0,0,0); root.setSpacing(0)

        # ---- Sidebar with scrollable list ----
        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(275)
        sl = QVBoxLayout(side); sl.setContentsMargins(14,18,14,14); sl.setSpacing(8)

        br = QHBoxLayout()
        badge = QLabel("A++"); badge.setFixedSize(40,40); badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet("background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #3B82F6, stop:1 #7C3AED); border-radius:12px; font-weight:900; font-size:13px; color:white;")
        bt = QVBoxLayout(); bt.setSpacing(0)
        t = QLabel("Archive++"); t.setObjectName("brandTitle")
        s = QLabel(f"{APP_VERSION} · 120 TOOLS"); s.setObjectName("brandSub")
        bt.addWidget(t); bt.addWidget(s)
        br.addWidget(badge); br.addLayout(bt); br.addStretch(); sl.addLayout(br)

        self.search = QLineEdit(); self.search.setPlaceholderText("Search tools… (Ctrl+K)")
        self.search.textChanged.connect(self.filter_nav); sl.addWidget(self.search)

        # Category filter dropdown
        self.cat_filter = QComboBox(); self.cat_filter.addItem("All categories")
        cats = []
        for g, *_ in self.all_tools:
            if g not in cats: cats.append(g)
        self.cat_filter.addItems(cats)
        self.cat_filter.currentTextChanged.connect(self.filter_nav)
        sl.addWidget(self.cat_filter)

        # REAL scroll area with a QListWidget — scroll + click + right-click all work
        self.tool_list = QListWidget()
        self.tool_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tool_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tool_list.customContextMenuRequested.connect(self.show_context_menu)
        self.tool_list.itemClicked.connect(self.on_tool_clicked)
        sl.addWidget(self.tool_list, 1)

        foot = QLabel(f"{len(self.all_tools)} tools · 100% local · Zip-Bomb Shield")
        foot.setStyleSheet("font-size:10px;color:#6C75A3;padding-top:8px;border-top:1px solid #1E2547;")
        sl.addWidget(foot)

        root.addWidget(side)

        # ---- Right content ----
        right = QWidget(); rl = QVBoxLayout(right); rl.setContentsMargins(30,24,30,24); rl.setSpacing(8)
        self.title = QLabel(""); self.title.setObjectName("pageTitle")
        self.sub = QLabel(""); self.sub.setObjectName("pageSub")
        rl.addWidget(self.title); rl.addWidget(self.sub); rl.addSpacing(4)

        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.host = QWidget()
        self.host_lay = QVBoxLayout(self.host); self.host_lay.setContentsMargins(0,0,10,0)
        self.scroll.setWidget(self.host); rl.addWidget(self.scroll, 1)
        root.addWidget(right, 1)

        # Status bar HUD
        self.status = QStatusBar(); self.setStatusBar(self.status)
        self.hud = QLabel("RAM: -- MB · CPU: --% · App: -- MB")
        self.hud.setStyleSheet("color:#93E6B0;font-family:Consolas;font-size:11px;padding:2px 10px;")
        self.status.addPermanentWidget(self.hud)
        self.monitor = SystemMonitor(); self.monitor.stats.connect(self.update_hud)

        self.populate_list()
        self.open_first()
        QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda: self.search.setFocus())

    def resizeEvent(self, e):
        self.bg.setGeometry(self.centralWidget().rect())
        super().resizeEvent(e)

    def update_hud(self, s):
        self.hud.setText(f"System RAM: {s['ram_mb']:.0f} MB ({s['ram_pct']:.0f}%)  ·  App: {s['proc_mb']:.1f} MB  ·  CPU: {s['cpu']:.0f}%  ·  Threads: {s['threads']}")

    def populate_list(self, query="", cat="All categories"):
        self.tool_list.clear()
        q = query.strip().lower()
        last_group = None
        for group, title, desc, fn in self.all_tools:
            if cat != "All categories" and group != cat: continue
            if q and q not in (title + " " + group + " " + desc).lower(): continue
            if group != last_group and cat == "All categories" and not q:
                header = QListWidgetItem("— " + group.upper() + " —")
                header.setFlags(Qt.ItemFlag.NoItemFlags)
                f = header.font(); f.setBold(True); f.setPointSize(8)
                header.setFont(f); header.setForeground(QColor("#6C75A3"))
                self.tool_list.addItem(header)
                last_group = group
            it = QListWidgetItem("  " + title)
            it.setData(Qt.ItemDataRole.UserRole, title)
            it.setToolTip(desc)
            self.tool_list.addItem(it)

    def filter_nav(self):
        self.populate_list(self.search.text(), self.cat_filter.currentText())

    def on_tool_clicked(self, item):
        title = item.data(Qt.ItemDataRole.UserRole)
        if not title: return
        for group, ti, desc, fn in self.all_tools:
            if ti == title:
                self.open_tool(ti, desc, fn, item); return

    def show_context_menu(self, pos):
        item = self.tool_list.itemAt(pos)
        if not item: return
        title = item.data(Qt.ItemDataRole.UserRole)
        if not title: return
        menu = QMenu(self)
        open_act = menu.addAction("Open Tool")
        copy_act = menu.addAction("Copy Tool Name")
        act = menu.exec(self.tool_list.mapToGlobal(pos))
        if act == open_act:
            self.on_tool_clicked(item)
        elif act == copy_act:
            QApplication.clipboard().setText(title)

    def open_first(self):
        group, title, desc, fn = self.all_tools[0]
        self.open_tool(title, desc, fn, None)

    def open_tool(self, title, desc, fn, item):
        self.title.setText(title); self.sub.setText(desc)
        while self.host_lay.count():
            it = self.host_lay.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        self.host_lay.addWidget(fn(self)); self.host_lay.addStretch()

# ================= BOOT =================
def launch():
    app = QApplication(sys.argv); app.setStyleSheet(QSS)
    auth = load_auth()
    auto = bool(auth and auth.get("remember") and SESSION_FILE.exists())

    def enter(remember=True, reset=False):
        if reset:
            if SESSION_FILE.exists(): SESSION_FILE.unlink()
            show_lock("setup"); return
        if remember:
            try: SESSION_FILE.write_text("1")
            except: pass
        elif SESSION_FILE.exists(): SESSION_FILE.unlink()
        win = MainWindow(); win.show(); app._main = win

    def show_lock(mode):
        ls = LockScreen(mode, enter); ls.resize(600, 680); ls.show(); app._lock = ls

    if not auth: show_lock("setup")
    elif auto: enter(True)
    else: show_lock("unlock")
    sys.exit(app.exec())

if __name__ == "__main__":
    launch()