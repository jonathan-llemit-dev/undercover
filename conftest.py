"""Shared test setup: every test starts from a fresh copy of data/."""

import os
from pathlib import Path

import pytest

os.environ["UNDERCOVER_DB"] = str(
    Path(__file__).parent / "backend" / "tests" / "undercover.db"
)


@pytest.fixture(autouse=True)
def fresh_database():
    """Rebuild the test database before each test."""
    from backend import db

    db.reset()
