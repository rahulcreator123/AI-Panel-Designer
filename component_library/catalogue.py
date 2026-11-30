"""Manufacturer-aware component catalogue with provenance tracking."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "component_catalogue.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS components (
    component_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    manufacturer TEXT NOT NULL,
    product_series TEXT NOT NULL,
    model TEXT NOT NULL,
    description TEXT,
    rated_voltage_v REAL,
    rated_current_a REAL,
    rated_frequency_hz REAL,
    breaking_capacity_ka REAL,
    poles INTEGER,
    width_mm REAL,
    height_mm REAL,
    depth_mm REAL,
    terminal_data_json TEXT,
    datasheet_url TEXT,
    source_document TEXT,
    source_revision TEXT,
    verification_status TEXT NOT NULL,
    commercial_use_status TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_components_category
ON components(category);
CREATE INDEX IF NOT EXISTS idx_components_manufacturer
ON components(manufacturer);
CREATE INDEX IF NOT EXISTS idx_components_model
ON components(model);
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


@contextmanager
def database():
    """Provide a SQLite connection with explicit commit and safe cleanup."""
    connection = connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def validate_component(data):
    required = [
        "component_id",
        "category",
        "manufacturer",
        "product_series",
        "model",
        "verification_status",
        "commercial_use_status",
    ]

    for field in required:
        if not isinstance(data.get(field), str) or not data[field].strip():
            raise ValueError(f"{field} is required")

    allowed_verification = {
        "UNVERIFIED",
        "DATASHEET_REVIEWED",
        "MANUFACTURER_CONFIRMED",
    }

    if data["verification_status"] not in allowed_verification:
        raise ValueError("Invalid verification_status")

    allowed_commercial = {
        "UNKNOWN",
        "PERMITTED",
        "RESTRICTED",
        "PROHIBITED",
    }

    if data["commercial_use_status"] not in allowed_commercial:
        raise ValueError("Invalid commercial_use_status")

    numeric_fields = [
        "rated_voltage_v",
        "rated_current_a",
        "rated_frequency_hz",
        "breaking_capacity_ka",
        "width_mm",
        "height_mm",
        "depth_mm",
    ]

    for field in numeric_fields:
        value = data.get(field)
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{field} must be numeric")
            if value <= 0:
                raise ValueError(f"{field} must be greater than zero")

    poles = data.get("poles")
    if poles is not None:
        if isinstance(poles, bool) or not isinstance(poles, int) or poles <= 0:
            raise ValueError("poles must be a positive integer")

    return data


def add_component(data):
    validate_component(data)

    fields = [
        "component_id", "category", "manufacturer", "product_series",
        "model", "description", "rated_voltage_v", "rated_current_a",
        "rated_frequency_hz", "breaking_capacity_ka", "poles",
        "width_mm", "height_mm", "depth_mm", "terminal_data_json",
        "datasheet_url", "source_document", "source_revision",
        "verification_status", "commercial_use_status"
    ]

    values = []
    for field in fields:
        value = data.get(field)
        if field == "terminal_data_json" and isinstance(value, (dict, list)):
            value = json.dumps(value)
        values.append(value)

    placeholders = ", ".join("?" for _ in fields)
    columns = ", ".join(fields)

    with database() as db:
        db.execute(
            f"INSERT INTO components ({columns}) VALUES ({placeholders})",
            values,
        )

    return get_component(data["component_id"])


def get_component(component_id):
    with database() as db:
        row = db.execute(
            "SELECT * FROM components WHERE component_id = ?",
            (component_id,),
        ).fetchone()
    return dict(row) if row else None


def search_components(category=None, manufacturer=None, model=None, limit=100):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")

    query = "SELECT * FROM components WHERE 1=1"
    params = []

    for field, value in (
        ("category", category),
        ("manufacturer", manufacturer),
        ("model", model),
    ):
        if value:
            query += f" AND {field} LIKE ?"
            params.append(f"%{value}%")

    query += " ORDER BY manufacturer, category, model LIMIT ?"
    params.append(limit)

    with database() as db:
        rows = db.execute(query, params).fetchall()

    return [dict(row) for row in rows]


def initialize_catalogue():
    with database():
        pass


