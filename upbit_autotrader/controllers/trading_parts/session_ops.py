from __future__ import annotations

from typing import Any, cast

from upbit_autotrader.ui.formatting import format_price

# Runtime bindings injected by trading_controller facade
Config = cast(Any, None)
QMessageBox = cast(Any, None)
QTableWidgetItem = cast(Any, None)
# 정상 경로는 bind_runtime 주입이며, 단독 import 상태에서는 None이다.
pyupbit = cast(Any, None)
time = cast(Any, None)


def bind_runtime(**kwargs):
    globals().update(kwargs)


def _mark_status(self, kind: str) -> None:
    try:
        from upbit_autotrader.ui.components.status_badge import set_status_badge
        set_status_badge(self.status_trading, kind)
    except Exception:
        pass


def _refresh_table_state(self) -> None:
    refresh = getattr(self, "refresh_table_empty_state", None)
    if callable(refresh):
        try:
            refresh()
        except Exception:
            pass



def start_trading(self):
    """매매 시작"""
    allow_paper_no_login = self._is_paper_mode() and self._allow_paper_without_login()
    if (not self.upbit or not self.is_connected) and not allow_paper_no_login:
        QMessageBox.warning(self, "경고", "먼저 업비트 API에 연결해주세요.")
        return

    coins_text = self.input_coins.text().replace(" ", "")
    coins = [c for c in coins_text.split(',') if c]
    invalid_coins = [c for c in coins if not c.startswith("KRW-")]
    if invalid_coins:
        QMessageBox.warning(
            self,
            "경고",
            f"잘못된 코인 코드: {', '.join(invalid_coins)}\n코인 코드는 'KRW-' 형식이어야 합니다.",
        )
        return

    account_holdings = []
    if self._enable_account_wide_sync():
        account_holdings = self._fetch_account_holdings()
    holding_tickers = [
        str(h.get("ticker") or "").strip()
        for h in account_holdings
        if str(h.get("ticker") or "").strip().startswith("KRW-")
    ]
    target_universe = list(dict.fromkeys(coins + holding_tickers))
    if not target_universe:
        QMessageBox.warning(self, "경고", "감시할 코인을 입력하거나 계좌 보유 종목이 있어야 합니다.")
        return

    self.universe = {}
    self.table.setRowCount(0)
    self.is_running = False
    self.daily_loss_triggered = False
    self._ensure_order_stability_state()
    self._price_feed_recovery_attempted = False
    self._last_price_update_ts = time.time()
    self._risk_snapshot_cache = {"ts": 0.0, "value": None}
    self._seed_paper_balance_once()
    if self._is_paper_mode():
        self.get_balance()
        if float(getattr(self, "balance", 0.0) or 0.0) <= 0:
            QMessageBox.warning(self, "경고", "페이퍼 잔고가 0원입니다. 초기 시드를 확인해주세요.")
            self.is_running = False
            return
        # ISSUE-006: 페이퍼 체결은 즉시·전량 체결이며 부분체결·대기 상태가
        # 재현되지 않는다. 실전 편차를 줄이려고 시작 시점에 한 번 고지한다.
        if hasattr(self, "log"):
            try:
                self.log("[PAPER] 모의체결은 즉시·전량 체결입니다. 부분체결/미체결 대기는 실전과 다를 수 있습니다.")
            except Exception:
                pass
        if float(getattr(self, "initial_balance", 0.0) or 0.0) <= 0:
            self.initial_balance = float(self.balance)
    if not self._is_paper_mode() and not bool(getattr(self, "persist_reconciliation_state", False)):
        self.log("[WARN] 실거래 주문 복구 상태 저장이 OFF입니다. 재시작 시 pending 복구가 제한될 수 있습니다.")
        ops_alert = getattr(self, "_ops_alert", None)
        if callable(ops_alert):
            ops_alert(
                level="warning",
                message="실거래 주문 복구 상태 저장이 OFF입니다.",
                key="reconciliation_persistence_off",
                cooldown=60,
            )
    equity_info = self._calculate_current_equity() if hasattr(self, "_calculate_current_equity") else {}
    if float(getattr(self, "daily_start_equity_krw", 0.0) or 0.0) <= 0:
        self.daily_start_equity_krw = float(equity_info.get("equity_krw", getattr(self, "balance", 0.0)) or 0.0)
    self.is_running = True
    self._next_trading_session()
    self._reconcile_pending_orders(force=False)
    # ISSUE-004: 시작 시 거래소 미체결 전수 재조회로 복구 저장 OFF·비정상 종료
    # 이후 잔존 주문을 수동검토 큐에 다시 올린다. 페이퍼 모드는 제외한다.
    if not self._is_paper_mode():
        try:
            auto_recover = self._auto_recover_open_orders_enabled()
        except Exception:
            auto_recover = True
        if auto_recover:
            try:
                recovered = self._recover_exchange_open_orders()
                if recovered and hasattr(self, "log"):
                    self.log(f"🔎 시작 시 거래소 미체결 {recovered}건을 복구했습니다.")
            except Exception as e:
                if hasattr(self, "logger"):
                    self.logger.warning(f"시작 시 미체결 복구 실패: {e}")
    self._ensure_indicator_cache_state()
    self._indicator_cache.clear()
    
    self.btn_start.setEnabled(False)
    self.btn_stop.setEnabled(True)
    self.status_trading.setText("● 분석 중")
    _mark_status(self, "info")
    
    candle_interval = Config.CANDLE_INTERVALS[self.combo_candle.currentText()]
    holdings_map = self._build_holdings_map(account_holdings)
    self.table.setUpdatesEnabled(False)
    try:
        # ISSUE-011: 종목별 네트워크 조회는 작업 스레드에서, 행 생성은 시그널
        # 경유 UI 스레드에서 처리한다. Qt 이벤트 루프가 없으면 동기 방식으로 돈다.
        _run_universe_init(self, target_universe, holdings_map, candle_interval)
    finally:
        self.table.setUpdatesEnabled(True)
        _refresh_table_state(self)

    if self.universe and self._enable_account_wide_sync():
        self._sync_account_holdings_to_universe(account_holdings=account_holdings, include_external=True)
    if self.universe:
        # 가격 모니터링 시작
        if hasattr(self, "_restart_price_thread"):
            self._restart_price_thread(list(self.universe.keys()))
        else:
            self.price_thread.set_coins(list(self.universe.keys()))
            if not self.price_thread.isRunning():
                self.price_thread.start()
        if hasattr(self, "_restart_market_regime_thread"):
            self._restart_market_regime_thread()
        
        self.status_trading.setText("● 매매 중")
        _mark_status(self, "success")
        self.status_realtime.setText(f"실시간 시세: {len(self.universe)}종목 감시")
        
        self.log(f"🚀 자동매매 시작 (총 {len(self.universe)} 코인)")
        self.logger.info(f"매매 시작: {len(self.universe)} 코인")
    else:
        self.stop_trading()
        QMessageBox.warning(self, "경고", "유효한 코인이 없습니다.")


