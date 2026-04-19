"""
Pytest configuration and shared fixtures.
"""
import pytest
import pandas as pd
from decimal import Decimal
from datetime import datetime, timezone


# ─── Fixtures de data ────────────────────────────────────────────────────────

@pytest.fixture
def utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


@pytest.fixture
def sample_datetime() -> datetime:
    return datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
