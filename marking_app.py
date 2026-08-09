from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from string import Template

from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QBrush
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSplitter,
    QTextEdit, QVBoxLayout, QWidget,
)

import pdf_extractor
import ocr_engine
import evaluator_core
import autofiller

# ===========================================================================
#  SETTINGS
# ===========================================================================
OPENROUTER_API_KEY = "Your key here"  # or leave blank to use env var OPENROUTER_API_KEY
IMAGES_DIR_NAME    = pdf_extractor.DEFAULT_IMAGES_DIR_NAME
DEFAULT_DPI        = pdf_extractor.DEFAULT_DPI
DELAY_BTW_IMAGES   = ocr_engine.DEFAULT_DELAY_BETWEEN_IMAGES


def resolve_api_key() -> str:
    key = (OPENROUTER_API_KEY or "").strip()
    if key and "openrouter key" not in key.lower() and "paste" not in key.lower():
        return key
    return (os.environ.get("OPENROUTER_API_KEY") or "").strip()


# ===========================================================================
#  PALETTE  — neon green on pure black (matrix / terminal aesthetic)
# ===========================================================================
P = {
    "bg":          "#060606",
    "surface":     "#0D0D0D",
    "raised":      "#111111",
    "hover":       "#161616",
    "selected":    "#0A1A0A",
    "border":      "#1A2A1A",
    "borderHi":    "#2A4A2A",
    "text":        "#FFFFFF",
    "textDim":     "#B0C8B0",
    "textMuted":   "#4A7A4A",
    "textOff":     "#2A3A2A",
    "green":       "#39FF14",
    "greenDark":   "#00CC0F",
    "greenQuiet":  "#001A00",
    "orange":      "#39FF14",
    "orangeDark":  "#00CC0F",
    "orangeQuiet": "#001A00",
    "onAccent":    "#0C0C0C",
    "ok":          "#39FF14",
    "okQuiet":     "#001A00",
    "bad":         "#E04040",
    "badQuiet":    "#280808",
    "warn":        "#39FF14",
    "sans":  "'Inter', 'Segoe UI', Arial, sans-serif",
    "serif": "'Times New Roman MT', 'Times New Roman', Georgia, serif",
    "mono":  "'Cascadia Mono', Consolas, monospace",
}

