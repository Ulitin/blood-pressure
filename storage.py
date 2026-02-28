"""
Persistent storage for blood pressure records and app settings.
Uses CSV + JSON in app user_data_dir (works on PC and Android).
"""
import csv
import json
import os

FILENAME = "blode_presser_records.csv"
SETTINGS_FILENAME = "settings.json"
HEADER = ("sys", "dis", "pulse", "hand", "ts", "session_id", "round")

DEFAULT_SETTINGS = {
    "break_seconds": 60,
    "average_mode": "average_all",  # or "higher_d_hand_lower"
}

# Backward compat: old files may have only first 5 columns
LEGACY_HEADER = ("sys", "dis", "pulse", "hand", "ts")


def _data_path(app):
    return os.path.join(app.user_data_dir, FILENAME)


def _detect_header(path):
    """Return list of column names from first line of CSV."""
    if not os.path.exists(path):
        return list(HEADER)
    with open(path, "r", encoding="utf-8", newline="") as f:
        first = f.readline().strip().split(",")
    return first if first else list(HEADER)


def load_records(app):
    """Load list of records. Each: sys, dis, pulse, hand, ts, session_id?, round?."""
    path = _data_path(app)
    if not os.path.exists(path):
        return []
    records = []
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, fieldnames=HEADER, restval="")
            for row in reader:
                if row.get("sys") == "sys":
                    continue
                records.append(dict(row))
    except (OSError, csv.Error):
        pass
    return records


def save_records(app, records):
    """Save full list of records to CSV. Uses HEADER (with session_id, round)."""
    path = _data_path(app)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=HEADER, extrasaction="ignore")
            writer.writeheader()
            for r in records:
                row = {k: r.get(k, "") for k in HEADER}
                writer.writerow(row)
    except OSError:
        pass


def append_record(app, record):
    """Append one record to CSV. Record can have session_id, round."""
    records = load_records(app)
    row = {k: record.get(k, "") for k in HEADER}
    records.append(row)
    save_records(app, records)


def _settings_path(app):
    return os.path.join(app.user_data_dir, SETTINGS_FILENAME)


def load_settings(app):
    """Load settings dict. Keys: break_seconds, average_mode."""
    path = _settings_path(app)
    if not os.path.exists(path):
        return dict(DEFAULT_SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        out = dict(DEFAULT_SETTINGS)
        out.update(data)
        return out
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_SETTINGS)


def save_settings(app, settings):
    """Save settings dict (break_seconds, average_mode)."""
    path = _settings_path(app)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {k: settings.get(k, v) for k, v in DEFAULT_SETTINGS.items()}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=0)
    except OSError:
        pass
