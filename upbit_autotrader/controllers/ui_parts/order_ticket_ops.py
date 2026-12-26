"""Securities-app style order ticket (MTS/HMS patterns).

Single-symbol ticket docked in the trading page: symbol + order type +
price/qty inputs, amount presets, paper/live badge, dry-run validation
via POST /v1/order/test, and a confirm gate (live always confirms).
"""
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from upbit_autotrader.core.config import Config
from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui.components.forms import link_labels
from upbit_autotrader.ui.components.status_badge import set_status_badge
from upbit_autotrader.ui.formatting import SIDE_LABELS, format_quantity

PRESET_PCTS = (10, 25, 50, 100)
ORDER_KINDS = ("시장가", "지정가", "최유리")
TICKET_WIDTH = 272
QUANTITY_DECIMALS = 8

_KIND_HINTS = {
    "시장가": "매수는 원화 금액, 매도는 코인 수량으로 주문합니다.",
    "최유리": "매수는 원화 금액, 매도는 코인 수량으로 주문합니다.",
    "지정가": "지정가는 주문 검증만 지원합니다. 매수·매도는 시장가나 최유리를 이용하세요.",
}


class AmountSpinBox(QDoubleSpinBox):
    """KRW amount or coin quantity: 8 decimals kept, trailing zeros hidden."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setDecimals(QUANTITY_DECIMALS)
        self.setRange(0, 1000000000)
        self.setGroupSeparatorShown(True)

    def textFromValue(self, value: float) -> str:
        return format_quantity(value)


def build_order_ticket(self) -> QWidget:
    """Build the single ticket of the app.

    The widgets are bound to ``self.*``, so building a second ticket would
    leave the first one on screen but disconnected from the orders it sends.
    """
    group = QGroupBox("주문 티켓")
    layout = QVBoxLayout(group)
    layout.setSpacing(tokens.SPACE_XS)

    form = QGridLayout()
    form.setSpacing(tokens.SPACE_XS)
    form.setColumnStretch(1, 1)

    form.addWidget(QLabel("거래 모드"), 0, 0)
    self.lbl_ticket_mode = QLabel("LIVE")
    form.addWidget(self.lbl_ticket_mode, 0, 1)

    form.addWidget(QLabel("종목"), 1, 0)
    self.combo_ticket_symbol = QComboBox()
    self.combo_ticket_symbol.setEditable(True)
    for coin in str(Config.DEFAULT_COINS).split(","):
        coin = coin.strip()
        if coin:
            self.combo_ticket_symbol.addItem(coin)
    self.combo_ticket_symbol.setToolTip(Config.TOOLTIPS.get("order_ticket", ""))
    form.addWidget(self.combo_ticket_symbol, 1, 1)

    form.addWidget(QLabel("주문 형식"), 2, 0)
    self.combo_ticket_type = QComboBox()
    self.combo_ticket_type.addItems(list(ORDER_KINDS))
    self.combo_ticket_type.setToolTip(Config.TOOLTIPS.get("order_ticket", ""))
    form.addWidget(self.combo_ticket_type, 2, 1)

    self.lbl_ticket_price = QLabel("지정 가격")
    form.addWidget(self.lbl_ticket_price, 3, 0)
    self.spin_ticket_price = AmountSpinBox()
    self.spin_ticket_price.setSuffix(" 원")
    form.addWidget(self.spin_ticket_price, 3, 1)

    form.addWidget(QLabel("금액·수량"), 4, 0)
    self.spin_ticket_amount = AmountSpinBox()
    form.addWidget(self.spin_ticket_amount, 4, 1)
    link_labels(form)
    layout.addLayout(form)

    preset_row = QHBoxLayout()
    preset_row.setSpacing(tokens.SPACE_XXS)
    for pct in PRESET_PCTS:
        btn = QPushButton(f"{pct}%")
        btn.setProperty("ticket_pct", pct)
        btn.setMinimumWidth(0)
        btn.setToolTip(f"주문가능금액의 {pct}%를 매수 기준으로 채웁니다.")
        btn.clicked.connect(lambda _=False, p=pct: _apply_ticket_preset(self, p))
        preset_row.addWidget(btn, 1)
    layout.addLayout(preset_row)

    self.lbl_ticket_hint = QLabel()
    self.lbl_ticket_hint.setProperty("role", "secondary")
    self.lbl_ticket_hint.setWordWrap(True)
    layout.addWidget(self.lbl_ticket_hint)

    trade_row = QHBoxLayout()
    trade_row.setSpacing(tokens.SPACE_XS)
    self.btn_ticket_buy = QPushButton("매수")
    self.btn_ticket_buy.setProperty("tradeBuy", True)
    self.btn_ticket_buy.setMinimumHeight(tokens.CONTROL_HEIGHT_LG)
    self.btn_ticket_buy.clicked.connect(lambda: submit_ticket_order(self, "BUY"))
    self.btn_ticket_sell = QPushButton("매도")
    self.btn_ticket_sell.setProperty("tradeSell", True)
    self.btn_ticket_sell.setMinimumHeight(tokens.CONTROL_HEIGHT_LG)
    self.btn_ticket_sell.clicked.connect(lambda: submit_ticket_order(self, "SELL"))
    trade_row.addWidget(self.btn_ticket_buy, 1)
    trade_row.addWidget(self.btn_ticket_sell, 1)
    layout.addLayout(trade_row)

    self.lbl_ticket_status = QLabel("주문 대기 중")
    self.lbl_ticket_status.setWordWrap(True)
    layout.addWidget(self.lbl_ticket_status)

    self.chk_ticket_require_confirm = QCheckBox("주문 전 확인 (LIVE는 항상 확인)")
    self.chk_ticket_require_confirm.setChecked(bool(Config.DEFAULT_TICKET_REQUIRE_CONFIRM))
    self.chk_ticket_require_confirm.setToolTip(Config.TOOLTIPS.get("ticket_confirm", ""))
    layout.addWidget(self.chk_ticket_require_confirm)

    self.btn_ticket_dryrun = QPushButton("주문 검증")
    self.btn_ticket_dryrun.setToolTip("실제 체결 없이 거래소에서 주문 가능 여부만 확인합니다.")
    self.btn_ticket_dryrun.clicked.connect(lambda: ticket_dry_run(self))
    layout.addWidget(self.btn_ticket_dryrun)
    layout.addStretch(1)

    self.combo_ticket_type.currentTextChanged.connect(
        lambda _kind: refresh_ticket_inputs(self)
    )
    refresh_ticket_inputs(self)
    refresh_ticket_mode_badge(self)
    return group


def refresh_ticket_inputs(self) -> None:
    """Enable only the inputs and actions the selected order kind supports."""
    kind = str(self.combo_ticket_type.currentText())
    is_limit = kind == "지정가"
    self.lbl_ticket_price.setVisible(is_limit)
    self.spin_ticket_price.setVisible(is_limit)
    self.btn_ticket_buy.setEnabled(not is_limit)
    self.btn_ticket_sell.setEnabled(not is_limit)
    self.lbl_ticket_hint.setText(_KIND_HINTS.get(kind, ""))


def refresh_ticket_mode_badge(self) -> None:
    is_paper = bool(callable(getattr(self, "_is_paper_mode", None)) and self._is_paper_mode())
    label = getattr(self, "lbl_ticket_mode", None)
    if label is not None:
        label.setText("PAPER" if is_paper else "LIVE")
        label.setToolTip(
            "모의 체결만 발생합니다." if is_paper else "실제 계좌로 주문이 전송됩니다."
        )
        set_status_badge(label, "success" if is_paper else "error")


def sync_ticket_symbols(self, markets) -> None:
    """Offer the current watch coins in the ticket, keeping the selection."""
    combo = getattr(self, "combo_ticket_symbol", None)
    if combo is None or not markets:
        return
    current = combo.currentText()
    combo.clear()
    combo.addItems(list(markets))
    combo.setCurrentText(current or markets[0])


def _ticket_values(self):
    symbol = ""
    combo = getattr(self, "combo_ticket_symbol", None)
    if combo is not None and hasattr(combo, "currentText"):
        symbol = str(combo.currentText()).strip()
    kind = "시장가"
    type_combo = getattr(self, "combo_ticket_type", None)
    if type_combo is not None and hasattr(type_combo, "currentText"):
        kind = str(type_combo.currentText())
    price_spin = getattr(self, "spin_ticket_price", None)
    amount_spin = getattr(self, "spin_ticket_amount", None)
    price = float(price_spin.value()) if price_spin is not None else 0.0
    amount = float(amount_spin.value()) if amount_spin is not None else 0.0
    return symbol, kind, price, amount


def _apply_ticket_preset(self, pct: int) -> None:
    try:
        balance = float(getattr(self, "balance", 0.0) or 0.0)
        spin = getattr(self, "spin_ticket_amount", None)
        if spin is None:
            return
        _, kind, price, _ = _ticket_values(self)
        base = balance * float(pct) / 100.0
        if kind != "지정가":
            spin.setValue(max(0.0, base))
        else:
            qty = (base / price) if price > 0 else 0.0
            spin.setValue(max(0.0, qty))
    except Exception:
        return


def _needs_confirm(self) -> bool:
    is_paper = bool(callable(getattr(self, "_is_paper_mode", None)) and self._is_paper_mode())
    if not is_paper:
        return True
    chk = getattr(self, "chk_ticket_require_confirm", None)
    if chk is not None and hasattr(chk, "isChecked"):
        return bool(chk.isChecked())
    return bool(Config.DEFAULT_TICKET_REQUIRE_CONFIRM)


def ticket_dry_run(self) -> bool:
    symbol, kind, price, amount = _ticket_values(self)
    status = getattr(self, "lbl_ticket_status", None)
    if not symbol:
        if status is not None:
            status.setText("종목을 입력하세요.")
        return False
    upbit = getattr(self, "upbit", None)
    test_fn = getattr(upbit, "test_order", None)
    if not callable(test_fn):
        if status is not None:
            status.setText("API에 접속한 뒤 주문을 검증할 수 있습니다.")
        return False
    outcomes: list = []
    for side in ("bid", "ask"):
        ord_type, volume, order_price = _to_test_payload(kind, price, amount, side=side)
        extra = {"time_in_force": "ioc"} if ord_type == "best" else {}
        try:
            res = test_fn(
                market=symbol,
                side=side,
                volume=volume,
                price=order_price,
                ord_type=ord_type,
                **extra,
            )
            ok = isinstance(res, dict) and bool(res.get("uuid") or res.get("market"))
        except Exception as exc:
            ok, res = False, str(exc)
        outcomes.append((side, ok, res))
    all_ok = all(ok for _, ok, _ in outcomes)
    if status is not None:
        summary = ", ".join(
            f"{'매수' if side == 'bid' else '매도'} {'가능' if ok else '불가'}"
            for side, ok, _ in outcomes
        )
        status.setText(f"검증 결과: {summary}")
    return all_ok


def _to_test_payload(kind: str, price: float, amount: float, side: str = "bid"):
    if kind == "지정가":
        return "limit", (amount if amount > 0 else None), (price if price > 0 else None)
    if kind == "최유리":
        # Best orders take the KRW total for bids and the volume for asks.
        total = amount if amount > 0 else None
        return ("best", total, None) if side == "ask" else ("best", None, total)
    if side == "ask":
        return "market", (amount if amount > 0 else None), None
    return "price", None, (amount if amount > 0 else None)


def _confirm_message(symbol: str, side: str, kind: str, amount: float, paper: bool) -> str:
    """Spell out what will be sent, with the unit the exchange will apply."""
    if side == "BUY":
        size = f"주문 금액: {format_quantity(amount)} 원"
    else:
        size = f"주문 수량: {format_quantity(amount)} {symbol.split('-')[-1]}"
    mode = "PAPER (모의 체결)" if paper else "LIVE (실제 계좌)"
    return f"거래 모드: {mode}\n종목: {symbol}\n주문: {kind} {SIDE_LABELS[side]}\n{size}"


def _ticket_ref_price(self, symbol: str) -> float:
    """매도 추정가용 현재가: universe → _resolve_market_price 순으로 조회."""
    universe = getattr(self, "universe", None)
    if isinstance(universe, dict):
        info = universe.get(symbol)
        if isinstance(info, dict):
            try:
                current = float(info.get("current", 0.0) or 0.0)
            except (TypeError, ValueError):
                current = 0.0
            if current > 0:
                return current
    resolver = getattr(self, "_resolve_market_price", None)
    if callable(resolver):
        try:
            resolved: Any = resolver(symbol)
            return max(0.0, float(resolved or 0.0))
        except Exception:
            return 0.0
    return 0.0


def _validate_ticket_order_request(self, symbol: str, side: str, amount: float, status) -> bool:
    """티켓/행 퀵버튼 공통 orders/chance 사전검증(ISSUE-001).

    매수는 ``notional_krw=amount``, 매도는 ``qty=amount, ref_price=현재가``로
    자동매매와 같은 validator를 호출한다. paper 모드·validator 미보유 호스트는
    기존처럼 통과시킨다.
    """
    validator = getattr(self, "_validate_live_order_request", None)
    if not callable(validator):
        return True
    try:
        if str(side or "").upper() == "BUY":
            validated: Any = validator(symbol, "BUY", notional_krw=float(amount or 0.0))
        else:
            ref_price = _ticket_ref_price(self, symbol)
            validated = validator(symbol, "SELL", qty=float(amount or 0.0), ref_price=ref_price)
        ok, err, _chance = validated
    except Exception as exc:
        if status is not None:
            status.setText(f"주문 검증 실패: {exc}")
        return False
    if not ok:
        if status is not None:
            status.setText(f"주문 검증 실패: {err}")
        log = getattr(self, "log", None)
        if callable(log):
            try:
                log(f"[WARN] 티켓 주문 사전검증 실패: {err}")
            except Exception:
                pass
        return False
    return True


def _confirm_order(self, symbol: str, side: str, kind: str, amount: float) -> bool:
    is_paper = bool(callable(getattr(self, "_is_paper_mode", None)) and self._is_paper_mode())
    box = QMessageBox(self) if hasattr(self, "mapToGlobal") else QMessageBox()
    box.setWindowTitle("주문 확인")
    box.setText(_confirm_message(symbol, side, kind, amount, is_paper))
    box.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(QMessageBox.StandardButton.Cancel)
    ok_button = box.button(QMessageBox.StandardButton.Ok)
    cancel_button = box.button(QMessageBox.StandardButton.Cancel)
    if ok_button is not None and cancel_button is not None:
        ok_button.setText(f"{SIDE_LABELS[side]} 주문")
        cancel_button.setText("취소")
    return box.exec() == QMessageBox.StandardButton.Ok


def submit_ticket_order(self, side: str) -> bool:
    symbol, kind, price, amount = _ticket_values(self)
    status = getattr(self, "lbl_ticket_status", None)
    if not symbol:
        if status is not None:
            status.setText("종목을 입력하세요.")
        return False
    if amount <= 0:
        if status is not None:
            status.setText("금액 또는 수량을 입력하세요.")
        return False
    if kind == "지정가":
        if price <= 0:
            if status is not None:
                status.setText("지정가 주문에는 가격을 입력하세요.")
            return False
        if status is not None:
            status.setText("지정가 티켓 주문은 미지원입니다. 시장가/최유리를 이용하세요.")
        return False
    if not _validate_ticket_order_request(self, symbol, side, amount, status):
        return False
    if _needs_confirm(self) and not _confirm_order(self, symbol, side, kind, amount):
        if status is not None:
            status.setText("주문을 취소했습니다.")
        return False
    try:
        if side == "BUY":
            best_buy: Any = getattr(self, "_place_best_buy_order", None)
            if kind == "최유리" and callable(best_buy):
                placed: Any = best_buy(symbol, amount, source="order_ticket")
                ok, res, msg = placed
            else:
                ok, res, msg = self._place_buy_order(symbol, amount, source="order_ticket")
        else:
            best_sell: Any = getattr(self, "_place_best_sell_order", None)
            if kind == "최유리" and callable(best_sell):
                placed: Any = best_sell(symbol, amount, source="order_ticket")
                ok, res, msg = placed
            else:
                ok, res, msg = self._place_sell_order(symbol, amount, source="order_ticket")
    except AttributeError:
        if status is not None:
            status.setText("주문 컨트롤러가 연결되지 않았습니다.")
        return False
    except Exception as exc:
        if status is not None:
            status.setText(f"주문 실패: {exc}")
        return False
    if status is not None:
        status.setText("주문을 접수했습니다." if ok else f"주문 실패: {msg or res}")
    refresh_ticket_mode_badge(self)
    return bool(ok)
