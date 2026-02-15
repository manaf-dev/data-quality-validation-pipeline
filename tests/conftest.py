"""Pytest configuration and shared fixtures."""

import pandas as pd
import pytest

from src.pipeline.utils import Config


@pytest.fixture
def config() -> Config:
    """Load project configuration for pipeline unit tests."""
    cfg = Config()
    cfg.load("config/pipeline_config.yaml")
    return cfg


@pytest.fixture
def raw_df() -> pd.DataFrame:
    """Provide deterministic in-memory raw dataset for all tests."""
    return pd.DataFrame(
        {
            "customer_id": [1, 2, 3, 4, 5, 6],
            "first_name": ["John", " Jane ", None, "MARY", "Robert", "Alice"],
            "last_name": ["Doe", "Smith", "Johnson", "Brown", None, "Miller"],
            "email": [
                "john.doe@gmail.com",
                " JANE.SMITH@COMPANY.COM ",
                " Bob.Johnson@Email.com ",
                "mary.brown@gmail.com",
                "robert.wilson@yahoo.com",
                "alice.miller@work.com",
            ],
            "phone": [
                "555-123-4567",
                "555.987.6543",
                "(555) 234-5678",
                "5553456789",
                "555-456-7890",
                "555-678-9012",
            ],
            "date_of_birth": [
                "1985-03-15",
                " 1990-07-22 ",
                "1988-11-08",
                "1975/05/10",
                "2005-12-25",
                "invalid_date",
            ],
            "address": [
                "123 Main St New York NY 10001",
                "95000",
                "456 Oak Ave Los Angeles CA 90001",
                "789 Pine Rd Chicago IL 60601",
                None,
                "131 Spruce St San Diego CA 92101",
            ],
            "income": [
                "75000",
                "active",
                None,
                "120000",
                "55000",
                "88000",
            ],
            "account_status": [
                "active",
                "2024-01-11",
                "suspended",
                None,
                "active",
                "active",
            ],
            "created_date": [
                "2024-01-10",
                None,
                "2024-01-12",
                "2024-01-13",
                "01/15/2024",
                "invalid_date",
            ],
        }
    )
