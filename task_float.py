#!/usr/bin/env python3
"""
TaskFloater v5 — 桌面悬浮任务管理
"""

import sys, json, os, uuid, copy
from datetime import date, timedelta, datetime
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QDialog, QDialogButtonBox,
    QPushButton, QLabel, QLineEdit, QScrollArea, QFrame, QFormLayout,
    QStackedWidget, QMenu, QSystemTrayIcon, QTextEdit, QSizePolicy,
)
from PySide6.QtCore import Qt, Signal, QTimer, QPropertyAnimation, QEasingCurve, QPoint
from PySide6.QtGui import QFont, QPainter, QColor, QPen, QCursor, QLinearGradient, QBrush, QIcon, QPixmap, QAction


def data_path():
    base = os.environ.get("APPDATA", os.path.expanduser("~"))
    folder = os.path.join(base, "TaskFloater")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "data.json")


def iso_week(d=None):
    if d is None:
        d = date.today()
    iso = d.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def next_iso_week():
    return iso_week(date.today() + timedelta(weeks=1))


def alpha(c, a):
    c = c.lstrip("#")
    r, g, b = int(c[:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return f"rgba({r},{g},{b},{a})"


def countdown_text(target):
    now = datetime.now()
    try:
        if "周" in target:
            weekday_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6}
            parts = target.split()
            wd_str = parts[0][1]
            time_str = parts[1]
            wd = weekday_map.get(wd_str, 4)
            h, m = map(int, time_str.split(":"))
            target_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
            days_ahead = wd - now.weekday()
            if days_ahead < 0 or (days_ahead == 0 and target_dt <= now):
                days_ahead += 7
            target_dt += timedelta(days=days_ahead)
        else:
            h, m = map(int, target.split(":"))
            target_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if target_dt <= now:
                target_dt += timedelta(days=1)
    except:
        return "--:--:--"
    diff = int((target_dt - now).total_seconds())
    if diff <= 0:
        return "00:00:00"
    hh, mm, ss = diff // 3600, (diff % 3600) // 60, diff % 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}"


ACCENTS = {
    "极光紫": {"a": "#7c3aed", "a2": "#a78bfa", "ah": "#6d28d9"},
    "薄荷绿": {"a": "#059669", "a2": "#34d399", "ah": "#047857"},
    "落日橙": {"a": "#ea580c", "a2": "#fb923c", "ah": "#c2410c"},
    "深海蓝": {"a": "#2563eb", "a2": "#60a5fa", "ah": "#1d4ed8"},
    "樱花粉": {"a": "#db2777", "a2": "#f472b6", "ah": "#be185d"},
    "远山灰": {"a": "#475569", "a2": "#94a3b8", "ah": "#334155"},
}
THEME_NAMES = list(ACCENTS.keys())


def build_theme(accent_key, dark=False):
    ac = ACCENTS[accent_key]
    a, a2, ah = ac["a"], ac["a2"], ac["ah"]
    shared = {
        "accent": a, "accent2": a2, "accent_hover": ah,
        "accent_alpha": alpha(a, 0.15), "accent2_alpha": alpha(a2, 0.25),
    }
    if dark:
        return {**shared, "mode": "dark",
            "glass": "rgba(22,22,36,0.88)", "glass_bar": alpha(a, 0.78),
            "text": "#e2e8f0", "text2": "#94a3b8", "text3": "#64748b",
            "border": "rgba(255,255,255,0.06)", "success": "#34d399", "danger": "#f87171",
            "tab_active": a, "tab_inactive": "rgba(100,116,139,0.15)",
            "tab_text_active": "#ffffff", "tab_text": "#94a3b8",
            "input_bg": "rgba(37,37,56,0.60)", "header_bg": alpha(a, 0.90),
            "header_text": "#e2e8f0", "card_bg": "rgba(42,42,62,0.40)",
            "hover": alpha(a, 0.10), "stats_bg": "rgba(0,0,0,0.20)",
            "progress_bg": "rgba(255,255,255,0.06)", "subtask_bg": "rgba(42,42,62,0.30)",
            "glass_border": "rgba(255,255,255,0.10)",}
    else:
        return {**shared, "mode": "light",
            "glass": "rgba(255,255,255,0.82)", "glass_bar": alpha(a, 0.82),
            "text": "#1e293b", "text2": "#64748b", "text3": "#94a3b8",
            "border": "rgba(0,0,0,0.05)", "success": "#10b981", "danger": "#ef4444",
            "tab_active": a, "tab_inactive": "rgba(148,163,184,0.15)",
            "tab_text_active": "#ffffff", "tab_text": "#64748b",
            "input_bg": "rgba(255,255,255,0.70)", "header_bg": alpha(a, 0.90),
            "header_text": "#ffffff", "card_bg": "rgba(255,255,255,0.45)",
            "hover": alpha(a, 0.08), "stats_bg": "rgba(0,0,0,0.03)",
            "progress_bg": "rgba(0,0,0,0.05)", "subtask_bg": "rgba(0,0,0,0.03)",
            "glass_border": "rgba(255,255,255,0.15)",}


class DataManager:

    def __init__(self):
        self.path = data_path()
        self.data = self._default()
        self.load()

    def _default(self):
        return {
            "theme": "极光紫", "dark": False, "pinned": False,
            "pos_x": None, "pos_y": None,
            "daily_date": "", "weekly_week": "",
            "daily": [], "weekly": {},
            "workflows": [],
            "daily_deadline": "18:00", "weekly_deadline": "周五 18:00",
            "history": {},  # "2026-06-14": [...]
            "expanded_tasks": [],  # 展开状态的 task id 列表
        }

    def load(self):
        try:
            with open(self.path) as f:
                loaded = json.load(f)
                self.data = {**self._default(), **loaded}
                self.data.setdefault("workflows", [])
                self.data.setdefault("history", {})
                self.data.setdefault("expanded_tasks", [])
                self.data.setdefault("daily_deadline", "18:00")
                self.data.setdefault("weekly_deadline", "周五 18:00")
        except Exception:
            self.data = self._default()
            self.save()
        self._migrate()

    def save(self):
        with open(self.path, "w") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def _migrate(self):
        changed = False
        today = date.today()
        today_str = today.isoformat()

        # 天变更 → 存档历史 → 清空
        if self.data.get("daily_date") != today_str and self.data.get("daily_date"):
            old_date = self.data["daily_date"]
            old_tasks = self.data.get("daily", [])
            if old_tasks:
                self.data.setdefault("history", {})[old_date] = old_tasks
            self.data["daily"] = []
            self.data["daily_date"] = today_str
            changed = True

        elif self.data.get("daily_date") != today_str:
            self.data["daily_date"] = today_str
            changed = True

        # 周变更
        cw = iso_week(today)
        nw = next_iso_week()
        wk = self.data.setdefault("weekly", {})

        stored_wk = self.data.get("weekly_week", "")
        wk.setdefault(cw, [])
        wk.setdefault(nw, [])

        if stored_wk != cw:
            if stored_wk and stored_wk != cw and nw in wk and not wk.get(cw):
                wk[cw] = wk.pop(nw, [])
                wk[nw] = []
                for t in wk[cw]:
                    t["done"] = False
            self.data["weekly_week"] = cw
            changed = True

        if changed:
            self.save()

    # 展开状态
    def get_expanded(self):
        return set(self.data.get("expanded_tasks", []))

    def save_expanded(self, ids):
        self.data["expanded_tasks"] = list(ids)
        self.save()

    # 本日
    def get_daily(self):
        return self.data.get("daily", [])

    def add_daily(self, text, subtasks=None):
        self.data["daily"].append({
            "id": uuid.uuid4().hex[:8], "text": text, "done": False, "subtasks": subtasks or []
        })
        self.save()

    def toggle_daily(self, tid):
        for t in self.data["daily"]:
            if t["id"] == tid:
                st = t.get("subtasks")
                if st:
                    all_done = all(s.get("done") for s in st)
                    for s in st:
                        s["done"] = not all_done
                    t["done"] = not all_done
                else:
                    t["done"] = not t["done"]
                break
        self.save()

    def del_daily(self, tid):
        self.data["daily"] = [t for t in self.data["daily"] if t["id"] != tid]
        self.save()

    def add_subtask_daily(self, tid, text):
        for t in self.data["daily"]:
            if t["id"] == tid:
                t.setdefault("subtasks", []).append({
                    "id": uuid.uuid4().hex[:8], "text": text, "done": False
                })
                break
        self.save()

    def toggle_subtask_daily(self, tid, stid):
        for t in self.data["daily"]:
            if t["id"] == tid:
                for s in t.get("subtasks", []):
                    if s["id"] == stid:
                        s["done"] = not s["done"]
                        break
                sts = t.get("subtasks", [])
                t["done"] = sts and all(s.get("done") for s in sts)
                break
        self.save()

    def del_subtask_daily(self, tid, stid):
        for t in self.data["daily"]:
            if t["id"] == tid:
                t["subtasks"] = [s for s in t.get("subtasks", []) if s["id"] != stid]
                sts = t.get("subtasks", [])
                t["done"] = bool(sts) and all(s.get("done") for s in sts)
                break
        self.save()

    # 每周
    def _cw(self):
        return iso_week()
    def _nw(self):
        return next_iso_week()

    def get_tasks(self, wk):
        return self.data["weekly"].get(wk, [])

    def add_task(self, wk, text, subtasks=None):
        self.data["weekly"].setdefault(wk, []).append({
            "id": uuid.uuid4().hex[:8], "text": text, "done": False, "subtasks": subtasks or []
        })
        self.save()

    def toggle_task(self, wk, tid):
        for t in self.data["weekly"].get(wk, []):
            if t["id"] == tid:
                st = t.get("subtasks")
                if st:
                    all_done = all(s.get("done") for s in st)
                    for s in st:
                        s["done"] = not all_done
                    t["done"] = not all_done
                else:
                    t["done"] = not t["done"]
                break
        self.save()

    def del_task(self, wk, tid):
        self.data["weekly"][wk] = [t for t in self.data["weekly"].get(wk, []) if t["id"] != tid]
        self.save()

    def add_subtask_weekly(self, wk, tid, text):
        for t in self.data["weekly"].get(wk, []):
            if t["id"] == tid:
                t.setdefault("subtasks", []).append({
                    "id": uuid.uuid4().hex[:8], "text": text, "done": False
                })
                break
        self.save()

    def toggle_subtask_weekly(self, wk, tid, stid):
        for t in self.data["weekly"].get(wk, []):
            if t["id"] == tid:
                for s in t.get("subtasks", []):
                    if s["id"] == stid:
                        s["done"] = not s["done"]
                        break
                sts = t.get("subtasks", [])
                t["done"] = sts and all(s.get("done") for s in sts)
                break
        self.save()

    def del_subtask_weekly(self, wk, tid, stid):
        for t in self.data["weekly"].get(wk, []):
            if t["id"] == tid:
                t["subtasks"] = [s for s in t.get("subtasks", []) if s["id"] != stid]
                sts = t.get("subtasks", [])
                t["done"] = bool(sts) and all(s.get("done") for s in sts)
                break
        self.save()

    # 工作流程
    def get_workflows(self):
        return self.data.get("workflows", [])

    def add_workflow(self, title, steps_text):
        steps = [{"text": s.strip()} for s in steps_text.strip().split("\n") if s.strip()]
        self.data["workflows"].append({
            "id": uuid.uuid4().hex[:8], "title": title.strip(), "steps": steps
        })
        self.save()

    def del_workflow(self, wid):
        self.data["workflows"] = [w for w in self.data["workflows"] if w["id"] != wid]
        self.save()

    def apply_workflow_to(self, wid, target):
        for wf in self.data["workflows"]:
            if wf["id"] == wid:
                subtasks = [{"id": uuid.uuid4().hex[:8], "text": s["text"], "done": False} for s in wf["steps"]]
                if target == "daily":
                    self.add_daily(wf["title"], subtasks)
                else:
                    self.add_task(self._cw(), wf["title"], subtasks)
                return

    # 历史
    def get_history(self):
        return self.data.get("history", {})

    def clear_history(self):
        self.data["history"] = {}
        self.save()


class CheckBox(QWidget):
    toggled = Signal(bool, str)

    def __init__(self, tid, checked=False, accent="#7c3aed", parent=None):
        super().__init__(parent)
        self.tid = tid
        self._checked = checked
        self._hover = False
        self._accent = accent
        self.setFixedSize(20, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_checked(self, c):
        self._checked = c; self.update()

    def set_accent(self, c):
        self._accent = c; self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = self.rect().adjusted(1, 1, -1, -1)
            if self._checked:
                g = QLinearGradient(0, 0, 20, 20)
                base = QColor(self._accent)
                g.setColorAt(0, base); g.setColorAt(1, base.lighter(130))
                p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(r, 5, 5)
                p.setPen(QPen(QColor("#ffffff"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                cx, cy = 10, 10
                pts = [QPoint(cx - 4, cy - 1), QPoint(cx - 2, cy + 3), QPoint(cx + 5, cy - 3)]
                p.drawPolyline(pts)
            else:
                fill = QColor(255, 255, 255, 200) if self._hover else QColor(255, 255, 255, 100)
                p.setBrush(QBrush(fill)); p.setPen(QPen(QColor("#cbd5e1"), 1.5))
                p.drawRoundedRect(r, 5, 5)
        finally:
            p.end()

    def enterEvent(self, event):
        self._hover = True; self.update()

    def leaveEvent(self, event):
        self._hover = False; self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked, self.tid)


class SubTaskRow(QFrame):
    toggled = Signal(str, str)
    deleted = Signal(str, str)

    def __init__(self, task_id, st, theme, parent=None):
        super().__init__(parent)
        self.task_id = task_id
        self.stid = st["id"]
        self.theme = theme
        self._text = st["text"]
        self._done = st.get("done", False)
        self.setFixedHeight(30)
        self._build()
        self.apply_theme(theme)

    def _build(self):
        l = QHBoxLayout(self)
        l.setContentsMargins(26, 0, 4, 0); l.setSpacing(6)
        self.cb = CheckBox(f"{self.task_id}_{self.stid}", self._done, self.theme["accent"])
        self.cb.toggled.connect(lambda c, _: self.toggled.emit(self.task_id, self.stid))
        self.label = QLabel(self._text)
        del_btn = QPushButton("✕")
        del_btn.setFixedSize(20, 20); del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(lambda: self.deleted.emit(self.task_id, self.stid))
        l.addWidget(self.cb); l.addWidget(self.label, 1); l.addWidget(del_btn)
        self.del_btn = del_btn

    def apply_theme(self, theme):
        self.theme = theme
        c = theme["text3"] if self._done else theme["text2"]
        d = "text-decoration: line-through;" if self._done else ""
        self.label.setStyleSheet(f"color: {c}; font-size: 12px; {d} background: transparent;")
        self.del_btn.setStyleSheet(f"""
            QPushButton {{ background: transparent; border: none; color: {theme["text3"]}; font-size: 12px; border-radius: 10px; }}
            QPushButton:hover {{ background: rgba(239,68,68,0.12); color: {theme["danger"]}; }}
        """)
        self.setStyleSheet(f"SubTaskRow {{ background: transparent; border: none; border-radius: 6px; }} SubTaskRow:hover {{ background: {theme['hover']}; }}")


class TaskRow(QFrame):
    toggled = Signal(str)
    deleted = Signal(str)
    subtask_added = Signal(str, str)
    subtask_toggled = Signal(str, str)
    subtask_deleted = Signal(str, str)

    def __init__(self, task, theme, expanded=False, parent=None):
        super().__init__(parent)
        self.task = task
        self.tid = task["id"]
        self.theme = theme
        self._expanded = expanded
        self._done = task.get("done", False)
        self._text = task["text"]
        self._subtasks = task.get("subtasks", [])
        self._built = False
        self._build()
        self.apply_theme(theme)
        self._recalc()

    def _build(self):
        self._ml = QVBoxLayout(self)
        self._ml.setContentsMargins(0, 0, 0, 0); self._ml.setSpacing(0)

        self.header = QFrame()
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(2, 1, 2, 1); hl.setSpacing(5)

        self.cb = CheckBox(self.tid, self._done, self.theme["accent"])
        self.cb.toggled.connect(lambda c, tid: self.toggled.emit(tid))
        self.label = QLabel(self._text)
        self.label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.progress_label = QLabel()
        self.progress_label.setFixedWidth(50)
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._update_prog()
        self.arrow = QPushButton("▼" if self._expanded else "▶")
        self.arrow.setFixedSize(20, 20)
        self.arrow.setCursor(Qt.CursorShape.PointingHandCursor)
        self.arrow.clicked.connect(self._toggle_expand)
        del_btn = QPushButton("✕")
        del_btn.setFixedSize(20, 20); del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(lambda: self.deleted.emit(self.tid))

        hl.addWidget(self.cb); hl.addWidget(self.label, 1); hl.addWidget(self.progress_label)
        hl.addWidget(self.arrow); hl.addWidget(del_btn)

        self.sub_container = QFrame()
        self.sub_l = QVBoxLayout(self.sub_container)
        self.sub_l.setContentsMargins(0, 2, 0, 2); self.sub_l.setSpacing(1)

        self.st_scroll = QScrollArea()
        self.st_scroll.setWidgetResizable(True)
        self.st_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.st_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.st_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.st_scroll.setMaximumHeight(150)
        self.st_content = QWidget()
        self.st_list = QVBoxLayout(self.st_content)
        self.st_list.setContentsMargins(0, 0, 0, 0); self.st_list.setSpacing(1)
        self.st_list.addStretch()
        self.st_scroll.setWidget(self.st_content)

        add_row = QFrame()
        al = QHBoxLayout(add_row)
        al.setContentsMargins(26, 0, 4, 0); al.setSpacing(4)
        self.st_inp = QLineEdit()
        self.st_inp.setPlaceholderText("添加子任务...")
        self.st_inp.setFixedHeight(26)
        self.st_inp.returnPressed.connect(self._add_st)
        st_btn = QPushButton("+")
        st_btn.setFixedSize(22, 26); st_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        st_btn.clicked.connect(self._add_st)
        al.addWidget(self.st_inp, 1); al.addWidget(st_btn)

        self.sub_l.addWidget(self.st_scroll); self.sub_l.addWidget(add_row)
        self._ml.addWidget(self.header); self._ml.addWidget(self.sub_container)

        if self._expanded:
            self.sub_container.show()
        else:
            self.sub_container.hide()

        self._built = True

    def _update_prog(self):
        st = self._subtasks
        if st:
            done = sum(1 for s in st if s.get("done"))
            self.progress_label.setText(f"📋 {done}/{len(st)}")
        else:
            self.progress_label.setText("")

    def _toggle_expand(self):
        self._expanded = not self._expanded
        self.sub_container.setVisible(self._expanded)
        self.arrow.setText("▼" if self._expanded else "▶")
        if self._expanded:
            self._refresh_subs()
        self._recalc()

    def _recalc(self):
        if not self._built:
            return
        h = 36
        if self._expanded:
            sc = len(self._subtasks) if self._subtasks else 1
            h += min(sc * 30, 150) + 30 + 8
        self.setFixedHeight(h)

    def _add_st(self):
        text = self.st_inp.text().strip()
        if text:
            self.subtask_added.emit(self.tid, text)
            self.st_inp.clear()
            # 保持展开
            self._expanded = True
            self.sub_container.show()
            self.arrow.setText("▼")

    def _refresh_subs(self):
        while self.st_list.count() > 1:
            item = self.st_list.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        if not self._subtasks:
            emp = QLabel("  (暂无子任务)")
            emp.setStyleSheet(f"color: {self.theme['text3']}; font-size: 11px; padding: 4px 0; background: transparent;")
            self.st_list.insertWidget(0, emp)
        else:
            for s in self._subtasks:
                row = SubTaskRow(self.tid, s, self.theme)
                row.toggled.connect(lambda tid, stid: self.subtask_toggled.emit(tid, stid))
                row.deleted.connect(lambda tid, stid: self.subtask_deleted.emit(tid, stid))
                self.st_list.insertWidget(self.st_list.count() - 1, row)

    def apply_theme(self, theme):
        self.theme = theme
        c = theme["text3"] if self._done else theme["text"]
        d = "text-decoration: line-through;" if self._done else ""
        self.label.setStyleSheet(f"color: {c}; font-size: 13px; {d} background: transparent;")
        self.progress_label.setStyleSheet(f"color: {theme['text3']}; font-size: 11px; background: transparent;")
        self.arrow.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {theme['text3']}; font-size: 10px; border-radius: 10px; }} QPushButton:hover {{ background: {theme['hover']}; }}")
        self.header.setStyleSheet(f"QFrame {{ background: transparent; border-radius: 6px; }} QFrame:hover {{ background: {theme['hover']}; }}")
        self.sub_container.setStyleSheet(f"QFrame {{ background: {theme['subtask_bg']}; border-radius: 6px; }}")
        fb = "rgba(0,0,0,0.08)" if theme["mode"] == "light" else "rgba(255,255,255,0.08)"
        self.st_inp.setStyleSheet(f"QLineEdit {{ border: 1px solid {fb}; border-radius: 5px; padding: 0 6px; font-size: 11px; background: {theme['input_bg']}; color: {theme['text']}; }} QLineEdit::placeholder {{ color: {theme['text3']}; }}")
        for b in self.sub_container.findChildren(QPushButton):
            if b.text() == "+":
                b.setStyleSheet(f"QPushButton {{ background: {theme['accent']}; color: #fff; border: none; border-radius: 5px; font-size: 14px; font-weight: bold; }} QPushButton:hover {{ background: {theme['accent_hover']}; }}")
        self.st_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        if self._expanded:
            self._refresh_subs()

    def set_done(self, d):
        self._done = d; self.cb.set_checked(d); self.apply_theme(self.theme)

    def update_subtasks(self, st):
        self._subtasks = st; self._update_prog(); self._recalc()


class WfStepRow(QFrame):
    toggled = Signal(int)

    def __init__(self, idx, step_data, theme, parent=None):
        super().__init__(parent)
        self.idx = idx; self.theme = theme
        self._text = step_data["text"]; self._done = step_data.get("done", False)
        self.setFixedHeight(32); self._build(); self.apply_theme(theme)

    def _build(self):
        l = QHBoxLayout(self)
        l.setContentsMargins(4, 0, 4, 0); l.setSpacing(6)
        self.cb = CheckBox(f"wf_{self.idx}", self._done, self.theme["accent"])
        self.cb.toggled.connect(lambda c, _: self.toggled.emit(self.idx))
        num = QLabel(f"{self.idx+1}."); num.setFixedWidth(16)
        self.label = QLabel(self._text)
        l.addWidget(self.cb); l.addWidget(num); l.addWidget(self.label, 1)

    def apply_theme(self, theme):
        self.theme = theme
        c = theme["text3"] if self._done else theme["text"]
        d = "text-decoration: line-through;" if self._done else ""
        self.label.setStyleSheet(f"color: {c}; font-size: 12px; {d} background: transparent;")
        for n in self.findChildren(QLabel):
            if n.text().endswith("."):
                n.setStyleSheet(f"color: {theme['text3']}; font-size: 11px; background: transparent;")
        self.setStyleSheet(f"WfStepRow {{ background: transparent; border: none; border-radius: 5px; }} WfStepRow:hover {{ background: {theme['hover']}; }}")


class WorkflowCard(QFrame):
    deleted = Signal(str)
    applied = Signal(str, str)

    def __init__(self, wf_data, theme, parent=None):
        super().__init__(parent)
        self.wf = wf_data; self.theme = theme
        self._expanded = True; self._built = False
        self._build(); self.apply_theme(theme); self._recalc()

    def _build(self):
        self._ml = QVBoxLayout(self)
        self._ml.setContentsMargins(0, 0, 0, 0); self._ml.setSpacing(0)

        self.header = QFrame()
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header.setFixedHeight(38)
        self.header.mousePressEvent = lambda e: self._toggle()
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(10, 0, 6, 0)
        self.arrow = QLabel("▼"); self.arrow.setFixedWidth(12)
        self.title = QLabel(self.wf["title"])
        total = len(self.wf.get("steps", []))
        done = sum(1 for s in self.wf.get("steps", []) if s.get("done"))
        self.prog_lbl = QLabel(f"{done}/{total}" if total else "0/0")
        self.prog_lbl.setFixedWidth(36); self.prog_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        del_btn = QPushButton("✕")
        del_btn.setFixedSize(22, 22); del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(lambda: self.deleted.emit(self.wf["id"]))
        hl.addWidget(self.arrow); hl.addWidget(self.title, 1); hl.addWidget(self.prog_lbl); hl.addWidget(del_btn)

        self.pb_frame = QFrame(); self.pb_frame.setFixedHeight(3)
        pbh = QHBoxLayout(self.pb_frame); pbh.setContentsMargins(0, 0, 0, 0)
        pct = (done / total * 100) if total else 0
        self.pb_fill = QFrame(); self.pb_fill.setFixedHeight(3)
        self.pb_fill.setFixedWidth(max(1, int(pct * 2.6)))
        pbh.addWidget(self.pb_fill); pbh.addStretch()

        self.body = QFrame()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(8, 4, 8, 8); bl.setSpacing(2)
        self.steps_w = QWidget()
        self.steps_l = QVBoxLayout(self.steps_w)
        self.steps_l.setContentsMargins(0, 0, 0, 0); self.steps_l.setSpacing(1)
        self._fill_steps()
        bl.addWidget(self.steps_w)
        btn_row = QFrame()
        brl = QHBoxLayout(btn_row); brl.setContentsMargins(0, 4, 0, 0); brl.setSpacing(6)
        self.btn_t = QPushButton("📅 添加到本日")
        self.btn_t.setFixedHeight(28); self.btn_t.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_t.clicked.connect(lambda: self.applied.emit(self.wf["id"], "daily"))
        self.btn_w = QPushButton("📆 添加到本周")
        self.btn_w.setFixedHeight(28); self.btn_w.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_w.clicked.connect(lambda: self.applied.emit(self.wf["id"], "week"))
        brl.addWidget(self.btn_t, 1); brl.addWidget(self.btn_w, 1)
        bl.addWidget(btn_row)

        self._ml.addWidget(self.header); self._ml.addWidget(self.pb_frame); self._ml.addWidget(self.body)
        self._built = True

    def _fill_steps(self):
        while self.steps_l.count():
            item = self.steps_l.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        for i, s in enumerate(self.wf.get("steps", [])):
            row = WfStepRow(i, s, self.theme)
            row.toggled.connect(lambda idx: self._step_toggled(idx))
            self.steps_l.addWidget(row)

    def _step_toggled(self, idx):
        if idx < len(self.wf["steps"]):
            self.wf["steps"][idx]["done"] = not self.wf["steps"][idx].get("done", False)
            total = len(self.wf["steps"]); done = sum(1 for s in self.wf["steps"] if s.get("done"))
            self.prog_lbl.setText(f"{done}/{total}")
            pct = (done / total * 100) if total else 0
            self.pb_fill.setFixedWidth(max(1, int(pct * 2.6)))
            w = self.window()
            if hasattr(w, 'dm'): w.dm.save()

    def _toggle(self):
        self._expanded = not self._expanded
        self.body.setVisible(self._expanded)
        self.arrow.setText("▼" if self._expanded else "▶")
        self._recalc()

    def _recalc(self):
        if not self._built: return
        h = 38 + 3
        if self._expanded:
            h += len(self.wf.get("steps", [])) * 32 + 30 + 8
        self.setFixedHeight(h)

    def apply_theme(self, theme):
        self.theme = theme
        self.header.setStyleSheet(f"QFrame {{ background: {theme['card_bg']}; border-radius: 8px 8px 0 0; }}")
        self.arrow.setStyleSheet(f"color: {theme['text3']}; font-size: 10px; background: transparent;")
        self.title.setStyleSheet(f"color: {theme['text']}; font-size: 13px; font-weight: 600; background: transparent;")
        self.prog_lbl.setStyleSheet(f"color: {theme['text3']}; font-size: 11px; background: transparent;")
        for b in self.header.findChildren(QPushButton):
            if b.text() == "✕":
                b.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {theme['text3']}; font-size: 13px; border-radius: 11px; }} QPushButton:hover {{ background: rgba(239,68,68,0.12); color: {theme['danger']}; }}")
        self.pb_frame.setStyleSheet(f"background: {theme['progress_bg']}; border-radius: 2px;")
        self.pb_fill.setStyleSheet(f"background: {theme['accent']}; border-radius: 2px;")
        self.body.setStyleSheet(f"QFrame {{ background: {theme['glass']}; border-radius: 0 0 8px 8px; }}")
        for btn in (self.btn_t, self.btn_w):
            btn.setStyleSheet(f"QPushButton {{ background: {theme['accent']}; color: #fff; border: none; border-radius: 6px; font-size: 11px; font-weight: 600; }} QPushButton:hover {{ background: {theme['accent_hover']}; }}")
        self.setStyleSheet("WorkflowCard { background: transparent; border: none; margin-bottom: 4px; }")