SS = Template("""
QWidget { font-family: $sans; font-size: 13px; color: $text; background: $bg; }
QLabel  { background: transparent; }
QMainWindow, QWidget#root { background: $bg; }

/* title bar */
QFrame#titlebar { background: $surface; border-bottom: 2px solid $green; }
QLabel#appName  { font-family: $serif; font-size: 17px; font-weight: 700; color: $green; }
QLabel#appSub   { font-size: 10px; font-weight: 600; color: $textMuted; letter-spacing: 2px; }
QLabel#appBadge { font-family: $mono; font-size: 10px; color: $green;
                  padding: 2px 8px; border: 2px solid $green; border-radius: 10px;
                  font-weight: 700; }

/* cards */
QFrame#card  { background: $surface; border: 1px solid $border;
               border-radius: 12px; border-top: 2px solid $borderHi; }
QFrame#card[state="active"] { border-top-color: $green; border-top-width: 3px; }
QFrame#card[state="done"]   { border-top-color: $greenDark; border-top-width: 2px; }
QFrame#panel { background: $surface; border: 1px solid $border; border-radius: 12px; }

/* step numbers */
QLabel#stepNum { font-family: $serif; font-size: 13px; font-weight: 700;
                 border-radius: 14px; background: $raised; color: $textMuted;
                 border: 1px solid $border; }
QLabel#stepNum[state="active"] { background: $greenQuiet; color: $green; border: 2px solid $green; }
QLabel#stepNum[state="done"]   { background: $okQuiet;    color: $green; border: 1px solid $greenDark; }

/* labels */
QLabel#cardTitle  { font-size: 13px; font-weight: 700; color: $text; }
QLabel#fieldLabel { font-size: 11px; font-weight: 600; color: $textMuted; letter-spacing: 1px; margin-top: 4px; }
QLabel#hint       { font-size: 12px; color: $textMuted; }
QLabel#stage      { font-size: 12px; color: $textDim; }
QLabel#fileName   { font-family: $mono; font-size: 11px; color: $green; font-weight: 600; }
QLabel#panelTitle { font-size: 10px; font-weight: 700; color: $textMuted; letter-spacing: 2px; }
QLabel#evalResult { font-size: 13px; color: $textDim; line-height: 1.5; }
QLabel#scoreChip  { font-family: $serif; font-size: 24px; font-weight: 700; color: $green; }
QLabel#notice { background: $badQuiet !important; color: $bad; border: 1px solid $bad;
                border-radius: 8px; padding: 10px 14px; font-size: 12px; }

/* buttons */
QPushButton#cta { background: $green; color: $onAccent;
                  border: 2px solid $green; border-radius: 8px;
                  padding: 0 22px; min-height: 44px; font-size: 13px; font-weight: 700; }
QPushButton#cta:hover    { background: $greenDark; border-color: #80FF60; }
QPushButton#cta:pressed  { background: #00AA00; border-color: $green; }
QPushButton#cta:disabled { background: $raised; color: $textOff; border: 1px solid $border; }

QPushButton#standard { background: $raised; color: $text; border: 1px solid $borderHi;
                       border-radius: 8px; padding: 0 22px; min-height: 44px;
                       font-size: 13px; font-weight: 600; }
QPushButton#standard:hover    { background: $greenQuiet; border: 2px solid $green; color: $green; }
QPushButton#standard:pressed  { background: $surface; border-color: $greenDark; }
QPushButton#standard:disabled { background: $surface; color: $textOff; border-color: $border; }

QPushButton#quiet { background: transparent; color: $textMuted; border: 1px solid $border;
                    border-radius: 6px; padding: 0 12px; min-height: 28px;
                    font-size: 11px; font-weight: 600; letter-spacing: 0.5px; }
QPushButton#quiet:hover    { color: $green; border: 2px solid $green; background: $greenQuiet; }
QPushButton#quiet:disabled { color: $textOff; border-color: $border; }

/* progress */
QProgressBar { background: $raised; border: 1px solid $border; border-radius: 3px;
               min-height: 7px; max-height: 7px; }
QProgressBar::chunk { background: $green; border-radius: 3px; min-height: 6px; }

/* lists */
QListWidget { background: $raised; border: 1px solid $border;
              border-radius: 8px; padding: 4px; outline: none; }
QListWidget::item { padding: 6px 10px; border-radius: 6px;
                    border-left: 2px solid transparent; color: $textDim; }
QListWidget#answerList { font-family: $mono; font-size: 11px; }
QListWidget#answerList::item { padding: 10px 12px; margin: 2px 0; border-radius: 6px; border-left: 2px solid transparent; color: $textDim; }
QListWidget#answerList::item:hover    { background: $hover; color: $text; }
QListWidget#answerList::item:selected { background: $greenQuiet; color: $green;
                                        border-left: 3px solid $green; font-weight: 600; }
QListWidget#feedList { background: transparent; border: none; padding: 0;
                       font-family: $mono; font-size: 11px; }
QListWidget#feedList::item { padding: 4px 2px; border-left: none; }

/* text areas */
QTextEdit#transcript { background: $raised; border: 1px solid $border; border-radius: 8px;
                       padding: 20px 18px; font-family: $mono; font-size: 13px; color: $text;
                       selection-background-color: $greenQuiet; selection-color: $green; }
QTextEdit#inputField { background: $raised; border: 1px solid $border; border-radius: 6px;
                       padding: 12px 14px; font-family: $sans; font-size: 12px; color: $text; }
QTextEdit#inputField:focus { border: 2px solid $green; }

/* status bar */
QFrame#statusbar { background: $surface; border-top: 1px solid $border; }
QLabel#statusKey { font-size: 10px; font-weight: 700; color: $textMuted; letter-spacing: 1.5px; }
QLabel#statusVal { font-family: $mono; font-size: 11px; color: $textDim; }
QLabel#statusDot { font-size: 10px; color: $green; font-weight: 700; }

/* dialogs */
QMessageBox { background: $surface; }
QMessageBox QLabel { color: $text; font-size: 13px; }
QMessageBox QPushButton { background: $raised; color: $text; border: 1px solid $borderHi;
                          border-radius: 6px; min-width: 80px; min-height: 28px; font-size: 12px; }
QMessageBox QPushButton:hover { background: $hover; border-color: $green; color: $green; }

/* scrollbars */
QScrollBar:vertical { background: transparent; width: 6px; margin: 2px; }
QScrollBar::handle:vertical { background: $borderHi; border-radius: 3px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: $textOff; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical,  QScrollBar::sub-page:vertical  { background: none; }

/* splitter */
QSplitter::handle { background: $border; }
QSplitter::handle:horizontal { width: 1px; }
""").substitute(P)

FEED = {
    "info":    ("·", P["textMuted"]),
    "success": ("+", P["green"]),
    "waiting": ("~", P["green"]),
    "problem": ("!", P["bad"]),
}


def dark_titlebar(w: QWidget) -> None:
    try:
        import ctypes
        v = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            int(w.winId()), 20, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