def _apply_universe_coin_entry(self, payload, candle_interval):
    """ISSUE-011: 워커가 수집한 1건 페이로드를 테이블 행으로 반영한다.

    워커(비동기)와 동기 폴백이 공유하는 유일한 UI 반영 경로다. 시그널 슬롯으로
    호출되므로 항상 UI 스레드에서 돈다.
    """
    ticker = str((payload or {}).get("ticker") or "")
    if not ticker or ticker in getattr(self, "universe", {}):
        return False
    target_price = (payload or {}).get("target")
    ma5 = (payload or {}).get("ma5")
    holding_qty = float((payload or {}).get("holding_qty", 0.0) or 0.0)
    buy_price = float((payload or {}).get("buy_price", 0.0) or 0.0)
    current_price = float((payload or {}).get("current_price", 0.0) or 0.0)
    if target_price is None or ma5 is None:
        _apply_universe_coin_failure(self, ticker, "데이터 조회 실패")
        return False

    fallback_value = float((payload or {}).get("value", 0.0) or 0.0)
    invest_amt = float(holding_qty * buy_price) if buy_price > 0 else fallback_value
    state = "보유중" if holding_qty > 0 else "감시중"

    self.universe[ticker] = {
        'name': ticker,
        'state': state,
        'row': len(self.universe),
        'target': target_price,
        'ma5': ma5,
        'current': current_price or 0.0,
        'qty': holding_qty,
        'buy_price': buy_price,
        'invest_amt': invest_amt,
        'high_since_buy': max(float(current_price or 0.0), buy_price) if holding_qty > 0 else 0.0,
        'max_profit_rate': 0.0
    }

    row = self.universe[ticker]['row']
    self.table.insertRow(row)
    self.table.setItem(row, 0, QTableWidgetItem(ticker))
    self.table.setItem(row, 1, QTableWidgetItem(format_price(current_price)))
    self.table.setItem(row, 2, QTableWidgetItem(format_price(target_price)))
    self.table.setItem(row, 3, QTableWidgetItem(format_price(ma5)))
    self.table.setItem(row, 5, QTableWidgetItem(f"{holding_qty:.8f}" if holding_qty > 0 else "-"))
    self.table.setItem(row, 6, QTableWidgetItem(format_price(buy_price)))
    self.table.setItem(row, 7, QTableWidgetItem("-"))
    self.table.setItem(row, 8, QTableWidgetItem("-"))
    self.table.setItem(row, 9, QTableWidgetItem(f"{invest_amt:,.0f}" if invest_amt > 0 else "-"))
    if holding_qty > 0:
        self.set_table_item(row, 4, "보유중", "#00b4d8")
    else:
        self.set_table_item(row, 4, "감시중", "#00b894")
    self.universe[ticker]['ui_items'] = {
        'price': self.table.item(row, 1),
        'state': self.table.item(row, 4),
        'qty': self.table.item(row, 5),
        'buy_price': self.table.item(row, 6),
        'profit': self.table.item(row, 7),
        'max_profit': self.table.item(row, 8),
        'invest': self.table.item(row, 9),
    }
    attach_buttons = getattr(self, '_attach_row_trade_buttons', None)
    if callable(attach_buttons):
        try:
            attach_buttons(row, ticker)
        except Exception as e:
            self.log(f'[WARN] {ticker} 행 버튼 생성 실패: {e}')

    if holding_qty > 0 and getattr(self, "strategy", None):
        self.strategy.set_holding_start(ticker)
        self.strategy.clear_partial_profit(ticker)

    self.log(f"[{ticker}] 목표가:{format_price(target_price)}, MA5:{format_price(ma5)}")
    return True