class BottomBar(QFrame):
    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.theme = theme; self.setFixedHeight(52)
        self._build(); self.apply_theme(theme)

    def _build(self):
        l = QVBoxLayout(self)
        l.setContentsMargins(12, 4, 12, 4); l.setSpacing(2)
        sr = QHBoxLayout()
        self._daily_lbl = QLabel("今日 0/0")
        self._weekly_lbl = QLabel("本周 0/0")
        sr.addWidget(self._daily_lbl); sr.addStretch(); sr.addWidget(self._weekly_lbl)
        l.addLayout(sr)
        cr = QHBoxLayout()
        self._date_lbl = QLabel(date.today().strftime("%Y-%m-%d"))
        self._cd_lbl = QLabel("⏱ 00:00:00")
        cr.addWidget(self._date_lbl); cr.addWidget(self._cd_lbl)
        cr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addLayout(cr)

    def apply_theme(self, theme):
        self.theme = theme
        self.setStyleSheet(f"BottomBar {{ background: {theme['stats_bg']}; border-top: 1px solid {theme['border']}; border-radius: 0 0 16px 16px; }}")
        for lbl in [self._daily_lbl, self._weekly_lbl]:
            lbl.setStyleSheet(f"color: {theme['text2']}; font-size: 11px; background: transparent;")
        self._date_lbl.setStyleSheet(f"color: {theme['text3']}; font-size: 11px; background: transparent;")
        self._cd_lbl.setStyleSheet(f"color: {theme['accent']}; font-size: 11px; font-weight: 600; background: transparent;")

    def update_stats(self, dd, dt, wd, wt):
        self._daily_lbl.setText(f"今日 {dd}/{dt}"); self._weekly_lbl.setText(f"本周 {wd}/{wt}")

    def update_countdown(self, text):
        self._cd_lbl.setText(f"⏱ {text}")


