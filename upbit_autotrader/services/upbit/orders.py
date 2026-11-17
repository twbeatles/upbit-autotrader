"""
Native Upbit REST API client with JWT authentication and pocket-based rate limiting.
Follows the official Upbit Open API specifications (2026).
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)




from .order_cancel import UpbitOrderCancelMixin
from .order_placement import UpbitOrderPlacementMixin
from .order_query import UpbitOrderQueryMixin


class UpbitOrdersMixin(UpbitOrderPlacementMixin, UpbitOrderQueryMixin, UpbitOrderCancelMixin):
    """Backward-compat composite (SOLID composition)."""
