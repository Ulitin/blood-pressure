"""
Persistent storage for blood pressure records.
Uses CSV file in app user_data_dir (works on PC and Android).
"""
import csv
import os

FILENAME = "blode_presser_records.csv"
HEADER = ("sys", "dis", "pulse", "hand", "ts")


def _data_path(app):
    return os.path.join(app.user_data_dir, FILENAME)


def load_records(app):
    """Load list of records. Each: {sys, dis, pulse, hand, ts} (ts = ISO datetime)."""
    path = _data_path(app)
    if not os.path.exists(path):
        return []
    records = []
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, fieldnames=HEADER)
            next(reader, None)
            for row in reader:
                records.append(dict(row))
    except (OSError, csv.Error):
        pass
    return records


def save_records(app, records):
    """Save list of records to CSV."""
    path = _data_path(app)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=HEADER)
            writer.writeheader()
            writer.writerows(records)
    except OSError:
        pass
