from __future__ import annotations

import os
from typing import Optional, Tuple


def load_env() -> None:
    """Optional: load .env if python-dotenv is available."""
    try:
        from dotenv import load_dotenv  # type: ignore
    except Exception:
        return
    load_dotenv()


def get_credentials() -> Tuple[Optional[str], Optional[str]]:
    """Read BaoStock credentials from environment variables.

    Returns a tuple (username, password). Both may be None for anonymous login.
    """
    user = os.getenv("BAOSTOCK_USERNAME") or None
    pwd = os.getenv("BAOSTOCK_PASSWORD") or None
    return user, pwd