class SettingsDialog(QDialog):
    def __init__(self, dm, theme, parent=None):
        super().__init__(parent)
        self.dm = dm
        self._theme = theme
        self.setWindowTitle("⚙ 设置")
        self.setFixedSize(340, 200)
        self._build()
        self.apply_theme()

    def _build(self):
        l = QVBoxLayout(self)
        l.setContentsMargins(20, 16, 20, 16)
        l.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(8)
        self.daily_inp = QLineEdit(self.dm.data.get("daily_deadline", "18:00"))
        self.daily_inp.setPlaceholderText("如 18:00")
        self.weekly_inp = QLineEdit(self.dm.data.get("weekly_deadline", "周五 18:00"))
        self.weekly_inp.setPlaceholderText("如 周五 18:00")
        form.addRow("本日截止:", self.daily_inp)
        form.addRow("本周截止:", self.weekly_inp)

        btn_row = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addStretch(); btn_row.addWidget(save_btn); btn_row.addWidget(cancel_btn)

        l.addLayout(form); l.addLayout(btn_row)
        self._save_btn = save_btn
        self._cancel_btn = cancel_btn

    def _save(self):
        self.dm.data["daily_deadline"] = self.daily_inp.text().strip() or "18:00"
        self.dm.data["weekly_deadline"] = self.weekly_inp.text().strip() or "周五 18:00"
        self.dm.save()
        self.accept()

    def apply_theme(self):
        t = self._theme
        self.setStyleSheet(f"""
            QDialog {{
                background: {t["glass"]};
                border: 1px solid {t["border"]};
                border-radius: 12px;
            }}
            QLabel {{ color: {t["text"]}; font-size: 13px; background: transparent; }}
            QLineEdit {{
                border: 2px solid rgba(0,0,0,0.08); border-radius: 6px;
                padding: 4px 8px; font-size: 13px;
                background: {t["input_bg"]}; color: {t["text"]};
            }}
            QLineEdit:focus {{ border-color: {t["accent"]}; }}
        """)
        flat_border = "rgba(0,0,0,0.08)" if self._theme["mode"] == "light" else "rgba(255,255,255,0.08)"
        for w in [self.daily_inp, self.weekly_inp]:
            w.setStyleSheet(f"""
                QLineEdit {{ border: 2px solid {flat_border}; border-radius: 6px;
                    padding: 4px 8px; font-size: 13px;
                    background: {t["input_bg"]}; color: {t["text"]};
                }}
                QLineEdit:focus {{ border-color: {t["accent"]}; }}
            """)
        for btn in [self._save_btn, self._cancel_btn]:
            bg = t["accent"] if btn.text() == "保存" else t["card_bg"]
            btn.setStyleSheet(f"""
                QPushButton {{ background: {bg}; color: {"#fff" if btn.text()=="保存" else t["text"]};
                    border: none; border-radius: 6px; padding: 6px 16px; font-size: 12px; font-weight: 600; }}
                QPushButton:hover {{ background: {t["accent_hover"]}; color: #fff; }}
            """)


