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
        for coin in target_universe:
            try:
                # 목표가 및 MA 계산
                if self.strategy:
                    target_price = self.strategy.calculate_target_price(coin, candle_interval)
                else:
                    target_price = self.calculate_target_price(coin, candle_interval)
                ma5 = self.calculate_ma(coin, candle_interval, 5)
                holding = holdings_map.get(coin, {})
                holding_qty = float(holding.get("qty", 0.0) or 0.0)
                current_price = float(holding.get("current_price", 0.0) or 0.0)
                if current_price <= 0:
                    current_price = pyupbit.get_current_price(coin) if pyupbit is not None else 0.0

                if target_price is None or ma5 is None:
                    if holding_qty > 0:
                        target_price = float(target_price or 0.0)
                        ma5 = float(ma5 or 0.0)
                    else:
                        self.log(f"[WARN] {coin} 데이터 조회 실패")
                        continue

                buy_price = float(holding.get("buy_price", 0.0) or 0.0)
                invest_amt = float(holding_qty * buy_price) if buy_price > 0 else float(holding.get("value", 0.0) or 0.0)
                state = "보유중" if holding_qty > 0 else "감시중"

                if target_price is None or ma5 is None:
                    self.log(f"[WARN] {coin} 데이터 조회 실패")
                    continue

                self.universe[coin] = {
                    'name': coin,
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

                row = self.universe[coin]['row']
                self.table.insertRow(row)
                self.table.setItem(row, 0, QTableWidgetItem(coin))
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
                self.universe[coin]['ui_items'] = {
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
                        attach_buttons(row, coin)
                    except Exception as e:
                        self.log(f'[WARN] {coin} 행 버튼 생성 실패: {e}')

                if holding_qty > 0 and self.strategy:
                    self.strategy.set_holding_start(coin)
                    self.strategy.clear_partial_profit(coin)

                self.log(f"[{coin}] 목표가:{format_price(target_price)}, MA5:{format_price(ma5)}")

            except Exception as e:
                self.log(f"[ERROR] {coin} 초기화 실패: {e}")
                self.logger.error(f"{coin} 초기화 실패: {e}")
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
