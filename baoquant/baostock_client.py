from __future__ import annotations

import baostock as bs
import logging


log = logging.getLogger(__name__)


class BaoStockClient:
    """Minimal BaoStock client wrapper.

    Handles login/logout and can be used as a context manager.
    """

    def __init__(self, username: str | None = None, password: str | None = None, *, auto_login: bool = True) -> None:
        self.username = username
        self.password = password
        self.logged_in = False
        if auto_login:
            self.login()

    def login(self) -> None:
        if self.logged_in:
            return
        log.info("Logging into BaoStock (with%s credentials)", "" if (self.username or self.password) else "out")
        if self.username is not None or self.password is not None:
            lg = bs.login(user_id=self.username or "", password=self.password or "")
        else:
            lg = bs.login()
        if lg.error_code != "0":
            log.error("BaoStock login failed: %s %s", lg.error_code, lg.error_msg)
            raise RuntimeError(f"BaoStock login failed: {lg.error_code} {lg.error_msg}")
        self.logged_in = True
        log.info("BaoStock login success")

    def logout(self) -> None:
        if self.logged_in:
            bs.logout()
            self.logged_in = False
            log.info("BaoStock logout done")

    def __enter__(self) -> "BaoStockClient":
        if not self.logged_in:
            self.login()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.logout()

    def ping(self) -> bool:
        """Perform a trivial query to validate the session.
        Returns True on success.
        """
        rs = bs.query_trade_dates(start_date="2020-01-01", end_date="2020-01-02")
        ok = rs.error_code == "0"
        log.debug("Ping error_code=%s, ok=%s", rs.error_code, ok)
        return ok
