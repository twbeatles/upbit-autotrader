"""
Native Upbit REST API client with JWT authentication and pocket-based rate limiting.
Follows the official Upbit Open API specifications (2026).
"""

from __future__ import annotations

import logging
from typing import Optional

import requests

from upbit_autotrader.core.config import Config
from upbit_autotrader.services.rate_limit import RateLimitState

logger = logging.getLogger(__name__)



from .account import UpbitAccountMixin
from .auth import UpbitAuthMixin
from .market import UpbitMarketMixin
from .orders import UpbitOrdersMixin
from .transport import UpbitTransportMixin


class UpbitRestClient(UpbitAuthMixin, UpbitTransportMixin, UpbitAccountMixin, UpbitOrdersMixin, UpbitMarketMixin):
    """
    Direct REST API client for Upbit with official JWT authentication,
    Remaining-Req header monitoring, and pocket-based rate limiting.
    Compatible with pyupbit.Upbit duck typing interface.
    """

    BASE_URL = "https://api.upbit.com"

    def __init__(
        self,
        access_key: str,
        secret_key: str,
        session: Optional[requests.Session] = None,
        rate_limit_state: Optional[RateLimitState] = None,
        timeout: float = 10.0,
    ):
        self.access_key = str(access_key or "").strip()
        self.secret_key = str(secret_key or "").strip()
        self.session = session or requests.Session()
        self.timeout = float(timeout)

        intervals = dict(getattr(Config, "API_MIN_INTERVAL_BY_GROUP_SEC", {}) or {})
        self.rate_limit_state = rate_limit_state or RateLimitState(min_interval_by_group=intervals)