def _apply_universe_coin_failure(self, ticker, reason):
    """초기화 조회 실패 1건을 로그로 남긴다 (UI 스레드 슬롯)."""
    self.log(f"[WARN] {ticker} 데이터 조회 실패")


def _qt_event_loop_available():
    try:
        from PySide6.QtCore import QCoreApplication
    except Exception:
        return False
    return QCoreApplication.instance() is not None


def _run_universe_init(self, target_universe, holdings_map, candle_interval):
    """ISSUE-011: 초기화 네트워크 조회 진입점.

    기본값은 동기(기존 동작)라서 기존 호출·테스트가 그대로 돈다. 실앱은
    ``_universe_init_async``를 True로 두어 워커 스레드에서 조회하고, 행 생성은
    시그널 경유 UI 스레드에서 처리한다. 워커 실패 시에는 동기 방식으로
    이어받아 종목이 빠지지 않게 한다.
    """
    coins = list(target_universe or [])
    if not bool(getattr(self, "_universe_init_async", False)):
        _run_universe_init_sync(self, coins, holdings_map, candle_interval)
        return
    if not _qt_event_loop_available():
        _run_universe_init_sync(self, coins, holdings_map, candle_interval)
        return
    timeout_ms = max(30000, 10000 * len(coins))
    try:
        _run_universe_init_async(self, coins, holdings_map, candle_interval, timeout_ms)
    except Exception as e:
        if hasattr(self, "log"):
            try:
                self.log(f"[WARN] 초기화 워커 실패, 동기 방식으로 전환합니다: {e}")
            except Exception:
                pass
        _run_universe_init_sync(self, coins, holdings_map, candle_interval)