class HistoryDialog(QDialog):
    def __init__(self, dm, theme, parent=None):
        super().__init__(parent)
        self.dm = dm; self._theme = theme
        self.setWindowTitle("📊 历史记录")
        self.setFixedSize(360, 440)
        self._build()
        self.apply_theme()

    def _build(self):
        l = QVBoxLayout(self)
        l.setContentsMargins(16, 12, 16, 12)
        l.setSpacing(8)

        # 标题行
        title_row = QHBoxLayout()
        title = QLabel("📊 历史任务")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        close_btn = QPushButton("关闭")
        close_btn.setFixedSize(60, 28)
        close_btn.clicked.connect(self.accept)
        title_row.addWidget(title); title_row.addStretch(); title_row.addWidget(close_btn)
        self._close_btn = close_btn

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)

        ct = QWidget()
        self._cl = QVBoxLayout(ct)
        self._cl.setContentsMargins(0, 0, 0, 0); self._cl.setSpacing(4)

        history = self.dm.get_history()
        if not history:
            self._cl.addWidget(QLabel("暂无历史记录"))
        else:
            for day in sorted(history.keys(), reverse=True):
                day_lbl = QLabel(f"📅 {day}")
                day_lbl.setStyleSheet("font-weight: 600; font-size: 12px; padding: 6px 0 2px;")
                self._cl.addWidget(day_lbl)
                for t in history[day]:
                    d = "✅" if t.get("done") else "⬜"
                    st = t.get("subtasks", [])
                    if st:
                        sd = sum(1 for s in st if s.get("done"))
                        self._cl.addWidget(QLabel(f"  {d} {t['text']}  (子任务 {sd}/{len(st)})"))
                    else:
                        self._cl.addWidget(QLabel(f"  {d} {t['text']}"))
        self._cl.addStretch()
        sc.setWidget(ct)

        l.addLayout(title_row); l.addWidget(sc, 1)

    def apply_theme(self):
        t = self._theme
        self.setStyleSheet(f"""
            QDialog {{
                background: {t["glass"]};
                border: 1px solid {t["border"]};
                border-radius: 12px;
            }}
            QLabel {{ color: {t["text"]}; font-size: 13px; background: transparent; }}
            QScrollArea {{ background: transparent; border: none; }}
        """)
        self._close_btn.setStyleSheet(f"""
            QPushButton {{ background: {t["accent"]}; color: #fff; border: none;
                border-radius: 6px; font-size: 12px; font-weight: 600; }}
            QPushButton:hover {{ background: {t["accent_hover"]}; }}
        """)