# ===========================================================================
#  ORBIT LOADER
# ===========================================================================
class OrbitLoader(QWidget):
    def __init__(self, parent=None, size=64):
        super().__init__(parent)
        self._sz   = size
        self._angle = 0
        self.setFixedSize(size, size)
        self._t = QTimer(self)
        self._t.timeout.connect(self._tick)

    def start(self):  self._t.start(16);  self.show()
    def stop(self):   self._t.stop();     self.hide()

    def _tick(self):
        self._angle = (self._angle + 4) % 360
        self.update()

    def paintEvent(self, _):
        import math
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx = cy = self._sz / 2
        r = self._sz * 0.34
        p.setPen(QPen(QColor(P["border"]), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(int(cx - r), int(cy - r), int(r*2), int(r*2))
        for off, col, dia in [(0, P["green"], 10), (120, "#00CC0F", 7), (240, P["textMuted"], 5)]:
            a = math.radians(self._angle + off)
            dx, dy = cx + r*math.cos(a), cy + r*math.sin(a)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor(col)))
            p.drawEllipse(int(dx - dia/2), int(dy - dia/2), dia, dia)
        p.end()


class LoaderOverlay(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setStyleSheet(f"background: rgba(4,10,4,225); border-radius: 12px; border: 1px solid {P['border']};")
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(16)
        self.spinner = OrbitLoader(size=64)
        lay.addWidget(self.spinner, alignment=Qt.AlignCenter)
        self._label = QLabel("Working…")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setStyleSheet(f"color:{P['textDim']}; font-size:13px; background:transparent;")
        lay.addWidget(self._label)
        self._sub = QLabel("")
        self._sub.setAlignment(Qt.AlignCenter)
        self._sub.setStyleSheet(f"color:{P['green']}; font-family:{P['mono']}; font-size:11px; background:transparent;")
        lay.addWidget(self._sub)
        self.hide()

    def start(self, label="Working…"):
        self._label.setText(label)
        self._sub.setText("")
        self.resize(self.parent().size())
        self.spinner.start()
        self.show(); self.raise_()

    def stop(self):
        self.spinner.stop(); self.hide()

    def set_stage(self, t: str):
        self._sub.setText(t)

    def resizeEvent(self, _):
        if self.parent(): self.resize(self.parent().size())


# ===========================================================================
#  WORKERS
# ===========================================================================
class ExtractWorker(QThread):
    """Step 1 — PDF → images + OCR."""
    note        = pyqtSignal(str, str)
    stage       = pyqtSignal(str)
    indeterminate = pyqtSignal(bool)
    progress    = pyqtSignal(int, int)
    result_ready = pyqtSignal(int, dict)
    finished_ok = pyqtSignal(list)
    failed      = pyqtSignal(str)

    def __init__(self, pdf_path, images_dir, api_key):
        super().__init__()
        self.pdf_path   = pdf_path
        self.images_dir = images_dir
        self.api_key    = api_key
        self._cur = 0; self._tot = 0

    def _log_extract(self, raw):
        m = re.match(r"Page (\d+): (\d+) answer box", raw.strip())
        if m:
            pg, ct = m.group(1), int(m.group(2))
            if ct: self.note.emit(f"Page {pg} — {ct} answer{'s' if ct>1 else ''} found.", "info")

    def _log_ocr(self, raw):
        t = raw.strip()
        m = re.match(r"\[(\d+)/(\d+)\]", t)
        if m:
            self._cur, self._tot = int(m.group(1)), int(m.group(2))
            self.stage.emit(f"Reading answer {self._cur} of {self._tot}…"); return
        if t.startswith("done"):
            self.note.emit(f"Answer {self._cur} read.", "success"); return
        if t.startswith("failed"):
            self.note.emit(f"Answer {self._cur} could not be read.", "problem"); return
        if "rate limited" in t or "waiting" in t:
            self.note.emit("Service busy — waiting a moment.", "waiting")

    def run(self):
        try:
            self.indeterminate.emit(True)
            self.stage.emit("Opening answer sheet…")
            self.note.emit("Opening answer sheet.", "info")
            paths = pdf_extractor.extract_answer_images(
                self.pdf_path, output_dir=self.images_dir,
                dpi=DEFAULT_DPI, log=self._log_extract)
            if not paths:
                raise RuntimeError("No answer boxes found in this PDF.")
            self.note.emit(f"{len(paths)} answer{'s' if len(paths)>1 else ''} located.", "success")
            self.indeterminate.emit(False)
            self.progress.emit(0, len(paths))
            self.stage.emit(f"Reading answer 1 of {len(paths)}…")

            def on_result(idx, res):
                self.result_ready.emit(idx, res)

            results = ocr_engine.extract_text_from_images(
                paths, api_key=self.api_key,
                log=self._log_ocr, progress=self.progress.emit,
                on_result=on_result, delay_between_images=DELAY_BTW_IMAGES)
            self.finished_ok.emit(results)
        except Exception as e:
            self.indeterminate.emit(False)
            self.failed.emit(str(e))


class EvalWorker(QThread):
    """Step 2 — evaluate one answer via LLM."""
    finished_ok = pyqtSignal(dict, int)
    failed      = pyqtSignal(str)

    def __init__(self, question, model_answer, student_answer, answer_no, api_key):
        super().__init__()
        self.question       = question
        self.model_answer   = model_answer
        self.student_answer = student_answer
        self.answer_no      = answer_no
        self.api_key        = api_key

    def run(self):
        try:
            r = evaluator_core.evaluate_answer(
                self.question, self.model_answer, self.student_answer, self.api_key)
            self.finished_ok.emit(r, self.answer_no)
        except Exception as e:
            self.failed.emit(str(e))


# ===========================================================================
#  SHARED SURFACE HELPERS
# ===========================================================================
def restyle(w, name):
    w.setObjectName(name)
    w.style().unpolish(w); w.style().polish(w)

def set_prop(w, state):
    w.setProperty("state", state)
    w.style().unpolish(w); w.style().polish(w)

def panel_title(txt):
    l = QLabel(txt.upper()); l.setObjectName("panelTitle"); return l

def field_label(txt):
    l = QLabel(txt.upper()); l.setObjectName("fieldLabel"); return l


class StepCard(QFrame):
    def __init__(self, num, title):
        super().__init__()
        self.setObjectName("card"); self.setProperty("state", "idle")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 18); self.body.setSpacing(16)
        hdr = QHBoxLayout(); hdr.setSpacing(10)
        self.num_lbl = QLabel(num); self.num_lbl.setObjectName("stepNum")
        self.num_lbl.setProperty("state", "idle")
        self.num_lbl.setFixedSize(28, 28); self.num_lbl.setAlignment(Qt.AlignCenter)
        cap = QLabel(title); cap.setObjectName("cardTitle")
        hdr.addWidget(self.num_lbl); hdr.addWidget(cap, stretch=1)
        self.body.addLayout(hdr)

    def set_state(self, s):
        for w in (self, self.num_lbl): set_prop(w, s)