def _run_universe_init_sync(self, coins, holdings_map, candle_interval):
    """기존 동작 그대로: UI 스레드에서 순차 조회 후 즉시 행 반영."""
    strategy = getattr(self, "strategy", None)
    for coin in list(coins or []):
        if coin in getattr(self, "universe", {}):
            continue
        try:
            # 목표가 및 MA 계산
            if strategy:
                target_price = strategy.calculate_target_price(coin, candle_interval)
            else:
                target_price = self.calculate_target_price(coin, candle_interval)
            ma5 = self.calculate_ma(coin, candle_interval, 5)
            holding = dict((holdings_map or {}).get(coin, {}) or {})
            holding_qty = float(holding.get("qty", 0.0) or 0.0)
            current_price = float(holding.get("current_price", 0.0) or 0.0)
            if current_price <= 0:
                fetched = pyupbit.get_current_price(coin) if pyupbit is not None else 0.0
                if isinstance(fetched, dict):
                    fetched = fetched.get(coin)
                try:
                    current_price = float(fetched or 0.0)
                except (TypeError, ValueError):
                    current_price = 0.0
            if target_price is None or ma5 is None:
                if holding_qty > 0:
                    target_price = float(target_price or 0.0)
                    ma5 = float(ma5 or 0.0)
                else:
                    _apply_universe_coin_failure(self, coin, "데이터 조회 실패")
                    continue
            _apply_universe_coin_entry(
                self,
                {
                    "ticker": coin,
                    "target": target_price,
                    "ma5": ma5,
                    "current_price": current_price,
                    "holding_qty": holding_qty,
                    "buy_price": float(holding.get("buy_price", 0.0) or 0.0),
                    "value": float(holding.get("value", 0.0) or 0.0),
                },
                candle_interval,
            )
        except Exception as e:
            self.log(f"[ERROR] {coin} 초기화 실패: {e}")
            self.logger.error(f"{coin} 초기화 실패: {e}")


def _run_universe_init_async(self, coins, holdings_map, candle_interval, timeout_ms):
    """워커 스레드에서 조회하고 행 반영은 시그널 슬롯으로 처리한다."""
    from PySide6.QtCore import QEventLoop, QTimer

    from upbit_autotrader.runtime.universe_init_thread import UniverseInitThread

    coins = list(coins or [])
    holdings = {str(k): dict(v or {}) for k, v in dict(holdings_map or {}).items()}
    strategy = getattr(self, "strategy", None)
    if strategy is not None and hasattr(strategy, "calculate_target_price"):
        target_fn = strategy.calculate_target_price
    else:
        target_fn = _make_offthread_target_price_fn(self)
    ma_fn = _make_offthread_ma_fn(self)

    def _price_fn(coin):
        try:
            return pyupbit.get_current_price(coin) if pyupbit is not None else 0.0
        except Exception:
            return 0.0

    thread = UniverseInitThread(
        coins, holdings, candle_interval, target_fn, ma_fn, _price_fn
    )
    self._universe_init_thread = thread
    applied = set()
    failed = set()
    finished = {"done": False, "timed_out": False}

    def _on_ready(payload):
        ticker = str((payload or {}).get("ticker") or "")
        try:
            if _apply_universe_coin_entry(self, payload, candle_interval):
                applied.add(ticker)
        except Exception as e:
            failed.add(ticker)
            if hasattr(self, "log"):
                try:
                    self.log(f"[ERROR] {ticker} 초기화 실패: {e}")
                except Exception:
                    pass

    def _on_failed(ticker, reason):
        failed.add(str(ticker))
        try:
            _apply_universe_coin_failure(self, ticker, reason)
        except Exception:
            pass

    loop = QEventLoop()

    def _on_progress(done, total):
        widget = getattr(self, "status_realtime", None)
        if widget is not None and hasattr(widget, "setText"):
            try:
                widget.setText(f"초기화 중: {done}/{total}종목")
            except Exception:
                pass

    thread.coin_ready.connect(_on_ready)
    thread.coin_failed.connect(_on_failed)
    thread.progress.connect(_on_progress)
    thread.init_finished.connect(loop.quit)

    timer = QTimer()
    timer.setSingleShot(True)

    def _on_timeout():
        finished["timed_out"] = True
        loop.quit()

    timer.timeout.connect(_on_timeout)
    timer.start(max(1000, int(timeout_ms or 30000)))
    thread.start()
    loop.exec()
    timer.stop()
    try:
        if finished["timed_out"]:
            try:
                thread.request_stop()
            except Exception:
                pass
            thread.wait(3000)
            if hasattr(self, "log"):
                try:
                    self.log("[WARN] 초기화 워커 타임아웃, 남은 종목은 동기 방식으로 이어받습니다.")
                except Exception:
                    pass
            remaining = [c for c in coins if c not in applied and c not in failed]
            _run_universe_init_sync(self, remaining, holdings_map, candle_interval)
        else:
            thread.wait(2000)
    finally:
        self._universe_init_thread = None


