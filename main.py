"""
Blode Presser - Android app with Python logic.
Entry point and app logic. Records: sys presser, dis presser, pulse.
Stores data in app user_data_dir (CSV file). Includes which hand was used.
"""
from datetime import datetime

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from storage import load_records, save_records


def format_ts(iso_ts):
    """Format ISO timestamp for display: DD.MM.YYYY HH:MM"""
    try:
        dt = datetime.fromisoformat(iso_ts)
        return dt.strftime("%d.%m.%Y %H:%M")
    except (ValueError, TypeError):
        return "—"


class BlodePresserApp(App):
    """Main Kivy app: UI + Python logic + persistent storage."""

    def build(self):
        scroll = ScrollView(size_hint=(1, 1))
        self.root = BoxLayout(orientation="vertical", padding=20, spacing=15, size_hint_y=None)
        self.root.bind(minimum_height=self.root.setter("height"))

        # Sys presser (systolic)
        self.root.add_widget(Label(text="Sys presser", font_size="18sp", size_hint_y=None, height=30))
        self.sys_input = TextInput(
            hint_text="e.g. 120",
            multiline=False,
            input_filter="int",
            font_size="22sp",
            size_hint_y=None,
            height=48,
        )
        self.root.add_widget(self.sys_input)

        # Dis presser (diastolic)
        self.root.add_widget(Label(text="Dis presser", font_size="18sp", size_hint_y=None, height=30))
        self.dis_input = TextInput(
            hint_text="e.g. 80",
            multiline=False,
            input_filter="int",
            font_size="22sp",
            size_hint_y=None,
            height=48,
        )
        self.root.add_widget(self.dis_input)

        # Pulse
        self.root.add_widget(Label(text="Pulse", font_size="18sp", size_hint_y=None, height=30))
        self.pulse_input = TextInput(
            hint_text="e.g. 72",
            multiline=False,
            input_filter="int",
            font_size="22sp",
            size_hint_y=None,
            height=48,
        )
        self.root.add_widget(self.pulse_input)

        # Hand used for measurement
        hand_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=48, spacing=10)
        hand_row.add_widget(Label(text="Hand", font_size="18sp", size_hint_x=None, width=80))
        self.hand_spinner = Spinner(
            text="Left",
            values=("Left", "Right"),
            font_size="22sp",
            size_hint_x=1,
        )
        hand_row.add_widget(self.hand_spinner)
        self.root.add_widget(hand_row)

        self.result_label = Label(
            text="Enter values and tap Save",
            font_size="20sp",
            size_hint_y=None,
            height=36,
        )
        self.root.add_widget(self.result_label)

        btn = Button(text="Save result", font_size="24sp", size_hint_y=None, height=56)
        btn.bind(on_press=self.on_save)
        self.root.add_widget(btn)

        self.root.add_widget(Label(text="History", font_size="20sp", size_hint_y=None, height=40))
        self.history_layout = BoxLayout(orientation="vertical", size_hint_y=None, spacing=6)
        self.history_layout.bind(minimum_height=self.history_layout.setter("height"))
        self.root.add_widget(self.history_layout)

        scroll.add_widget(self.root)
        return scroll

    def on_start(self):
        """Load stored records and show history."""
        self.refresh_history()

    def refresh_history(self):
        """Reload records from storage and redraw history list (newest first)."""
        self.history_layout.clear_widgets()
        records = load_records(self)
        for r in reversed(records):
            sys_v = r.get("sys", "—")
            dis_v = r.get("dis", "—")
            pulse_v = r.get("pulse", "—")
            hand = r.get("hand", "—")
            ts = format_ts(r.get("ts", ""))
            line = f"{ts} — {hand} hand: Sys {sys_v}, Dis {dis_v}, Pulse {pulse_v}"
            self.history_layout.add_widget(
                Label(
                    text=line,
                    font_size="16sp",
                    size_hint_y=None,
                    height=32,
                )
            )

    def on_save(self, instance):
        """Read the 3 fields, save record to storage, refresh history."""
        sys_val = self.sys_input.text.strip()
        dis_val = self.dis_input.text.strip()
        pulse_val = self.pulse_input.text.strip()
        if not sys_val and not dis_val and not pulse_val:
            self.result_label.text = "Enter at least one value"
            return
        hand = self.hand_spinner.text
        record = {
            "sys": sys_val or "—",
            "dis": dis_val or "—",
            "pulse": pulse_val or "—",
            "hand": hand,
            "ts": datetime.now().isoformat(),
        }
        records = load_records(self)
        records.append(record)
        save_records(self, records)
        self.result_label.text = f"Saved: {hand} hand — Sys {record['sys']}, Dis {record['dis']}, Pulse {record['pulse']}"
        self.sys_input.text = ""
        self.dis_input.text = ""
        self.pulse_input.text = ""
        self.refresh_history()


if __name__ == "__main__":
    BlodePresserApp().run()