class Panel(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 18); self.body.setSpacing(16)


# ===========================================================================
#  MAIN WINDOW
# ===========================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Marking Assistant")
        self.resize(1320, 840); self.setMinimumSize(1100, 700)

        self.pdf_path   : str | None       = None
        self.results    : list             = []
        self.evaluations: dict             = {}   # {answer_no: {score, remarks}}
        self.worker     : ExtractWorker | None = None
        self.eval_worker: EvalWorker | None    = None
        self.api_key = resolve_api_key()

        root = QWidget(); root.setObjectName("root")
        self.setCentralWidget(root)
        shell = QVBoxLayout(root)
        shell.setContentsMargins(0,0,0,0); shell.setSpacing(0)
        shell.addWidget(self._mk_titlebar())

        body = QWidget(); body.setObjectName("root")
        cols = QHBoxLayout(body)
        cols.setContentsMargins(20,20,20,20); cols.setSpacing(18)
        cols.addWidget(self._mk_left_rail(), stretch=0)
        cols.addWidget(self._mk_workspace(), stretch=1)
        shell.addWidget(body, stretch=1)
        shell.addWidget(self._mk_statusbar())

        self._body = body
        self._loader = LoaderOverlay(body)

        self._refresh_steps()
        if not self.api_key:
            self._notice.setText(
                "No API key is configured. Add your OpenRouter key to the app before marking.")
            self._notice.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "_loader"): self._loader.resize(self._body.size())

    # ── Layout ─────────────────────────────────────────────────────────────

    def _mk_titlebar(self):
        bar = QFrame(); bar.setObjectName("titlebar"); bar.setFixedHeight(54)
        row = QHBoxLayout(bar); row.setContentsMargins(24,0,24,0); row.setSpacing(14)
        name = QLabel("Marking Assistant"); name.setObjectName("appName")
        sub  = QLabel("PDF ANSWER SHEET GRADER"); sub.setObjectName("appSub")
        badge = QLabel("v2"); badge.setObjectName("appBadge")
        row.addWidget(name); row.addSpacing(10); row.addWidget(sub)
        row.addStretch(1); row.addWidget(badge)
        return bar

    def _mk_left_rail(self):
        rail = QWidget(); rail.setObjectName("root"); rail.setFixedWidth(330)
        col  = QVBoxLayout(rail); col.setContentsMargins(0,0,0,0); col.setSpacing(14)

        # ── Card 1: Upload ──────────────────────────────────────────────
        self._card1 = StepCard("1", "Upload answer sheet")
        self._upload_btn = QPushButton("Choose PDF")
        self._upload_btn.setObjectName("cta")
        self._upload_btn.setCursor(Qt.PointingHandCursor)
        self._upload_btn.clicked.connect(self._on_upload)
        self._card1.body.addWidget(self._upload_btn)
        self._file_lbl = QLabel("No file chosen yet.")
        self._file_lbl.setObjectName("hint"); self._file_lbl.setWordWrap(True)
        self._card1.body.addWidget(self._file_lbl)
        col.addWidget(self._card1)

        # ── Card 2: Extract + OCR ───────────────────────────────────────
        self._card2 = StepCard("2", "Extract & read answers")
        self._notice = QLabel(); self._notice.setObjectName("notice")
        self._notice.setWordWrap(True); self._notice.hide()
        self._card2.body.addWidget(self._notice)
        self._extract_btn = QPushButton("Start extraction")
        self._extract_btn.setObjectName("standard")
        self._extract_btn.setCursor(Qt.PointingHandCursor)
        self._extract_btn.setEnabled(False)
        self._extract_btn.clicked.connect(self._on_extract)
        self._card2.body.addWidget(self._extract_btn)
        self._pbar = QProgressBar(); self._pbar.setTextVisible(False)
        self._pbar.setRange(0,100); self._pbar.setValue(0)
        self._card2.body.addWidget(self._pbar)
        self._stage_lbl = QLabel("Ready when you are.")
        self._stage_lbl.setObjectName("stage"); self._stage_lbl.setWordWrap(True)
        self._card2.body.addWidget(self._stage_lbl)
        col.addWidget(self._card2)

        # ── Card 3: Generate marked PDF ─────────────────────────────────
        self._card3 = StepCard("3", "Generate marked PDF")
        hint = QLabel("Evaluates answers and overlays scores on the original sheet.")
        hint.setObjectName("hint"); hint.setWordWrap(True)
        self._card3.body.addWidget(hint)
        self._gen_btn = QPushButton("Generate marked PDF")
        self._gen_btn.setObjectName("standard")
        self._gen_btn.setCursor(Qt.PointingHandCursor)
        self._gen_btn.setEnabled(False)
        self._gen_btn.clicked.connect(self._on_generate_pdf)
        self._card3.body.addWidget(self._gen_btn)
        col.addWidget(self._card3)

        # ── Progress feed ───────────────────────────────────────────────
        feed_panel = Panel(); feed_panel.body.addWidget(panel_title("Activity log"))
        self._feed = QListWidget(); self._feed.setObjectName("feedList")
        self._feed.setSelectionMode(QAbstractItemView.NoSelection)
        self._feed.setFocusPolicy(Qt.NoFocus)
        feed_panel.body.addWidget(self._feed, stretch=1)
        col.addWidget(feed_panel, stretch=1)
        return rail

    def _mk_workspace(self):
        """Right side: answer list | transcript + eval panel."""
        outer = Panel()

        # header
        hdr = QHBoxLayout(); hdr.setSpacing(10)
        hdr.addWidget(panel_title("Answers"))
        hdr.addStretch(1)
        self._copy_btn = QPushButton("Copy text")
        self._copy_btn.setObjectName("quiet")
        self._copy_btn.setCursor(Qt.PointingHandCursor)
        self._copy_btn.setEnabled(False)
        self._copy_btn.clicked.connect(self._on_copy)
        hdr.addWidget(self._copy_btn)
        outer.body.addLayout(hdr)

        # main splitter: answer list  |  right pane
        splitter = QSplitter(Qt.Horizontal)

        # answer list — fixed width, no outer margin
        self._ans_list = QListWidget(); self._ans_list.setObjectName("answerList")
        self._ans_list.setFixedWidth(200)
        self._ans_list.currentItemChanged.connect(self._on_answer_selected)
        splitter.addWidget(self._ans_list)

        # right pane — padded away from the splitter divider
        right = QWidget(); right.setObjectName("root")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(16, 0, 0, 0)   # 16px left gap from splitter
        right_lay.setSpacing(0)                       # manual spacing via addSpacing

        # ── Transcript ──────────────────────────────────────────────────
        right_lay.addWidget(field_label("Student answer (OCR — editable)"))
        right_lay.addSpacing(8)
        self._transcript = QTextEdit(); self._transcript.setObjectName("transcript")
        self._transcript.setPlaceholderText(
            "Extracted answer text appears here.\nSelect a question on the left.")
        right_lay.addWidget(self._transcript, stretch=3)

        right_lay.addSpacing(20)   # clear gap between transcript and eval form

        # ── Eval form: two columns side by side ─────────────────────────
        form_row = QHBoxLayout(); form_row.setSpacing(20); form_row.setContentsMargins(0,0,0,0)

        # left column — Question + Model Answer stacked
        form_left = QVBoxLayout(); form_left.setSpacing(0)

        form_left.addWidget(field_label("Question"))
        form_left.addSpacing(8)
        self._question_box = QTextEdit(); self._question_box.setObjectName("inputField")
        self._question_box.setMinimumHeight(75); self._question_box.setMaximumHeight(90)
        self._question_box.setPlaceholderText("Paste the question here…")
        form_left.addWidget(self._question_box)

        form_left.addSpacing(16)   # gap between question and model answer

        form_left.addWidget(field_label("Model answer"))
        form_left.addSpacing(8)
        self._model_box = QTextEdit(); self._model_box.setObjectName("inputField")
        self._model_box.setMinimumHeight(80); self._model_box.setMaximumHeight(100)
        self._model_box.setPlaceholderText("Paste the expected answer…")
        form_left.addWidget(self._model_box)

        form_row.addLayout(form_left, stretch=1)

        # right column — Evaluate button + score/remarks panel
        form_right = QVBoxLayout(); form_right.setSpacing(0)

        self._eval_btn = QPushButton("Evaluate answer")
        self._eval_btn.setObjectName("standard")
        self._eval_btn.setCursor(Qt.PointingHandCursor)
        self._eval_btn.setEnabled(False)
        self._eval_btn.clicked.connect(self._on_evaluate)
        form_right.addWidget(self._eval_btn)

        form_right.addSpacing(12)

        result_panel = QFrame()
        result_panel.setStyleSheet(
            f"background:{P['raised']}; border:1px solid {P['border']}; border-radius:8px;")
        rp_lay = QVBoxLayout(result_panel)
        rp_lay.setContentsMargins(18, 16, 18, 16); rp_lay.setSpacing(12)
        self._score_lbl = QLabel("—"); self._score_lbl.setObjectName("scoreChip")
        rp_lay.addWidget(self._score_lbl)
        self._remarks_lbl = QLabel("Fill in the question and model answer,\nthen press Evaluate.")
        self._remarks_lbl.setObjectName("evalResult"); self._remarks_lbl.setWordWrap(True)
        rp_lay.addWidget(self._remarks_lbl)
        rp_lay.addStretch(1)
        form_right.addWidget(result_panel, stretch=1)

        form_row.addLayout(form_right, stretch=1)
        right_lay.addLayout(form_row, stretch=2)

        splitter.addWidget(right)
        splitter.setSizes([200, 900])
        outer.body.addWidget(splitter, stretch=1)
        return outer

    def _mk_statusbar(self):
        bar = QFrame(); bar.setObjectName("statusbar"); bar.setFixedHeight(32)
        row = QHBoxLayout(bar); row.setContentsMargins(20,0,20,0); row.setSpacing(6)
        def pair(key, val):
            k = QLabel(key); k.setObjectName("statusKey"); row.addWidget(k)
            v = QLabel(val); v.setObjectName("statusVal"); row.addWidget(v)
            return v
        self._st_sheet = pair("SHEET", "none")
        row.addSpacing(20); self._st_read = pair("ANSWERS", "—")
        row.addSpacing(20); self._st_eval  = pair("EVALUATED", "—")
        row.addStretch(1)
        dot = QLabel("●"); dot.setObjectName("statusDot"); row.addWidget(dot)
        self._st_state = pair("", "idle")
        return bar

    # ── Step state ──────────────────────────────────────────────────────────

    def _refresh_steps(self):
        chosen = self.pdf_path is not None
        extracted = bool(self.results)
        has_eval  = bool(self.evaluations)
        ready     = bool(self.api_key)

        self._card1.set_state("done" if chosen    else "active")
        self._card2.set_state("done" if extracted else ("active" if chosen else "idle"))
        self._card3.set_state("active" if has_eval else ("idle"))

        restyle(self._upload_btn,  "standard" if chosen else "cta")
        restyle(self._extract_btn, "cta" if (chosen and not extracted and ready) else "standard")
        restyle(self._gen_btn,     "cta" if has_eval else "standard")

    # ── Feed ────────────────────────────────────────────────────────────────

    def _log(self, msg, level="info"):
        g, c = FEED.get(level, FEED["info"])
        item = QListWidgetItem(f"{g}  {msg}")
        item.setForeground(QColor(c))
        self._feed.addItem(item); self._feed.scrollToBottom()

    # ── Step 1: upload ──────────────────────────────────────────────────────

    def _on_upload(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose answer sheet", "", "PDF files (*.pdf)")
        if not path: return
        self.pdf_path = path
        self._file_lbl.setText(Path(path).name)
        restyle(self._file_lbl, "fileName")
        self._extract_btn.setEnabled(bool(self.api_key))
        self._stage_lbl.setText("Ready to extract answers.")
        self._st_sheet.setText(Path(path).name)
        self._st_state.setText("ready")
        self.results = []; self.evaluations = {}
        self._ans_list.clear(); self._transcript.clear()
        self._refresh_steps()

    # ── Step 2: extract + OCR ───────────────────────────────────────────────

    def _on_extract(self):
        if not self.pdf_path or not self.api_key: return
        self._feed.clear(); self._ans_list.clear()
        self._transcript.clear(); self.results = []; self.evaluations = {}
        self._eval_btn.setEnabled(False); self._gen_btn.setEnabled(False)
        self._upload_btn.setEnabled(False); self._extract_btn.setEnabled(False)
        self._extract_btn.setText("Extracting…")
        self._pbar.setValue(0); self._st_state.setText("working")
        self._loader.start("Reading answer sheet…")

        self.worker = ExtractWorker(self.pdf_path, str(Path.cwd()/IMAGES_DIR_NAME), self.api_key)
        self.worker.note.connect(self._log)
        self.worker.stage.connect(self._on_stage)
        self.worker.indeterminate.connect(self._set_indet)
        self.worker.progress.connect(self._on_progress)
        self.worker.result_ready.connect(self._on_result_ready)
        self.worker.finished_ok.connect(self._on_extracted)
        self.worker.failed.connect(self._on_extract_fail)
        self.worker.start()

    def _on_stage(self, t):
        self._stage_lbl.setText(t); self._loader.set_stage(t)

    def _set_indet(self, on):
        self._pbar.setRange(0, 0 if on else 100)

    def _on_progress(self, cur, tot):
        self._pbar.setRange(0, max(tot,1)); self._pbar.setValue(cur)
        self._st_read.setText(f"{cur}/{tot}")

    def _on_result_ready(self, idx, result):
        while len(self.results) <= idx: self.results.append(None)
        self.results[idx] = result
        ans_no = idx + 1
        ok = result.get("status") == "success"
        lbl = f"{'✓' if ok else '✗'}  Answer {ans_no}"
        item = QListWidgetItem(lbl)
        item.setForeground(QColor(P["text"] if ok else P["bad"]))
        while self._ans_list.count() < idx:
            self._ans_list.addItem(QListWidgetItem(f"…  Answer {self._ans_list.count()+1}"))
        self._ans_list.addItem(item)

    def _on_extracted(self, results):
        self.results = results
        self._loader.stop()
        self._upload_btn.setEnabled(True)
        self._extract_btn.setEnabled(True); self._extract_btn.setText("Re-extract")
        read  = sum(1 for r in results if r and r.get("status")=="success")
        total = len(results)
        self._pbar.setRange(0, max(total,1)); self._pbar.setValue(total)
        self._stage_lbl.setText(f"Done — {read} of {total} answers read.")
        self._log(f"Extraction complete. {read}/{total} answers read.", "success")
        self._st_read.setText(f"{read}/{total}"); self._st_state.setText("extracted")
        self._refresh_steps()
        if total: self._ans_list.setCurrentRow(0)
        QMessageBox.information(self, "Extraction complete",
            f"{read} of {total} answers were read.\n\n"
            "Select each answer, fill in the Question and Model Answer fields, "
            "then click Evaluate.")

    def _on_extract_fail(self, msg):
        self._loader.stop()
        self._upload_btn.setEnabled(True)
        self._extract_btn.setEnabled(True); self._extract_btn.setText("Start extraction")
        self._pbar.setValue(0); self._stage_lbl.setText("Extraction failed.")
        self._log("Extraction stopped.", "problem"); self._st_state.setText("failed")
        self._refresh_steps()
        b = QMessageBox(self); b.setIcon(QMessageBox.Warning)
        b.setWindowTitle("Extraction failed"); b.setText("Could not read the answer sheet.")
        b.setDetailedText(msg); b.exec_()

    # ── Step 2b: select answer ──────────────────────────────────────────────

    def _on_answer_selected(self, current, _prev):
        if current is None: self._copy_btn.setEnabled(False); return
        idx = self._ans_list.row(current)
        if idx >= len(self.results) or self.results[idx] is None: return
        result = self.results[idx]
        if result.get("status") == "success":
            self._transcript.setPlainText(result.get("extracted_text") or "")
            self._eval_btn.setEnabled(True); self._copy_btn.setEnabled(True)
        else:
            self._transcript.setPlainText(f"Answer {idx+1} could not be read.\n\nThe scan may be too faint or the box was not detected.")
            self._eval_btn.setEnabled(False); self._copy_btn.setEnabled(False)

        ans_no = idx + 1
        if ans_no in self.evaluations:
            ev = self.evaluations[ans_no]
            self._score_lbl.setText(f"{ev['score']}/10")
            self._remarks_lbl.setText("\n".join(f"· {r}" for r in ev["remarks"]))
        else:
            self._score_lbl.setText("—")
            self._remarks_lbl.setText("Not yet evaluated.")

    def _on_copy(self):
        QApplication.clipboard().setText(self._transcript.toPlainText())
        self._log("Answer text copied to clipboard.", "info")

    # ── Step 2c: evaluate ───────────────────────────────────────────────────

    def _on_evaluate(self):
        current = self._ans_list.currentItem()
        if current is None: return
        idx = self._ans_list.row(current)
        ans_no = idx + 1

        question = self._question_box.toPlainText().strip()
        model_ans = self._model_box.toPlainText().strip()
        student_ans = self._transcript.toPlainText().strip()

        if not question or not model_ans or not student_ans:
            QMessageBox.warning(self, "Missing information",
                "Fill in the Question and Model Answer fields before evaluating.")
            return

        self._eval_btn.setEnabled(False)
        self._eval_btn.setText("Evaluating…")
        self._score_lbl.setText("…"); self._remarks_lbl.setText("Sending to AI evaluator…")

        self.eval_worker = EvalWorker(question, model_ans, student_ans, ans_no, self.api_key)
        self.eval_worker.finished_ok.connect(self._on_eval_done)
        self.eval_worker.failed.connect(self._on_eval_fail)
        self.eval_worker.start()

    def _on_eval_done(self, result, ans_no):
        self._eval_btn.setEnabled(True); self._eval_btn.setText("Evaluate answer")
        if result.get("error"):
            self._score_lbl.setText("err")
            self._remarks_lbl.setText(f"Error: {result['error']}")
            self._log(f"Evaluation failed: {result['error']}", "problem"); return

        self.evaluations[ans_no] = {"score": result["score"], "remarks": result["remarks"]}
        self._score_lbl.setText(f"{result['score']}/10")
        self._remarks_lbl.setText("\n".join(f"· {r}" for r in result["remarks"]))
        self._log(f"Answer {ans_no} scored {result['score']}/10.", "success")

        # update list item
        idx = ans_no - 1
        item = self._ans_list.item(idx)
        if item:
            item.setText(f"✓  Answer {ans_no}  [{result['score']}/10]")
            item.setForeground(QColor(P["green"]))

        self._st_eval.setText(f"{len(self.evaluations)}")
        self._gen_btn.setEnabled(True)
        self._refresh_steps()

    def _on_eval_fail(self, msg):
        self._eval_btn.setEnabled(True); self._eval_btn.setText("Evaluate answer")
        self._score_lbl.setText("err"); self._remarks_lbl.setText(f"Error: {msg}")
        self._log(f"Evaluation error: {msg}", "problem")

    # ── Step 3: generate marked PDF ─────────────────────────────────────────

    def _on_generate_pdf(self):
        if not self.evaluations:
            QMessageBox.warning(self, "Nothing evaluated",
                "Evaluate at least one answer before generating the PDF."); return

        out, _ = QFileDialog.getSaveFileName(self, "Save marked PDF",
            "marked_output.pdf", "PDF files (*.pdf)")
        if not out: return

        scoring_list = [
            {"answer_no": no, "score": ev["score"], "remarks": ev["remarks"]}
            for no, ev in self.evaluations.items()
        ]
        self._log("Generating marked PDF…", "info")
        self._gen_btn.setEnabled(False); self._gen_btn.setText("Generating…")
        try:
            autofiller.generate_marked_pdf(
                self.pdf_path, scoring_list, out, log=lambda m: self._log(m, "info"))
            self._gen_btn.setEnabled(True); self._gen_btn.setText("Generate marked PDF")
            self._log("Marked PDF saved.", "success")
            self._st_state.setText("saved")
            QMessageBox.information(self, "PDF saved", f"Marked PDF saved to:\n{out}")
        except Exception as e:
            self._gen_btn.setEnabled(True); self._gen_btn.setText("Generate marked PDF")
            self._log(f"PDF generation failed: {e}", "problem")
            QMessageBox.critical(self, "PDF generation failed", str(e))


# ===========================================================================
#  ENTRY POINT
# ===========================================================================
def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setStyleSheet(SS)
    app.setFont(QFont("Inter", 9))
    win = MainWindow()
    win.show(); dark_titlebar(win)
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()