def _make_offthread_target_price_fn(self):
    """위젯을 읽지 않는 목표가 조회 콜러블을 만든다 (워커 스레드용)."""
    import types

    from upbit_autotrader.controllers.trading_parts.indicator_parts import (
        compute_ops,
    )

    try:
        k_value = float(self.spin_k.value())
    except Exception:
        k_value = float(getattr(Config, "DEFAULT_K_VALUE", 0.4) or 0.4)
    upbit_inst = getattr(self, "upbit", None)
    logger = getattr(self, "logger", None)

    class _SpinSnapshot:
        def __init__(self, value):
            self._value = float(value)

        def value(self):
            return self._value

    shim = types.SimpleNamespace(
        spin_k=_SpinSnapshot(k_value),
        upbit=upbit_inst,
        logger=logger if logger is not None else _make_null_logger(),
    )
    return lambda ticker, interval: compute_ops.calculate_target_price(
        shim, ticker, interval
    )


def _make_offthread_ma_fn(self):
    """위젯을 읽지 않는 MA 조회 콜러블을 만든다 (워커 스레드용)."""
    import types

    from upbit_autotrader.controllers.trading_parts.indicator_parts import (
        compute_ops,
    )

    upbit_inst = getattr(self, "upbit", None)
    logger = getattr(self, "logger", None)
    shim = types.SimpleNamespace(
        upbit=upbit_inst,
        logger=logger if logger is not None else _make_null_logger(),
    )
    return lambda ticker, interval: compute_ops.calculate_ma(shim, ticker, interval, 5)


def _make_null_logger():
    class _NullLogger:
        def debug(self, *args, **kwargs):
            return None

        def info(self, *args, **kwargs):
            return None

        def warning(self, *args, **kwargs):
            return None

        def error(self, *args, **kwargs):
            return None

    return _NullLogger()


def stop_trading(self):
    """매매 중지"""
    self.is_running = False
    if hasattr(self, "_stop_market_regime_thread"):
        self._stop_market_regime_thread()
    self.price_thread.stop()
    self.price_thread.wait(2000)
    self._reconcile_pending_orders(force=True)
    
    if hasattr(self, "refresh_trade_action_buttons"):
        self.refresh_trade_action_buttons()
    self.btn_stop.setEnabled(False)
    self.status_trading.setText("● 중지됨")
    _mark_status(self, "error")
    self.status_realtime.setText("실시간 시세: 비활성")
    
    self.log("⏹️ 매매가 중지되었습니다")
    self.logger.info("매매 중지")