class TaskFloater(QWidget):
    CW, CH = 130, 44
    EW, EH = 380, 590

    def __init__(self):
        super().__init__()
        self.dm = DataManager()
        self._theme_key = self.dm.data.get("theme", "极光紫")
        self._dark = self.dm.data.get("dark", False)
        self._theme = build_theme(self._theme_key, self._dark)
        self._pinned = self.dm.data.get("pinned", False)
        self._collapsed = True
        self._drag_pos = None; self._drag_start = None; self._dragging = False

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._pinned: flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

        self._build_ui()
        self.apply_theme()
        self._restore_pos()
        self.show()

        self._cd_timer = QTimer(self)
        self._cd_timer.timeout.connect(self._tick_countdown)
        self._cd_timer.start(1000)
        self._tick_countdown()

    def _build_ui(self):
        self.setFixedSize(self.CW, self.CH)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0); self.root.setSpacing(0)

        self.bar = QFrame()
        self.bar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bar.setFixedHeight(self.CH)
        bl = QHBoxLayout(self.bar)
        bl.setContentsMargins(12, 0, 12, 0); bl.setSpacing(6)
        self.bar_icon = QLabel("📋")
        self.bar_icon.setStyleSheet("font-size: 16px; background: transparent;")
        self.bar_text = QLabel("0 待办")
        self.bar_text.setStyleSheet("font-size: 12px; font-weight: 700; color: #fff; background: transparent;")
        bl.addWidget(self.bar_icon); bl.addWidget(self.bar_text, 1)
        self.bar.mousePressEvent = self._bar_press
        self.bar.mouseMoveEvent = self._bar_move
        self.bar.mouseReleaseEvent = self._bar_release

        self.panel = QFrame()
        self.panel.hide()
        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(0, 0, 0, 0); pl.setSpacing(0)
        self._build_header(pl)
        self._build_tabs(pl)
        self._build_content(pl)
        self.bottom_bar = BottomBar(self._theme)
        pl.addWidget(self.bottom_bar)
        self.root.addWidget(self.bar); self.root.addWidget(self.panel)

    def _build_header(self, parent):
        h = QFrame()
        h.setFixedHeight(44)
        l = QHBoxLayout(h)
        l.setContentsMargins(12, 0, 4, 0)

        ti = QLabel("📋 任务管理")
        ti.setStyleSheet("font-size: 15px; font-weight: 700; background: transparent;")

        self.theme_btn = QPushButton(self._theme_key)
        self.theme_btn.setFixedHeight(26)
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self._show_theme_menu)

        hist_btn = QPushButton("📊")
        hist_btn.setFixedSize(28, 28)
        hist_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        hist_btn.setToolTip("历史记录")
        hist_btn.clicked.connect(self._show_history)

        set_btn = QPushButton("⚙")
        set_btn.setFixedSize(28, 28)
        set_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        set_btn.setToolTip("设置")
        set_btn.clicked.connect(self._show_settings)

        self.dark_btn = QPushButton("🌙")
        self.dark_btn.setFixedSize(28, 28)
        self.dark_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dark_btn.clicked.connect(self._toggle_dark)

        self.pin_btn = QPushButton("📌" if self._pinned else "🔄")
        self.pin_btn.setFixedSize(28, 28)
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.clicked.connect(self._toggle_pin)
        self.pin_btn.setToolTip("已置顶" if self._pinned else "非置顶")

        cx = QPushButton("−")
        cx.setFixedSize(28, 28)
        cx.setCursor(Qt.CursorShape.PointingHandCursor)
        cx.clicked.connect(self.collapse)

        l.addWidget(ti, 1); l.addWidget(self.theme_btn); l.addWidget(hist_btn); l.addWidget(set_btn)
        l.addWidget(self.dark_btn); l.addWidget(self.pin_btn); l.addWidget(cx)
        self._hdr = h; self._cx_btn = cx
        parent.addWidget(h)

    def _show_theme_menu(self):
        menu = QMenu(self)
        for name in THEME_NAMES:
            menu.addAction(name, lambda n=name: self._set_accent(n))
        menu.exec(self.theme_btn.mapToGlobal(self.theme_btn.rect().bottomLeft()))

    def _show_settings(self):
        dlg = SettingsDialog(self.dm, self._theme, self)
        dlg.exec()

    def _show_history(self):
        dlg = HistoryDialog(self.dm, self._theme, self)
        dlg.exec()

    def _build_tabs(self, parent):
        self.tab_bar = QFrame()
        self.tab_bar.setFixedHeight(34)
        l = QHBoxLayout(self.tab_bar)
        l.setContentsMargins(6, 0, 6, 0); l.setSpacing(3)
        items = [("📅", "本日"), ("📆", "本周"), ("📆", "下周"), ("📋", "流程")]
        self.tab_btns = []; self._active_tab = 0
        for i, (icon, name) in enumerate(items):
            b = QPushButton(f"{icon} {name}")
            b.setFixedHeight(24); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda ch, idx=i: self._switch_tab(idx))
            self.tab_btns.append(b); l.addWidget(b)
        parent.addWidget(self.tab_bar)

    def _build_content(self, parent):
        self.stack = QStackedWidget()
        self.stack.setFixedHeight(self.EH - 44 - 34 - 52)
        self.daily_w = self._mk_task_page("daily", None)
        self.week_w = self._mk_task_page("weekly", "this")
        self.next_w = self._mk_task_page("weekly", "next")
        self.workflow_w = self._mk_workflow_page()
        for w in [self.daily_w, self.week_w, self.next_w, self.workflow_w]:
            self.stack.addWidget(w)
        parent.addWidget(self.stack)

    def _mk_task_page(self, mode, wk):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(8, 4, 8, 8); l.setSpacing(4)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        ct = QWidget()
        cl = QVBoxLayout(ct)
        cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(2)
        cl.addStretch()
        sc.setWidget(ct)
        inp = QLineEdit()
        inp.setPlaceholderText("添加任务...")
        inp.setFixedHeight(34)
        inp.returnPressed.connect(lambda: self._add_task(inp, mode, wk))
        l.addWidget(sc, 1); l.addWidget(inp)
        w._sc = sc; w._ct = ct; w._cl = cl; w._inp = inp
        w._mode = mode; w._wk = wk
        return w

    def _add_task(self, inp, mode, wk):
        text = inp.text().strip()
        if not text: return
        if mode == "daily": self.dm.add_daily(text)
        elif wk == "this": self.dm.add_task(self.dm._cw(), text)
        elif wk == "next": self.dm.add_task(self.dm._nw(), text)
        inp.clear(); self._refresh()

    def _mk_workflow_page(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(8, 4, 8, 8); l.setSpacing(4)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        ct = QWidget()
        cl = QVBoxLayout(ct)
        cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(6)
        cl.addStretch()
        sc.setWidget(ct)
        form = QFrame()
        fl = QVBoxLayout(form)
        fl.setContentsMargins(10, 8, 10, 8); fl.setSpacing(6)
        title_inp = QLineEdit()
        title_inp.setPlaceholderText("流程标题"); title_inp.setFixedHeight(32)
        steps_inp = QTextEdit()
        steps_inp.setPlaceholderText("每行一个步骤：\n审查代码\n运行测试\n打包部署")
        steps_inp.setFixedHeight(70)
        add_btn = QPushButton("+ 新建流程")
        add_btn.setFixedHeight(32); add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        def create_wf():
            t = title_inp.text().strip(); s = steps_inp.toPlainText().strip()
            if t and s:
                self.dm.add_workflow(t, s); title_inp.clear(); steps_inp.clear()
                self._refresh()
        add_btn.clicked.connect(create_wf)
        fl.addWidget(title_inp); fl.addWidget(steps_inp); fl.addWidget(add_btn)
        l.addWidget(sc, 1); l.addWidget(form)
        w._sc = sc; w._ct = ct; w._cl = cl
        w._title_inp = title_inp; w._steps_inp = steps_inp; w._form = form
        return w

    def _switch_tab(self, idx):
        self._active_tab = idx
        self.stack.setCurrentIndex(idx)
        self._refresh()
        self._style_tabs()

    def _style_tabs(self):
        t = self._theme
        for i, btn in enumerate(self.tab_btns):
            active = i == self._active_tab
            bg = t["tab_active"] if active else "transparent"
            fg = t["tab_text_active"] if active else t["tab_text"]
            btn.setStyleSheet(f"QPushButton {{ background: {bg}; color: {fg}; border: none; border-radius: 7px; font-size: 11px; font-weight: {'700' if active else '400'}; padding: 0 5px; }} QPushButton:hover {{ background: {'rgba(255,255,255,0.2)' if active else t['hover']}; }}")

    def toggle(self):
        if self._collapsed: self.expand()
        else: self.collapse()

    def expand(self):
        self._collapsed = False
        self.bar.hide(); self.panel.show()
        self.setFixedSize(self.EW, self.EH)
        self._position()
        self._refresh()
        self.raise_(); self.activateWindow()

    def collapse(self):
        self._collapsed = True
        self.panel.hide(); self.bar.show()
        self.setFixedSize(self.CW, self.CH)
        self._position()
        self._update_bar()

    def _position(self):
        scr = QApplication.primaryScreen().availableGeometry()
        w, h = (self.CW, self.CH) if self._collapsed else (self.EW, self.EH)
        px, py = self.dm.data.get("pos_x"), self.dm.data.get("pos_y")
        if px is not None and py is not None:
            self.move(max(0, min(px, scr.right()-w)), max(0, min(py, scr.bottom()-h)))
            return
        self.move(scr.right()-w-20, scr.bottom()-h-20)

    def _restore_pos(self):
        px, py = self.dm.data.get("pos_x"), self.dm.data.get("pos_y")
        if px is not None and py is not None:
            scr = QApplication.primaryScreen().availableGeometry()
            self.move(max(0, min(px, scr.right()-self.CW)), max(0, min(py, scr.bottom()-self.CH)))

    def _bar_press(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_start = e.globalPosition().toPoint()
            self._drag_pos = e.globalPosition().toPoint()-self.frameGeometry().topLeft()
            self._dragging = False; e.accept()

    def _bar_move(self, e):
        if e.buttons() == Qt.MouseButton.LeftButton and self._drag_pos:
            if (e.globalPosition().toPoint()-self._drag_start).manhattanLength() > 5:
                self._dragging = True
            if self._dragging:
                self.move(e.globalPosition().toPoint()-self._drag_pos)
            e.accept()

    def _bar_release(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            if self._dragging: self._save_pos()
            else: self.expand()
            self._drag_pos=None; self._drag_start=None; self._dragging=False

    def _save_pos(self):
        self.dm.data["pos_x"]=self.x(); self.dm.data["pos_y"]=self.y(); self.dm.save()

    def mousePressEvent(self, event):
        if event.button()==Qt.MouseButton.LeftButton and not self._collapsed and event.position().y()<44:
            self._drag_pos=event.globalPosition().toPoint()-self.frameGeometry().topLeft()
            self._drag_start=event.globalPosition().toPoint(); self._dragging=False

    def mouseMoveEvent(self, event):
        if event.buttons()==Qt.MouseButton.LeftButton and self._drag_pos and not self._collapsed:
            if (event.globalPosition().toPoint()-self._drag_start).manhattanLength()>5: self._dragging=True
            if self._dragging: self.move(event.globalPosition().toPoint()-self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button()==Qt.MouseButton.LeftButton and not self._collapsed:
            if self._dragging: self._save_pos()
            self._drag_pos=None; self._drag_start=None; self._dragging=False

    def _set_accent(self, name):
        self._theme_key=name; self._theme=build_theme(name, self._dark)
        self.dm.data["theme"]=name; self.dm.save()
        self.theme_btn.setText(name); self.apply_theme(); self._refresh()

    def _toggle_dark(self):
        self._dark=not self._dark; self._theme=build_theme(self._theme_key, self._dark)
        self.dm.data["dark"]=self._dark; self.dm.save()
        self.dark_btn.setText("☀️" if self._dark else "🌙")
        self.apply_theme(); self._refresh()

    def _toggle_pin(self):
        self._pinned=not self._pinned; self.dm.data["pinned"]=self._pinned; self.dm.save()
        self.pin_btn.setText("📌" if self._pinned else "🔄")
        self.pin_btn.setToolTip("已置顶" if self._pinned else "非置顶")
        flags=Qt.WindowType.FramelessWindowHint|Qt.WindowType.Tool
        if self._pinned: flags|=Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags); self.show()

    def apply_theme(self):
        t=self._theme
        self.bar.setStyleSheet(f"QFrame {{ background: {t['glass_bar']}; border-radius: 22px; border: 1px solid {t.get('glass_border','rgba(255,255,255,0.15)')}; }}")
        self.panel.setStyleSheet(f"QFrame {{ background: {t['glass']}; border: 1px solid {t['border']}; border-radius: 16px; }}")
        self._hdr.setStyleSheet(f"QFrame {{ background: {t['header_bg']}; border-top-left-radius: 16px; border-top-right-radius: 16px; }}")
        for b in [self.dark_btn, self.pin_btn, self._cx_btn]:
            b.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {t['header_text']}; font-size: 14px; border-radius: 14px; }} QPushButton:hover {{ background: rgba(255,255,255,0.15); }}")
        self.theme_btn.setStyleSheet(f"QPushButton {{ background: rgba(255,255,255,0.15); border: none; color: {t['header_text']}; font-size: 11px; font-weight: 600; border-radius: 6px; padding: 0 8px; }} QPushButton:hover {{ background: rgba(255,255,255,0.25); }}")
        # 历史和设置按钮
        for b in self._hdr.findChildren(QPushButton):
            if b.text() in ("📊", "⚙"):
                b.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {t['header_text']}; font-size: 14px; border-radius: 14px; }} QPushButton:hover {{ background: rgba(255,255,255,0.15); }}")
        self.tab_bar.setStyleSheet(f"QFrame {{ background: transparent; border-bottom: 1px solid {t['border']}; }}")
        self._style_tabs()
        fb="rgba(0,0,0,0.08)" if not self._dark else "rgba(255,255,255,0.08)"
        inp_s=f"QLineEdit {{ border: 2px solid {fb}; border-radius: 8px; padding: 0 10px; font-size: 13px; background: {t['input_bg']}; color: {t['text']}; }} QLineEdit:focus {{ border-color: {t['accent']}; }} QLineEdit::placeholder {{ color: {t['text3']}; }}"
        for w in [self.daily_w, self.week_w, self.next_w]:
            if hasattr(w,"_inp"): w._inp.setStyleSheet(inp_s)
        if hasattr(self.workflow_w,"_form"):
            self.workflow_w._form.setStyleSheet(f"QFrame {{ background: {t['card_bg']}; border-radius: 10px; }}")
            for inp in [self.workflow_w._title_inp, self.workflow_w._steps_inp]:
                inp.setStyleSheet(f"QLineEdit, QTextEdit {{ border: 2px solid {fb}; border-radius: 7px; padding: 4px 8px; font-size: 13px; background: {t['input_bg']}; color: {t['text']}; }} QLineEdit:focus, QTextEdit:focus {{ border-color: {t['accent']}; }}")
            for btn in self.workflow_w.findChildren(QPushButton):
                if btn.text()=="+ 新建流程":
                    btn.setStyleSheet(f"QPushButton {{ background: {t['accent']}; color: #fff; border: none; border-radius: 7px; font-size: 13px; font-weight: 600; }} QPushButton:hover {{ background: {t['accent_hover']}; }}")
        self.bottom_bar.apply_theme(t)
        self.setStyleSheet(f"TaskFloater {{ background: transparent; }} QWidget {{ background: transparent; }} QScrollArea {{ background: transparent; border: none; }} QScrollBar:vertical {{ width: 3px; background: transparent; }} QScrollBar::handle:vertical {{ background: {t['text3']}; border-radius: 2px; min-height: 24px; }} QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}")

    def changeEvent(self, event):
        if event.type()==event.Type.WindowDeactivate and not self._pinned and not self._collapsed:
            QTimer.singleShot(100, self._check_focus)
        super().changeEvent(event)

    def _check_focus(self):
        if not self._collapsed and not self.isActiveWindow() and not self._pinned:
            self.collapse()

    def _tick_countdown(self):
        if self._active_tab==0:
            t=self.dm.data.get("daily_deadline","18:00")
        elif self._active_tab in (1,2):
            t=self.dm.data.get("weekly_deadline","周五 18:00")
        else:
            t=None
        self.bottom_bar.update_countdown(countdown_text(t) if t else "--:--:--")

    def _update_bar(self):
        daily=self.dm.get_daily()
        undone=sum(1 for t in daily if not t.get("done") or (t.get("subtasks") and not all(s.get("done") for s in t["subtasks"])))
        self.bar_text.setText(f"{undone} 待办")

    def _refresh(self):
        # 收集当前展开状态
        expanded=self.dm.get_expanded()
        self._render_tasks(self.daily_w, self.dm.get_daily(), "daily", expanded)
        self._render_tasks(self.week_w, self.dm.get_tasks(self.dm._cw()), "week", expanded)
        self._render_tasks(self.next_w, self.dm.get_tasks(self.dm._nw()), "week", expanded)
        self._render_workflows()
        self._update_stats()
        self._update_bar()

    def _update_stats(self):
        daily=self.dm.get_daily()
        wk=self.dm.get_tasks(self.dm._cw())
        self.bottom_bar.update_stats(
            sum(1 for t in daily if t.get("done")), len(daily),
            sum(1 for t in wk if t.get("done")), len(wk))

    def _render_tasks(self, w, tasks, mode, expanded_set=None):
        if expanded_set is None:
            expanded_set=set()
        cl=w._cl
        while cl.count()>1:
            item=cl.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        idx=cl.count()-1
        if not tasks:
            emp=QLabel("✨ 还没有任务")
            emp.setAlignment(Qt.AlignmentFlag.AlignCenter)
            emp.setStyleSheet(f"color: {self._theme['text3']}; font-size: 13px; padding: 20px 0; background: transparent;")
            cl.insertWidget(0, emp)
        else:
            keep_expanded=set()
            for t in tasks:
                is_expanded=t["id"] in expanded_set
                if is_expanded: keep_expanded.add(t["id"])
                row=TaskRow(t, self._theme, expanded=is_expanded)
                row.toggled.connect(lambda tid, m=mode: self._toggle(tid, m))
                row.deleted.connect(lambda tid, m=mode: self._delete(tid, m))
                row.subtask_added.connect(lambda tid, text, m=mode: self._add_st(tid, text, m))
                row.subtask_toggled.connect(lambda tid, stid, m=mode: self._toggle_st(tid, stid, m))
                row.subtask_deleted.connect(lambda tid, stid, m=mode: self._del_st(tid, stid, m))
                cl.insertWidget(idx, row); idx+=1
            # 更新展开状态
            new_expanded=self.dm.get_expanded()
            new_expanded.update(keep_expanded)
            self.dm.save_expanded(new_expanded)

    def _toggle(self, tid, mode):
        if mode=="daily": self.dm.toggle_daily(tid)
        else: self.dm.toggle_task(self.dm._cw(), tid)
        self._refresh()

    def _delete(self, tid, mode):
        if mode=="daily": self.dm.del_daily(tid)
        else: self.dm.del_task(self.dm._cw(), tid)
        self._refresh()

    def _add_st(self, tid, text, mode):
        if mode=="daily": self.dm.add_subtask_daily(tid, text)
        else: self.dm.add_subtask_weekly(self.dm._cw(), tid, text)
        # 保持展开
        exp=self.dm.get_expanded()
        exp.add(tid)
        self.dm.save_expanded(exp)
        self._refresh()

    def _toggle_st(self, tid, stid, mode):
        if mode=="daily": self.dm.toggle_subtask_daily(tid, stid)
        else: self.dm.toggle_subtask_weekly(self.dm._cw(), tid, stid)
        self._refresh()

    def _del_st(self, tid, stid, mode):
        if mode=="daily": self.dm.del_subtask_daily(tid, stid)
        else: self.dm.del_subtask_weekly(self.dm._cw(), tid, stid)
        self._refresh()

    def _render_workflows(self):
        w=self.workflow_w; cl=w._cl
        while cl.count()>1:
            item=cl.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        idx=cl.count()-1
        for wf_data in self.dm.get_workflows():
            card=WorkflowCard(wf_data, self._theme)
            card.deleted.connect(lambda wid: (self.dm.del_workflow(wid), self._refresh()))
            card.applied.connect(lambda wid, tgt: (self.dm.apply_workflow_to(wid, tgt), self._refresh()))
            cl.insertWidget(idx, card); idx+=1


def build_tray_icon(accent="#7c3aed"):
    px=QPixmap(32,32)
    px.fill(QColor(0,0,0,0))
    p=QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g=QLinearGradient(0,0,32,32)
    c=QColor(accent) if len(accent)==7 else QColor("#7c3aed")
    g.setColorAt(0,c); g.setColorAt(1,c.lighter(130))
    p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(2,2,28,28,8,8)
    p.setPen(QPen(QColor("#ffffff"),2.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    p.drawLine(8,16,14,22); p.drawLine(14,22,24,10)
    p.end()
    return QIcon(px)


def main():
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    if sys.platform=="win32":
        app.setFont(QFont("Microsoft YaHei UI",9))
    w=TaskFloater()
    tray=QSystemTrayIcon(w)
    tray.setIcon(build_tray_icon(w._theme["accent"]))
    tray.setToolTip("TaskFloater")
    menu=QMenu()
    menu.addAction("📋 显示/隐藏", w.toggle)
    menu.addAction("🚪 退出", app.quit)
    tray.setContextMenu(menu)
    tray.show()
    sys.exit(app.exec())

if __name__=="__main__":
    main()
