"""Root pytest config — loads .env and configures logging for tests."""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env", override=False)

# Use a safe test API key if not set (avoids ValueError in ExchangeRatesExtractor)
os.environ.setdefault("EXCHANGE_RATES_API_KEY", "test_key_placeholder")


@pytest.fixture(autouse=True)
def reset_faker_seed():
    """Ensure deterministic order generation across tests."""
    import random
    from faker import Faker
    Faker.seed(42)
    random.seed(42)
    yield
