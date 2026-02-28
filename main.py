"""
Blode Presser - Android app with Python logic.
Main screen: Make measurements (4-step process + break) or View history (charts by day).
"""
import webbrowser
from datetime import datetime, timedelta
from collections import defaultdict

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.widget import Widget

from storage import load_records, save_records, append_record, load_settings, save_settings


def format_ts(iso_ts):
    try:
        dt = datetime.fromisoformat(str(iso_ts))
        return dt.strftime("%d.%m.%Y %H:%M")
    except (ValueError, TypeError):
        return "—"


def parse_ts(iso_ts):
    try:
        return datetime.fromisoformat(str(iso_ts))
    except (ValueError, TypeError):
        return None


def safe_int(s, default=None):
    try:
        return int(s) if s and str(s).strip() else default
    except (ValueError, TypeError):
        return default


def compute_session_result(records, mode):
    """
    From a list of records (one session, e.g. 4 measurements), compute one result (ts, sys, dis, pulse)
    using the given average_mode. Returns None if no valid result.
    """
    if not records:
        return None
    left = [r for r in records if r.get("hand") == "Left"]
    right = [r for r in records if r.get("hand") == "Right"]

    def avg_vals(recs, key):
        vals = [safe_int(r.get(key)) for r in recs if safe_int(r.get(key)) is not None]
        return round(sum(vals) / len(vals)) if vals else None

    # Use last record's timestamp as session time
    last_ts = records[-1].get("ts") if records else None
    if not last_ts:
        return None

    if mode == "last_round_only":
        r2 = [r for r in records if r.get("round") == "2"]
        if not r2:
            return None
        sys_v = avg_vals(r2, "sys")
        dis_v = avg_vals(r2, "dis")
        pulse_v = avg_vals(r2, "pulse")
    elif mode == "higher_arm_avg":
        avg_sys_l = sum(safe_int(r.get("sys")) or 0 for r in left) / len(left) if left else 0
        avg_sys_r = sum(safe_int(r.get("sys")) or 0 for r in right) / len(right) if right else 0
        chosen = left if avg_sys_l >= avg_sys_r else right
        if not chosen:
            return None
        sys_v = avg_vals(chosen, "sys")
        dis_v = avg_vals(chosen, "dis")
        pulse_v = avg_vals(chosen, "pulse")
    elif mode == "higher_arm_lower":
        avg_sys_l = sum(safe_int(r.get("sys")) or 0 for r in left) / len(left) if left else 0
        avg_sys_r = sum(safe_int(r.get("sys")) or 0 for r in right) / len(right) if right else 0
        chosen = left if avg_sys_l >= avg_sys_r else right
        if not chosen:
            return None
        chosen = sorted(chosen, key=lambda r: safe_int(r.get("dis")) or 999)
        r = chosen[0]
        sys_v = safe_int(r.get("sys"))
        dis_v = safe_int(r.get("dis"))
        pulse_v = safe_int(r.get("pulse"))
    elif mode == "higher_d_hand_lower":
        avg_dis_left = sum(safe_int(r.get("dis")) or 0 for r in left) / len(left) if left else 0
        avg_dis_right = sum(safe_int(r.get("dis")) or 0 for r in right) / len(right) if right else 0
        chosen = left if avg_dis_left >= avg_dis_right else right
        if not chosen:
            return None
        chosen = sorted(chosen, key=lambda r: safe_int(r.get("dis")) or 999)
        r = chosen[0]
        sys_v = safe_int(r.get("sys"))
        dis_v = safe_int(r.get("dis"))
        pulse_v = safe_int(r.get("pulse"))
    else:
        # average_all
        sys_v = avg_vals(records, "sys")
        dis_v = avg_vals(records, "dis")
        pulse_v = avg_vals(records, "pulse")

    if sys_v is None and dis_v is None and pulse_v is None:
        return None
    return (last_ts, sys_v, dis_v, pulse_v)


