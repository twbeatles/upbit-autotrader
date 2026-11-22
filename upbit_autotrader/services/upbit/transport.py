"""
Native Upbit REST API client with JWT authentication and pocket-based rate limiting.
Follows the official Upbit Open API specifications (2026).
"""

from __future__ import annotations

import logging
import re
import urllib.parse
from typing import Any, Dict, Optional

from upbit_autotrader.services.rate_limit import is_rate_limit_error

logger = logging.getLogger(__name__)



class UpbitTransportMixin:
    """HTTP transport + rate-limit responsibility (SRP)."""

    BASE_URL: str
    session: Any
    timeout: float
    access_key: str
    secret_key: str
    rate_limit_state: Any
    _generate_jwt_token: Any

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        rate_group: str = "default",
        auth: bool = True,
    ) -> Any:
        # 2026-11-16 공지: API Path 형식 준수 (선행/중간 슬래시 1개, 후행 슬래시 금지).
        url = f"{self.BASE_URL}{self._normalize_path(path)}"

        # Open API 2026 guidelines: Prevent duplicate headers across session and request
        if "Content-Type" in self.session.headers:
            self.session.headers.pop("Content-Type", None)

        headers: Dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": "UpbitProAlgoTrader/3.3",
        }

        query_str: Optional[str] = None
        cleaned_params: Optional[Dict[str, Any]] = None
        if params:
            cleaned_params = {k: v for k, v in params.items() if v is not None}
            if cleaned_params:
                query_str = urllib.parse.urlencode(cleaned_params, doseq=True)

        body_str: Optional[str] = None
        if json_data:
            cleaned_body = {k: v for k, v in json_data.items() if v is not None}
            if cleaned_body:
                body_str = urllib.parse.urlencode(cleaned_body, doseq=True)

        if auth and self.access_key and self.secret_key:
            hash_target = query_str or body_str
            headers["Authorization"] = self._generate_jwt_token(hash_target)

        self.rate_limit_state.wait_before_call(rate_group)
        self.rate_limit_state.mark_call(rate_group)

        try:
            method_upper = method.upper()
            if method_upper == "GET":
                resp = self.session.get(url, params=cleaned_params, headers=headers, timeout=self.timeout)
            elif method_upper == "POST":
                headers["Content-Type"] = "application/json"
                resp = self.session.post(url, json=json_data, headers=headers, timeout=self.timeout)
            elif method_upper == "DELETE":
                if json_data is not None:
                    headers["Content-Type"] = "application/json"
                resp = self.session.delete(url, params=cleaned_params, json=json_data, headers=headers, timeout=self.timeout)
            else:
                if json_data is not None:
                    headers["Content-Type"] = "application/json"
                resp = self.session.request(method_upper, url, params=cleaned_params, json=json_data, headers=headers, timeout=self.timeout)
        except Exception as exc:
            if is_rate_limit_error(exc):
                self.rate_limit_state.penalize(rate_group, seconds=1.0)
            raise

        self.rate_limit_state.observe_response(rate_group, resp)

        if resp.status_code in (429, 418):
            # 429: 요청 수 제한 초과, 418: 과도한 반복 요청으로 인한 제한.
            self.rate_limit_state.penalize(rate_group, seconds=2.0)
            raise RuntimeError(f"Upbit Rate Limit ({resp.status_code}) hit on {path}: {resp.text}")

        if not resp.ok:
            # 2026-11-16 공지: 오류 식별은 error.name 기준으로 처리한다
            # (error.message는 안내 문구로 변경될 수 있음).
            try:
                err_body = resp.json()
                err_obj = err_body.get("error", {}) if isinstance(err_body, dict) else {}
                err_name = err_obj.get("name", "ApiError") if isinstance(err_obj, dict) else "ApiError"
                err_msg = err_obj.get("message", resp.text) if isinstance(err_obj, dict) else resp.text
                raise RuntimeError(f"Upbit API error ({resp.status_code}, {err_name}): {err_msg}")
            except (ValueError, KeyError):
                resp.raise_for_status()

        return resp.json()

    @staticmethod
    def _normalize_path(path: Any) -> str:
        """요청 Path 정규화: 중복 슬래시 제거, 후행 슬래시 제거, 선행 슬래시 보장."""
        text = str(path or "")
        if not text.startswith("/"):
            text = "/" + text
        text = re.sub(r"/{2,}", "/", text)
        if len(text) > 1:
            text = text.rstrip("/")
        return text or "/"