# --- Main screen ---
class MainScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        layout = BoxLayout(orientation="vertical", padding=40, spacing=16)
        layout.add_widget(Label(text="Blode Presser", font_size="28sp", size_hint_y=0.15))
        btn_measure = Button(text="Make measurements", font_size="24sp", size_hint_y=0.28)
        btn_measure.bind(on_press=self._on_make_measurements)
        layout.add_widget(btn_measure)
        btn_history = Button(text="View history", font_size="24sp", size_hint_y=0.28)
        btn_history.bind(on_press=self._on_view_history)
        layout.add_widget(btn_history)
        btn_settings = Button(text="Settings", font_size="24sp", size_hint_y=0.28)
        btn_settings.bind(on_press=self._on_settings)
        layout.add_widget(btn_settings)
        self.add_widget(layout)

    def _on_make_measurements(self, *args):
        self.manager.get_screen("measure").start_flow()
        self.manager.current = "measure"

    def _on_view_history(self, *args):
        self.manager.get_screen("history").refresh()
        self.manager.current = "history"

    def _on_settings(self, *args):
        self.manager.get_screen("settings").refresh()
        self.manager.current = "settings"


# --- Measurement flow: 4 steps + break + summary ---
MEASURE_STEPS = [
    ("Round 1 – Left hand\nEnter Sys, Dis, Pulse", "Left", 1),
    ("Round 1 – Right hand\nEnter Sys, Dis, Pulse", "Right", 1),
    ("break", None, None),
    ("Round 2 – Left hand\nEnter Sys, Dis, Pulse", "Left", 2),
    ("Round 2 – Right hand\nEnter Sys, Dis, Pulse", "Right", 2),
]


class MeasureScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._step = 0
        self._session_id = None
        self._content = BoxLayout(orientation="vertical", padding=20, spacing=15)
        self.add_widget(self._content)

    def start_flow(self):
        self._step = 0
        self._session_id = datetime.now().isoformat()
        self._show_step()

    def _clear_content(self):
        self._content.clear_widgets()

    def _show_step(self):
        self._clear_content()
        if self._step >= len(MEASURE_STEPS):
            self._show_summary()
            return
        title, hand, round_num = MEASURE_STEPS[self._step]
        if title == "break":
            self._show_break()
            return
        self._content.add_widget(Label(text=title, font_size="22sp", size_hint_y=None, height=60))
        self._sys = TextInput(hint_text="Sys (e.g. 120)", input_filter="int", font_size="22sp", size_hint_y=None, height=48)
        self._dis = TextInput(hint_text="Dis (e.g. 80)", input_filter="int", font_size="22sp", size_hint_y=None, height=48)
        self._pulse = TextInput(hint_text="Pulse (e.g. 72)", input_filter="int", font_size="22sp", size_hint_y=None, height=48)
        self._content.add_widget(self._sys)
        self._content.add_widget(self._dis)
        self._content.add_widget(self._pulse)
        btn = Button(text="Next", font_size="24sp", size_hint_y=None, height=56)
        btn.bind(on_press=self._on_next_measure)
        self._content.add_widget(btn)
        self._content.add_widget(Button(text="Cancel", size_hint_y=None, height=48, on_press=self._go_main))

    def _on_next_measure(self, *args):
        sys_v = self._sys.text.strip()
        dis_v = self._dis.text.strip()
        pulse_v = self._pulse.text.strip()
        if not sys_v and not dis_v and not pulse_v:
            return
        _, hand, round_num = MEASURE_STEPS[self._step]
        record = {
            "sys": sys_v or "—",
            "dis": dis_v or "—",
            "pulse": pulse_v or "—",
            "hand": hand,
            "ts": datetime.now().isoformat(),
            "session_id": self._session_id or "",
            "round": str(round_num),
        }
        append_record(App.get_running_app(), record)
        self._step += 1
        self._show_step()

    def _show_break(self):
        app = App.get_running_app()
        break_sec = max(0, int(load_settings(app).get("break_seconds", 60)))
        self._content.add_widget(Label(
            text=f"Break: {break_sec} sec\nthen continue",
            font_size="22sp",
            size_hint_y=None,
            height=80,
        ))
        self._break_label = Label(text="0:00", font_size="32sp", size_hint_y=None, height=60)
        self._content.add_widget(self._break_label)
        self._break_seconds = break_sec
        self._break_ev = None
        if self._break_seconds <= 0:
            self._break_label.text = "0"
        else:
            m, s = divmod(self._break_seconds, 60)
            self._break_label.text = f"{m}:{s:02d}"

        def tick(dt):
            self._break_seconds -= 1
            if self._break_seconds <= 0:
                if self._break_ev:
                    self._break_ev.cancel()
                self._step += 1
                self._show_step()
                return False
            m, s = divmod(self._break_seconds, 60)
            self._break_label.text = f"{m}:{s:02d}"
            return True

        if self._break_seconds > 0:
            self._break_ev = Clock.schedule_interval(tick, 1)

        def next_btn(*a):
            if self._break_ev:
                self._break_ev.cancel()
            self._step += 1
            self._show_step()

        self._content.add_widget(Button(text="Next (skip break)", font_size="20sp", size_hint_y=None, height=56, on_press=next_btn))
        self._content.add_widget(Button(text="Cancel", size_hint_y=None, height=48, on_press=self._go_main))

    def _show_summary(self):
        app = App.get_running_app()
        records = [r for r in load_records(app) if r.get("session_id") == self._session_id]
        mode = load_settings(app).get("average_mode", "average_all")
        left = [r for r in records if r.get("hand") == "Left"]
        right = [r for r in records if r.get("hand") == "Right"]

        def avg_vals(recs, key):
            vals = [safe_int(r.get(key)) for r in recs if safe_int(r.get(key)) is not None]
            return round(sum(vals) / len(vals)) if vals else "—"

        def single_result(r, label_prefix):
            return (
                r.get("sys", "—"),
                r.get("dis", "—"),
                r.get("pulse", "—"),
                f"{label_prefix}\nSys: {r.get('sys', '—')}  Dis: {r.get('dis', '—')}  Pulse: {r.get('pulse', '—')}",
            )

        if mode == "last_round_only":
            # ESH-style: discard Round 1, average Round 2 only
            r2 = [r for r in records if r.get("round") == "2"]
            if r2:
                avg_sys = avg_vals(r2, "sys")
                avg_dis = avg_vals(r2, "dis")
                avg_pulse = avg_vals(r2, "pulse")
                result_label = f"Result (last round only):\nSys: {avg_sys}  Dis: {avg_dis}  Pulse: {avg_pulse}"
            else:
                avg_sys = avg_dis = avg_pulse = "—"
                result_label = "No Round 2 data"
        elif mode == "higher_arm_avg":
            # Arm with higher average systolic → average of that arm's 2 readings
            avg_sys_l = sum(safe_int(r.get("sys")) or 0 for r in left) / len(left) if left else 0
            avg_sys_r = sum(safe_int(r.get("sys")) or 0 for r in right) / len(right) if right else 0
            chosen = left if avg_sys_l >= avg_sys_r else right
            if chosen:
                avg_sys = avg_vals(chosen, "sys")
                avg_dis = avg_vals(chosen, "dis")
                avg_pulse = avg_vals(chosen, "pulse")
                result_label = f"Result (higher-arm average):\nSys: {avg_sys}  Dis: {avg_dis}  Pulse: {avg_pulse}"
            else:
                avg_sys = avg_dis = avg_pulse = "—"
                result_label = "No data"
        elif mode == "higher_arm_lower":
            # Arm with higher avg systolic → use the reading with lowest diastolic on that arm
            avg_sys_l = sum(safe_int(r.get("sys")) or 0 for r in left) / len(left) if left else 0
            avg_sys_r = sum(safe_int(r.get("sys")) or 0 for r in right) / len(right) if right else 0
            chosen = left if avg_sys_l >= avg_sys_r else right
            if chosen:
                chosen = sorted(chosen, key=lambda r: safe_int(r.get("dis")) or 999)
                avg_sys, avg_dis, avg_pulse, result_label = single_result(
                    chosen[0], "Result (higher-arm, lower reading):"
                )
            else:
                avg_sys = avg_dis = avg_pulse = "—"
                result_label = "No data"
        elif mode == "higher_d_hand_lower":
            # Hand with higher average diastolic → use the measurement with lower diastolic on that hand
            avg_dis_left = sum(safe_int(r.get("dis")) or 0 for r in left) / len(left) if left else 0
            avg_dis_right = sum(safe_int(r.get("dis")) or 0 for r in right) / len(right) if right else 0
            chosen = left if avg_dis_left >= avg_dis_right else right
            if chosen:
                chosen = sorted(chosen, key=lambda r: safe_int(r.get("dis")) or 999)
                avg_sys, avg_dis, avg_pulse, result_label = single_result(
                    chosen[0], "Result (higher-D hand, lower reading):"
                )
            else:
                avg_sys = avg_dis = avg_pulse = "—"
                result_label = "No data"
        else:
            # average_all: average of all 4
            sys_vals = [safe_int(r.get("sys")) for r in records if safe_int(r.get("sys")) is not None]
            dis_vals = [safe_int(r.get("dis")) for r in records if safe_int(r.get("dis")) is not None]
            pulse_vals = [safe_int(r.get("pulse")) for r in records if safe_int(r.get("pulse")) is not None]
            avg_sys = round(sum(sys_vals) / len(sys_vals)) if sys_vals else "—"
            avg_dis = round(sum(dis_vals) / len(dis_vals)) if dis_vals else "—"
            avg_pulse = round(sum(pulse_vals) / len(pulse_vals)) if pulse_vals else "—"
            result_label = f"Average result:\nSys: {avg_sys}  Dis: {avg_dis}  Pulse: {avg_pulse}"

        self._content.add_widget(Label(
            text=f"All 4 measurements saved.\n\n{result_label}",
            font_size="22sp",
            size_hint_y=None,
            height=220,
        ))
        self._content.add_widget(Button(text="Done", font_size="24sp", size_hint_y=None, height=56, on_press=self._go_main))

    def _go_main(self, *args):
        self.manager.current = "main"


# --- Combined chart: one plot with Sys, Dis, Pulse; zones; axis numbers; legend at bottom ---
# Pressure zones: 130–140 elevated (yellow), 140+ high (red)
ZONE_ELEVATED = (130, 140)
ZONE_HIGH = 140

# Colors: Sys, Dis, Pulse
COLOR_SYS = (0.6, 0.2, 0.2, 1)
COLOR_DIS = (0.2, 0.4, 0.7, 1)
COLOR_PULSE = (0.2, 0.6, 0.3, 1)


class CombinedChart(Widget):
    """One plot: full day X-axis; horizontal grid lines; zones; lines + point markers; legend at bottom."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.points_sys = []
        self.points_dis = []
        self.points_pulse = []
        self.day_start = None  # datetime at 00:00:00 for selected day (full-day X range)
        self._axis_labels = []
        self.bind(size=self._draw)

    def _draw(self, *args):
        self.canvas.clear()
        for c in self._axis_labels[:]:
            self.remove_widget(c)
        self._axis_labels.clear()

        pad_left = 44
        pad_right = 14
        pad_bottom = 32
        pad_top = 14
        w = self.size[0] - pad_left - pad_right
        h = self.size[1] - pad_bottom - pad_top
        if w <= 0 or h <= 0:
            return

        def pts(points):
            out = [(parse_ts(t), safe_int(v)) for t, v in points]
            return [(t, v) for t, v in out if t is not None and v is not None]

        sys_pts = pts(self.points_sys)
        dis_pts = pts(self.points_dis)
        pulse_pts = pts(self.points_pulse)
        all_pts = sys_pts + dis_pts + pulse_pts

        # Full day X range: 00:00 to 24:00 of selected day
        if self.day_start is not None:
            x_min = self.day_start
            x_max = self.day_start + timedelta(days=1)
        elif all_pts:
            t0 = min(t for t, _ in all_pts)
            x_min = t0.replace(hour=0, minute=0, second=0, microsecond=0)
            x_max = x_min + timedelta(days=1)
        else:
            return
        x_span = (x_max - x_min).total_seconds() or 1

        vals = [v for _, v in all_pts] if all_pts else [80, 120]
        y_min = min(50, min(vals)) if vals else 50
        y_max = max(200, max(vals)) if vals else 200

        def x_pos(t):
            return pad_left + w * ((t - x_min).total_seconds() / x_span)
        def y_pos(v):
            return pad_bottom + h * (v - y_min) / (y_max - y_min) if (y_max - y_min) else pad_bottom

        # Background
        with self.canvas:
            Color(1, 1, 1, 1)
            Rectangle(pos=(0, 0), size=self.size)

        # Pressure zones
        y_130 = y_pos(ZONE_ELEVATED[0])
        y_140 = y_pos(ZONE_ELEVATED[1])
        y_top = pad_bottom + h
        with self.canvas:
            Color(1, 1, 0.5, 0.35)
            Rectangle(pos=(pad_left, min(y_130, y_140)), size=(w, abs(y_140 - y_130)))
            Color(1, 0.4, 0.4, 0.4)
            Rectangle(pos=(pad_left, y_140), size=(w, max(0, y_top - y_140)))

        # Horizontal grid lines (help read pressure values)
        y_ticks = self._ticks(y_min, y_max)
        with self.canvas:
            Color(0.88, 0.88, 0.88, 1)
            for v in y_ticks:
                yp = y_pos(v)
                Line(points=[pad_left, yp, pad_left + w, yp], width=1)
        with self.canvas:
            Color(0.75, 0.75, 0.75, 1)
            Line(points=[pad_left, pad_bottom, pad_left + w, pad_bottom], width=1)
            Line(points=[pad_left, pad_bottom, pad_left, pad_bottom + h], width=1)
            Line(points=[pad_left + w, pad_bottom, pad_left + w, pad_bottom + h], width=1)
            Line(points=[pad_left, pad_bottom + h, pad_left + w, pad_bottom + h], width=1)

        # Y-axis numbers
        for v in y_ticks:
            yp = y_pos(v)
            lbl = Label(text=str(int(v)), font_size="11sp", color=(0.2, 0.2, 0.2, 1), size_hint=(None, None), size=(40, 18), pos=(2, yp - 9))
            self.add_widget(lbl)
            self._axis_labels.append(lbl)

        # X-axis: whole day 00:00, 06:00, 12:00, 18:00, 24:00
        for i in range(5):
            t = x_min + timedelta(hours=6 * i)
            xp = x_pos(t)
            txt = t.strftime("%H:%M") if i < 4 else "24:00"
            lbl = Label(text=txt, font_size="10sp", color=(0.2, 0.2, 0.2, 1), size_hint=(None, None), size=(40, 16), pos=(xp - 20, 4))
            self.add_widget(lbl)
            self._axis_labels.append(lbl)

        # Lines: Sys, Dis (solid), Pulse (dashed)
        def line_coords(points):
            coords = []
            for t, v in sorted(points, key=lambda x: x[0]):
                coords.extend([x_pos(t), y_pos(v)])
            return coords

        point_radius = 5
        with self.canvas:
            if len(sys_pts) >= 2:
                Color(*COLOR_SYS)
                Line(points=line_coords(sys_pts), width=2)
            for t, v in sys_pts:
                Color(*COLOR_SYS)
                Ellipse(pos=(x_pos(t) - point_radius, y_pos(v) - point_radius), size=(point_radius * 2, point_radius * 2))
            if len(dis_pts) >= 2:
                Color(*COLOR_DIS)
                Line(points=line_coords(dis_pts), width=2)
            for t, v in dis_pts:
                Color(*COLOR_DIS)
                Ellipse(pos=(x_pos(t) - point_radius, y_pos(v) - point_radius), size=(point_radius * 2, point_radius * 2))
            if len(pulse_pts) >= 2:
                Color(*COLOR_PULSE)
                Line(points=line_coords(pulse_pts), width=2, dash_length=6, dash_offset=3)
            for t, v in pulse_pts:
                Color(*COLOR_PULSE)
                Ellipse(pos=(x_pos(t) - point_radius, y_pos(v) - point_radius), size=(point_radius * 2, point_radius * 2))

        self._draw_legend(pad_left, w)

    def _ticks(self, lo, hi):
        step = (hi - lo) / 4
        if step <= 0:
            return [lo]
        return [lo + step * i for i in range(5)]

    def _draw_legend(self, x0, w):
        # Small legend: [—] Sys  [—] Dis  [- -] Pulse  at bottom center
        row = BoxLayout(orientation="horizontal", size_hint=(None, None), size=(w, 22), pos=(x0, 4), spacing=12)
        def leg_item(color, text, dashed=False):
            box = BoxLayout(orientation="horizontal", size_hint_x=None, width=70, spacing=4)
            line_w = Widget(size_hint_x=None, width=24, size_hint_y=None, height=14)
            with line_w.canvas:
                Color(*color)
                if dashed:
                    Line(points=[0, 7, 24, 7], width=2, dash_length=4, dash_offset=2)
                else:
                    Line(points=[0, 7, 24, 7], width=2)
            box.add_widget(line_w)
            box.add_widget(Label(text=text, font_size="11sp", color=(0.2, 0.2, 0.2, 1), size_hint_x=None, width=36))
            return box
        row.add_widget(leg_item(COLOR_SYS, "Sys", False))
        row.add_widget(leg_item(COLOR_DIS, "Dis", False))
        row.add_widget(leg_item(COLOR_PULSE, "Pulse", True))
        self.add_widget(row)
        self._axis_labels.append(row)


# --- Arrow button: draws left/right arrow with canvas (no font dependency) ---
class ArrowButton(Button):
    """Button that shows a left or right arrow drawn with canvas."""

    def __init__(self, direction="left", **kwargs):
        kwargs.setdefault("text", "")
        super().__init__(**kwargs)
        self.direction = direction
        self.bind(size=self._draw_arrow, pos=self._draw_arrow, disabled=self._draw_arrow)

    def _draw_arrow(self, *args):
        self.canvas.after.clear()
        w, h = self.size
        if w <= 0 or h <= 0:
            return
        cx, cy = w * 0.5, h * 0.5
        aw, ah = min(14, w * 0.35), min(12, h * 0.35)
        with self.canvas.after:
            if self.disabled:
                Color(0.7, 0.7, 0.7, 1)
            else:
                Color(0.2, 0.2, 0.2, 1)
            if self.direction == "left":
                # Triangle pointing left: tip at left, base at right
                pts = [cx - aw, cy, cx + aw, cy - ah, cx + aw, cy + ah, cx - aw, cy]
            else:
                # Triangle pointing right: tip at right, base at left
                pts = [cx + aw, cy, cx - aw, cy - ah, cx - aw, cy + ah, cx + aw, cy]
            Line(points=pts, width=2.5, close=True)


# --- History screen: arrow day navigation + one combined chart + Back ---
def _day_start(day_str):
    """Parse 'YYYY-MM-DD' to datetime at 00:00:00."""
    try:
        return datetime.strptime(day_str, "%Y-%m-%d")
    except (ValueError, TypeError):
        return None


class HistoryScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        layout = BoxLayout(orientation="vertical", padding=16, spacing=12)

        # Day row: [←] [date] [→]
        day_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=52, spacing=8)
        self._btn_prev = ArrowButton(direction="left", size_hint_x=None, width=56)
        self._btn_prev.bind(on_press=self._prev_day)
        day_row.add_widget(self._btn_prev)
        self._day_label = Label(text="—", font_size="20sp", halign="center", valign="middle")
        self._day_label.bind(size=self._day_label.setter("text_size"))
        day_row.add_widget(self._day_label)
        self._btn_next = ArrowButton(direction="right", size_hint_x=None, width=56)
        self._btn_next.bind(on_press=self._next_day)
        day_row.add_widget(self._btn_next)
        layout.add_widget(day_row)

        # Chart (fixed height, takes remaining space)
        self._chart = CombinedChart(size_hint_y=1, height=340)
        layout.add_widget(self._chart)

        # Back button (fixed at bottom)
        back_btn = Button(text="Back", font_size="22sp", size_hint_y=None, height=52, on_press=self._go_main)
        layout.add_widget(back_btn)

        self.add_widget(layout)
        self._days = []
        self._day_index = 0
        self._records_by_day = {}

    def _go_main(self, *args):
        self.manager.current = "main"

    def _prev_day(self, *args):
        if self._days and self._day_index < len(self._days) - 1:
            self._day_index += 1
            self._set_day_ui()
            self._update_charts()

    def _next_day(self, *args):
        if self._days and self._day_index > 0:
            self._day_index -= 1
            self._set_day_ui()
            self._update_charts()

    def _set_day_ui(self):
        if not self._days:
            self._day_label.text = "No data"
            self._btn_prev.disabled = self._btn_next.disabled = True
            return
        day = self._days[self._day_index]
        self._day_label.text = day
        self._btn_prev.disabled = self._day_index >= len(self._days) - 1
        self._btn_next.disabled = self._day_index <= 0

    def refresh(self):
        records = load_records(App.get_running_app())
        by_day = defaultdict(list)
        for r in records:
            t = parse_ts(r.get("ts"))
            if t:
                day_key = t.strftime("%Y-%m-%d")
                by_day[day_key].append(r)
        for day in by_day:
            by_day[day].sort(key=lambda r: parse_ts(r.get("ts")) or datetime.min)
        self._records_by_day = dict(by_day)
        self._days = sorted(self._records_by_day.keys(), reverse=True)
        self._day_index = 0
        self._set_day_ui()
        self._update_charts()

    def _update_charts(self):
        day = self._days[self._day_index] if self._days and 0 <= self._day_index < len(self._days) else None
        if not day or day not in self._records_by_day:
            self._chart.points_sys = []
            self._chart.points_dis = []
            self._chart.points_pulse = []
            self._chart.day_start = _day_start(day) if day else datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            recs = self._records_by_day[day]
            mode = load_settings(App.get_running_app()).get("average_mode", "average_all")
            # Group by session_id; each session yields one point (the "average" result from settings)
            by_session = defaultdict(list)
            for r in recs:
                sid = r.get("session_id") or ""
                by_session[sid].append(r)
            for sid in by_session:
                by_session[sid].sort(key=lambda r: parse_ts(r.get("ts")) or datetime.min)
            points_sys = []
            points_dis = []
            points_pulse = []
            for sid, session_recs in by_session.items():
                if sid:
                    # Full session: compute single result from settings
                    res = compute_session_result(session_recs, mode)
                    if res:
                        ts, sys_v, dis_v, pulse_v = res
                        if sys_v is not None:
                            points_sys.append((ts, str(sys_v)))
                        if dis_v is not None:
                            points_dis.append((ts, str(dis_v)))
                        if pulse_v is not None:
                            points_pulse.append((ts, str(pulse_v)))
                else:
                    # Legacy single records (no session_id): show each as one point
                    for r in session_recs:
                        t = r.get("ts")
                        if safe_int(r.get("sys")) is not None:
                            points_sys.append((t, r.get("sys")))
                        if safe_int(r.get("dis")) is not None:
                            points_dis.append((t, r.get("dis")))
                        if safe_int(r.get("pulse")) is not None:
                            points_pulse.append((t, r.get("pulse")))
            # Sort by time
            def ts_key(p):
                dt = parse_ts(p[0])
                return dt or datetime.min
            points_sys.sort(key=ts_key)
            points_dis.sort(key=ts_key)
            points_pulse.sort(key=ts_key)
            self._chart.points_sys = points_sys
            self._chart.points_dis = points_dis
            self._chart.points_pulse = points_pulse
            self._chart.day_start = _day_start(day)
        Clock.schedule_once(lambda dt: self._redraw_chart(), 0)

    def _redraw_chart(self):
        self._chart._draw()


# --- Settings screen: customize measurement process ---
# Each entry: (key, label, description, url)
AVERAGE_MODES = [
    (
        "average_all",
        "Average of all 4 readings",
        "Simple mean of all four measurements (both arms, two rounds). "
        "Multiple readings improve reliability; averaging is widely used in clinic and home monitoring.",
        "https://www.ncbi.nlm.nih.gov/books/NBK482189/",
    ),
    (
        "last_round_only",
        "Last round only (ESH-style: discard Round 1, avg Round 2)",
        "Use only the second round of measurements; discard the first round. "
        "First readings are often higher; ESH and others recommend discarding the first and averaging the rest.",
        "https://www.eshonline.org/guidelines/blood-pressure-monitoring/",
    ),
    (
        "higher_arm_avg",
        "Higher-arm average (arm with higher sys → avg of that arm)",
        "Identify the arm with the higher average systolic pressure, then report the average of that arm’s two readings. "
        "AHA recommends using the higher-reading arm for diagnosis and cardiovascular risk assessment.",
        "https://www.heart.org/en/news/2022/08/03/are-you-taking-blood-pressure-in-both-arms-you-should-study-finds",
    ),
    (
        "higher_arm_lower",
        "Higher-arm, lower reading (that arm, lowest dis)",
        "Same arm as above (higher average systolic). From that arm’s two readings, use the one with the lower diastolic. "
        "Useful when you want a single, more conservative reading from the higher arm.",
        "https://www.ahajournals.org/doi/10.1161/HYPERTENSIONAHA.121.18921",
    ),
    (
        "higher_d_hand_lower",
        "Higher-D hand: use lower reading on that hand",
        "Identify the hand (arm) with the higher average diastolic pressure. "
        "From that hand’s two measurements, use the single reading with the lower diastolic value.",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC8109470/",
    ),
]


class SettingsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        scroll = ScrollView(size_hint=(1, 1))
        layout = BoxLayout(orientation="vertical", padding=24, spacing=14, size_hint_y=None)
        layout.bind(minimum_height=layout.setter("height"))

        layout.add_widget(Label(text="Measurement settings", font_size="24sp", size_hint_y=None, height=44))
        layout.add_widget(Label(
            text="Customize the 4-step measurement process (both arms, 2 rounds).",
            font_size="14sp",
            size_hint_y=None,
            height=36,
        ))

        layout.add_widget(Label(text="Break / waiting time (seconds)", font_size="18sp", size_hint_y=None, height=28))
        self._break_input = TextInput(
            hint_text="e.g. 60 (1 min)",
            input_filter="int",
            font_size="22sp",
            size_hint_y=None,
            height=48,
        )
        layout.add_widget(self._break_input)

        layout.add_widget(Label(
            text="Result calculation (based on ESH, AHA, clinical protocols)",
            font_size="18sp",
            size_hint_y=None,
            height=28,
        ))
        mode_values = [m[1] for m in AVERAGE_MODES]
        self._mode_spinner = Spinner(
            text=mode_values[0],
            values=mode_values,
            font_size="16sp",
            size_hint_y=None,
            height=56,
        )
        self._mode_spinner.bind(text=self._on_mode_changed)
        layout.add_widget(self._mode_spinner)

        layout.add_widget(Label(text="Description", font_size="16sp", size_hint_y=None, height=24))
        self._desc_label = Label(
            text="",
            font_size="14sp",
            size_hint_y=None,
            height=100,
            halign="left",
            valign="top",
        )
        def _set_desc_text_size(inst, size):
            inst.text_size = (size[0] - 16, None)
        self._desc_label.bind(size=_set_desc_text_size)
        self._desc_label.bind(texture_size=lambda i, v: setattr(i, "height", max(80, v[1] + 12)))
        layout.add_widget(self._desc_label)

        self._current_source_url = ""
        self._source_btn = Button(
            text="Open source link",
            font_size="16sp",
            size_hint_y=None,
            height=44,
            on_press=self._open_source,
        )
        layout.add_widget(self._source_btn)

        layout.add_widget(Widget(size_hint_y=None, height=20))
        btn = Button(text="Save and back", font_size="22sp", size_hint_y=None, height=52, on_press=self._save_and_back)
        layout.add_widget(btn)
        scroll.add_widget(layout)
        self.add_widget(scroll)
        self._on_mode_changed(None, self._mode_spinner.text)

    def _on_mode_changed(self, spinner, text):
        for m in AVERAGE_MODES:
            if m[1] == text:
                self._desc_label.text = m[2]
                self._current_source_url = m[3] if len(m) > 3 else ""
                self._source_btn.disabled = not self._current_source_url
                break

    def _open_source(self, *args):
        if self._current_source_url:
            try:
                webbrowser.open(self._current_source_url)
            except Exception:
                pass

    def refresh(self):
        app = App.get_running_app()
        s = load_settings(app)
        self._break_input.text = str(s.get("break_seconds", 60))
        mode_key = s.get("average_mode", "average_all")
        for m in AVERAGE_MODES:
            if m[0] == mode_key:
                self._mode_spinner.text = m[1]
                self._on_mode_changed(None, m[1])
                break

    def _save_and_back(self, *args):
        app = App.get_running_app()
        sec = safe_int(self._break_input.text)
        if sec is not None and sec >= 0:
            pass
        else:
            sec = 60
        mode_key = "average_all"
        for m in AVERAGE_MODES:
            if m[1] == self._mode_spinner.text:
                mode_key = m[0]
                break
        save_settings(app, {"break_seconds": sec, "average_mode": mode_key})
        self.manager.current = "main"


# --- App ---
class BlodePresserApp(App):
    def build(self):
        sm = ScreenManager()
        sm.add_widget(MainScreen(name="main"))
        sm.add_widget(MeasureScreen(name="measure"))
        sm.add_widget(HistoryScreen(name="history"))
        sm.add_widget(SettingsScreen(name="settings"))
        return sm


if __name__ == "__main__":
    BlodePresserApp().run()
