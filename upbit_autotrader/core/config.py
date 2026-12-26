"""
Upbit Pro Algo-Trader - configuration constants.
"""


class Config:
    """Application-wide constants."""

    # ---------------------------------------------------------------------
    # Core defaults
    # ---------------------------------------------------------------------
    DEFAULT_COINS = "KRW-BTC,KRW-ETH,KRW-XRP"
    DEFAULT_CANDLE = "4시간"

    CANDLE_INTERVALS = {
        "1분": "minute1",
        "5분": "minute5",
        "15분": "minute15",
        "30분": "minute30",
        "1시간": "minute60",
        "4시간": "minute240",
        "일봉": "day",
    }

    DEFAULT_BETTING_RATIO = 10.0
    DEFAULT_K_VALUE = 0.4
    DEFAULT_TS_START = 5.0
    DEFAULT_TS_STOP = 2.0
    DEFAULT_LOSS_CUT = 3.0

    # Indicator/filter defaults
    DEFAULT_RSI_PERIOD = 14
    DEFAULT_RSI_UPPER = 70
    DEFAULT_USE_RSI = True

    DEFAULT_MACD_FAST = 12
    DEFAULT_MACD_SLOW = 26
    DEFAULT_MACD_SIGNAL = 9
    DEFAULT_USE_MACD = True

    DEFAULT_BB_PERIOD = 20
    DEFAULT_BB_STD = 2.0
    DEFAULT_USE_BB = False

    DEFAULT_ATR_PERIOD = 14
    DEFAULT_ATR_MULTIPLIER = 2.0
    DEFAULT_USE_ATR = False

    DEFAULT_VOLUME_MULTIPLIER = 1.5
    DEFAULT_VOLUME_PERIOD = 20
    DEFAULT_USE_VOLUME = True

    # Risk defaults
    DEFAULT_MAX_DAILY_LOSS = 5.0
    DEFAULT_MAX_HOLDINGS = 5
    DEFAULT_USE_RISK_MGMT = True

    # Partial take-profit
    PARTIAL_TAKE_PROFIT = [
        {"rate": 3.0, "sell_ratio": 30},
        {"rate": 5.0, "sell_ratio": 30},
        {"rate": 8.0, "sell_ratio": 20},
    ]
    DEFAULT_PARTIAL_PROFIT_1 = 5.0
    DEFAULT_PARTIAL_RATIO_1 = 50.0
    DEFAULT_PARTIAL_PROFIT_2 = 10.0
    DEFAULT_USE_PARTIAL = False
    DEFAULT_USE_PARTIAL_PROFIT = False

    # Entry scoring
    ENTRY_SCORE_THRESHOLD = 60
    USE_ENTRY_SCORING = False
    ENTRY_WEIGHTS = {
        "target_break": 20,
        "ma_filter": 15,
        "rsi_optimal": 20,
        "macd_golden": 20,
        "volume_confirm": 15,
        "bb_position": 10,
    }

    # ---------------------------------------------------------------------
    # Strategy engine (v3.2+)
    # ---------------------------------------------------------------------
    DEFAULT_USE_STRATEGY_ENGINE = False
    DEFAULT_STRATEGY_MODE = "single"  # single | ensemble
    DEFAULT_SINGLE_STRATEGY = "volatility_breakout"
    DEFAULT_ENGINE_GATE_POLICY = "strategy_aware"  # legacy_first | engine_only | strategy_aware
    ENGINE_GATE_POLICIES = ("legacy_first", "engine_only", "strategy_aware")
    DEFAULT_ENSEMBLE_THRESHOLD = 60
    DEFAULT_ACTIVE_STRATEGIES = [
        "volatility_breakout",
        "donchian_breakout",
        "ema_cross_trend",
        "time_series_momentum",
        "rsi_reversion",
        "bollinger_reversion",
        "zscore_reversion",
    ]
    DEFAULT_STRATEGY_WEIGHTS = {
        "volatility_breakout": 1.0,
        "donchian_breakout": 1.0,
        "ema_cross_trend": 1.0,
        "time_series_momentum": 1.0,
        "rsi_reversion": 1.0,
        "bollinger_reversion": 1.0,
        "zscore_reversion": 1.0,
    }
    DEFAULT_USE_VOLATILITY_TARGETING = True
    DEFAULT_TARGET_VOL_PCT = 2.0
    DEFAULT_USE_REGIME_FILTER = True
    DEFAULT_REGIME_MIN_ADX = 18.0
    DEFAULT_USE_DRAWDOWN_GUARD = True
    DEFAULT_DRAWDOWN_GUARD_PCT = 5.0
    DEFAULT_MAX_CONSECUTIVE_LOSSES = 3
    DEFAULT_EXIT_RSI_THRESHOLD = 55.0
    DEFAULT_EXIT_ZSCORE_THRESHOLD = -0.3

    # Risk/reconciliation extensions
    DEFAULT_ENABLE_ACCOUNT_WIDE_SYNC = True
    DEFAULT_RISK_INCLUDE_UNREALIZED = True
    DEFAULT_RISK_INCLUDE_EXTERNAL_HOLDINGS = True
    DEFAULT_PRICE_FEED_STALE_SEC = 15
    DEFAULT_MANUAL_REVIEW_ON_TIMEOUT = True

    # ---------------------------------------------------------------------
    # Extended risk sizing / execution / meta (v3.3)
    # ---------------------------------------------------------------------
    DEFAULT_USE_RISK_BUDGET_SIZING = False
    DEFAULT_RISK_BUDGET_PCT = 0.5
    DEFAULT_ATR_STOP_MULT = 2.0
    DEFAULT_MIN_STOP_PCT = 0.3
    DEFAULT_MAX_BETTING_PCT = 15.0

    DEFAULT_USE_KELLY_ADJUSTMENT = False
    DEFAULT_KELLY_SCALE = 0.25

    DEFAULT_DRAWDOWN_STATE_ENABLED = False
    DEFAULT_DD_CAUTION_PCT = 3.0
    DEFAULT_DD_DEFENSE_PCT = 5.0
    DEFAULT_DD_HALT_PCT = 8.0

    DEFAULT_PORTFOLIO_CORR_WINDOW = 60
    DEFAULT_MAX_CORRELATION_EXPOSURE_PCT = 100.0

    DEFAULT_USE_EXECUTION_MODEL = False
    DEFAULT_EXECUTION_MODE = "single_market"  # single_market | twap_market
    DEFAULT_EXPECTED_SLIPPAGE_GUARD_BPS = 30.0
    DEFAULT_TWAP_SLICES = 3
    DEFAULT_TWAP_INTERVAL_SEC = 8

    DEFAULT_USE_META_SIGNAL = False
    DEFAULT_META_MIN_EXPECTANCY = 0.0
    DEFAULT_META_SCORE_THRESHOLD = 60.0
    DEFAULT_WEIGHT_REBALANCE_DAILY = True
    DEFAULT_WEIGHT_MIN = 0.5
    DEFAULT_WEIGHT_MAX = 1.5

    DEFAULT_USE_MARKET_REGIME_FILTER = False
    DEFAULT_USE_MARKET_REGIME_RISK_SCALING = False
    DEFAULT_MARKET_REGIME_MIN_SCORE = 55.0
    DEFAULT_MARKET_REGIME_REFRESH_SEC = 60
    DEFAULT_MARKET_REGIME_TOP_N = 20
    DEFAULT_MARKET_REGIME_USE_FEAR_GREED = True
    DEFAULT_MARKET_REGIME_USE_ETF_FLOW = False
    DEFAULT_FAIL_CLOSED_ON_STALE_MARKET_REGIME = False
    DEFAULT_FAIL_CLOSED_STALE_COMPONENTS = "local_breadth,btc_trend_vol"

    DEFAULT_ENABLE_DISCORD_ALERTS = False
    DEFAULT_DISCORD_WEBHOOK = ""
    DEFAULT_PERSIST_RECONCILIATION_STATE = True

    # ---------------------------------------------------------------------
    # Paper trading
    # ---------------------------------------------------------------------
    DEFAULT_PAPER_TRADING = False
    DEFAULT_PAPER_ALLOW_WITHOUT_LOGIN = True
    DEFAULT_PAPER_SEED_KRW = 10_000_000
    DEFAULT_PAPER_FEE_BPS = 5.0
    DEFAULT_PAPER_SLIPPAGE_BPS = 5.0

    # ---------------------------------------------------------------------
    # Advanced strategy settings (legacy v3.0)
    # ---------------------------------------------------------------------
    DEFAULT_COOLDOWN_MINUTES = 30
    DEFAULT_USE_COOLDOWN = False

    DEFAULT_MAX_HOLDING_HOURS = 24
    DEFAULT_USE_TIME_EXIT = False

    DEFAULT_USE_DYNAMIC_POSITION = False
    DYNAMIC_POSITION_LOSS_THRESHOLD = 3
    DYNAMIC_POSITION_WIN_THRESHOLD = 3
    DYNAMIC_POSITION_LOSS_RATIO = 0.5
    DYNAMIC_POSITION_WIN_RATIO = 1.5
    DYNAMIC_POSITION_MAX_RATIO = 20.0

    DEFAULT_BREAKOUT_CONFIRM_TICKS = 3
    DEFAULT_USE_BREAKOUT_CONFIRM = False

    DEFAULT_USE_MTF = False
    MTF_SHORT_INTERVAL = "minute60"
    MTF_LONG_INTERVAL = "day"

    DEFAULT_USE_GAP_ANALYSIS = False
    GAP_UP_K_ADJUST = 0.8
    GAP_DOWN_K_ADJUST = 1.2
    GAP_THRESHOLD = 2.0

    # ---------------------------------------------------------------------
    # Files
    # ---------------------------------------------------------------------
    SETTINGS_FILE = "upbit_settings.json"
    PRESETS_FILE = "upbit_presets.json"
    TRADE_HISTORY_FILE = "trade_history.json"
    RECONCILIATION_STATE_FILE = "reconciliation_state.json"
    STRATEGY_PERF_FILE = "strategy_performance.json"
    LOG_DIR = "logs"
    ORDER_LIFECYCLE_LOG_FILE = "logs/order_lifecycle.jsonl"
    LOG_FILE_MAX_BYTES = 5 * 1024 * 1024
    LOG_FILE_BACKUP_COUNT = 5
    ORDER_LIFECYCLE_MAX_BYTES = 10 * 1024 * 1024

    # ---------------------------------------------------------------------
    # Runtime/system
    # ---------------------------------------------------------------------
    PRICE_UPDATE_INTERVAL = 1
    API_MAX_RETRIES = 3
    API_RETRY_DELAY = 1
    API_MIN_INTERVAL_SEC = 0.12
    API_MIN_INTERVAL_BY_GROUP_SEC = {
        "quotation": 0.11,
        "quotation_ticker": 0.11,
        "quotation_candle": 0.11,
        "quotation_orderbook": 0.11,
        "exchange": 0.04,
        "exchange_default": 0.04,
        "order": 0.09,
        "order-test": 0.13,
        "order-cancel-all": 2.0,
        "default": 0.05,
    }
    API_BACKOFF_BASE_SEC = 0.4
    API_BACKOFF_JITTER_SEC = 0.2
    MARKET_REGIME_CANDLE_REQUEST_DELAY_SEC = 0.11
    DEFAULT_USE_NATIVE_UPBIT_CLIENT = True
    DEFAULT_AUTO_RECOVER_OPEN_ORDERS = True
    DEFAULT_USE_ORDERBOOK_GUARD = False
    DEFAULT_TICKET_REQUIRE_CONFIRM = True
    DEFAULT_MAX_ORDERBOOK_SPREAD_BPS = 40.0
    DEFAULT_WS_ANNOUNCEMENT_CATEGORIES = ["trade", "notice", "maintenance"]
    # 기술적 지표 WS 구독 (국내 공지 2026-09-23). 기본 OFF(빈 목록)이며,
    # 설정 시 PriceUpdateThread가 /info 엔드포인트로 별도 연결한다.
    # 예: [{"kind": "indicator", "codes": ["KRW-BTC"], "timeframe": "15m",
    #        "indicators": [{"type": "rsi", "params": {"period": 14}}]}]
    DEFAULT_WS_INDICATOR_SUBSCRIPTIONS: list = []

    MAX_LOG_LINES = 500
    INDICATOR_CACHE_TTL_BY_INTERVAL = {
        "minute1": 2,
        "minute5": 3,
        "minute15": 5,
        "minute30": 7,
        "minute60": 10,
        "minute240": 20,
        "day": 30,
    }

    HISTORY_FLUSH_DEBOUNCE_MS = 1000
    PENDING_RECONCILE_INTERVAL_MS = 10000
    RECONCILIATION_PERSIST_INTERVAL_MS = 5000
    PENDING_STALE_TIMEOUT_SEC = 90
    ORDER_STATUS_RETRY_DELAYS_SEC = (0.3, 0.6, 1.2)
    RISK_SNAPSHOT_TTL_SEC = 5
    DEFAULT_CORRELATION_MAX_TICKERS = 20
    DEFAULT_MANUAL_REVIEW_AGE_ALERT_SEC = 600

    # ---------------------------------------------------------------------
    # Built-in presets
    # ---------------------------------------------------------------------
    DEFAULT_PRESETS = {
        "aggressive": {
            "name": "공격형",
            "description": "높은 수익률 추구, 높은 변동성 허용",
            "k": 0.5,
            "ts_start": 3.0,
            "ts_stop": 1.5,
            "loss": 5.0,
            "betting": 15.0,
            "rsi_upper": 75,
            "max_holdings": 7,
            "use_strategy_engine": True,
            "strategy_mode": "ensemble",
            "single_strategy": "ema_cross_trend",
            "ensemble_threshold": 55,
            "engine_gate_policy": "strategy_aware",
        },
        "normal": {
            "name": "균형형",
            "description": "균형 잡힌 수익/리스크 프로파일",
            "k": 0.4,
            "ts_start": 5.0,
            "ts_stop": 2.0,
            "loss": 3.0,
            "betting": 10.0,
            "rsi_upper": 70,
            "max_holdings": 5,
            "use_strategy_engine": False,
            "strategy_mode": "single",
            "single_strategy": "volatility_breakout",
            "ensemble_threshold": 60,
            "engine_gate_policy": "legacy_first",
        },
        "conservative": {
            "name": "보수형",
            "description": "안정성 우선, 낮은 리스크",
            "k": 0.3,
            "ts_start": 7.0,
            "ts_stop": 2.5,
            "loss": 2.0,
            "betting": 5.0,
            "rsi_upper": 65,
            "max_holdings": 3,
            "use_strategy_engine": True,
            "strategy_mode": "ensemble",
            "single_strategy": "rsi_reversion",
            "ensemble_threshold": 65,
            "engine_gate_policy": "strategy_aware",
        },
    }

    # ---------------------------------------------------------------------
    # Tooltips/help
    # ---------------------------------------------------------------------
    TOOLTIPS = {
        "coins": "감시할 코인을 콤마(,)로 구분해 입력하세요. 예: KRW-BTC,KRW-ETH",
        "candle": "목표가/지표 계산에 사용할 캔들 간격입니다.",
        "betting": "총 잔고 대비 종목당 투자 비율(%)입니다.",
        "k_value": "변동성 돌파의 K 계수입니다.",
        "ts_start": "트레일링 스탑 추적 시작 수익률(%)",
        "ts_stop": "고점 대비 하락 허용폭(%)",
        "loss_cut": "절대 손절 기준(%)",
        "max_loss": "일일 최대 허용 손실률(%)",
        "max_holdings": "동시 보유 가능한 최대 종목 수",
        "cooldown": "매도 후 재진입 제한 시간(분)",
        "holding_time": "최대 보유 시간(시간)",
        "strategy_engine": "전략 엔진(single/ensemble) 활성화",
        "engine_gate_policy": "전략 엔진 활성 시 기존 목표가/MA 하드 게이트 적용 정책",
        "account_wide_sync": "시작 시 워치리스트 + 계좌 보유를 합쳐 유니버스를 구성",
        "risk_include_unrealized": "리스크 계산에 미실현 손익 포함",
        "risk_include_external_holdings": "리스크 계산에 워치리스트 외 보유 포함",
        "price_feed_stale_sec": "가격 업데이트가 이 시간(초) 이상 멈추면 stale 경고",
        "manual_review_on_timeout": "주문 타임아웃 해소 실패 시 수동검토 큐 적재",
        "risk_budget_sizing": "손절거리/계좌리스크를 기준으로 주문 비중을 계산합니다.",
        "risk_budget_pct": "1회 거래당 허용 리스크 비율(계좌대비 %)입니다.",
        "atr_stop_mult": "ATR 기반 손절거리 배수입니다.",
        "min_stop_pct": "손절거리 최소값(%)입니다.",
        "max_betting_pct": "신규 리스크 사이징 적용 시 종목당 최대 비중(%)입니다.",
        "kelly_adjustment": "전략 성과 기반 Kelly 보정으로 진입 비중을 추가 제한합니다.",
        "drawdown_state": "드로우다운 상태(normal/caution/defense/halt) 기반 비중 축소를 적용합니다.",
        "portfolio_corr_window": "상관집중도 계산에 사용할 캔들 개수입니다.",
        "max_correlation_exposure_pct": "상관집중 익스포저 허용 한도(%)입니다.",
        "execution_model": "슬리피지 추정 기반 주문 계획(single/TWAP)을 적용합니다.",
        "expected_slippage_guard_bps": "예상 슬리피지 상한(bps) 초과 시 주문 금액을 축소/차단합니다.",
        "twap": "시장가 분할주문 횟수/간격을 설정합니다.",
        "meta_signal": "엔진 점수 + 전략 성과를 결합한 메타 진입 게이트를 사용합니다.",
        "meta_min_expectancy": "기대값 최소 기준(%)입니다.",
        "meta_score_threshold": "메타 점수 임계값입니다.",
        "market_regime_filter": "전역 시장 레짐 점수가 임계값보다 낮으면 신규 진입을 차단합니다.",
        "market_regime_risk_scaling": "시장 레짐에 따라 최종 주문 금액을 0.5/0.75/1.0/1.15배로 조절합니다.",
        "market_regime_min_score": "시장 레짐 필터 최소 통과 점수입니다.",
        "market_regime_refresh_sec": "시장 레짐 외부/내부 신호 갱신 주기(초)입니다.",
        "market_regime_top_n": "시장 폭 계산에 사용할 업비트 KRW 상위 종목 수입니다.",
        "market_regime_use_fear_greed": "Alternative Fear & Greed Index를 1단계 레짐 점수에 반영합니다.",
        "market_regime_use_etf_flow": "ETF flow + BTC dominance 오버레이를 사용합니다. 기본값은 OFF입니다.",
        "fail_closed_on_stale_market_regime": "핵심 시장 레짐 데이터가 stale/error이면 신규 진입을 차단합니다.",
        "fail_closed_stale_components": "fail-closed 검사 대상 시장 레짐 요소(콤마 구분). 예: local_breadth,btc_trend_vol,fear_greed",
        "weight_rebalance_daily": "전략 가중치를 일 1회 자동 리밸런싱합니다.",
        "discord_alerts": "운영 이벤트를 Discord 웹훅으로 전송합니다.",
        "persist_reconciliation": "pending/manual/orphan 상태를 디스크에 주기적으로 저장합니다.",
        "paper_trading": "실주문 대신 모의 체결로 테스트합니다.",
        "paper_allow_without_login": "페이퍼 모드에서 API 로그인 없이 시작 허용",
        "paper_seed_krw": "무로그인 페이퍼 시작 시 초기 KRW 시드",
        "use_native_upbit_client": "업비트 공식 최신 REST API 클라이언트(JWT 서명, Rate Limit 피드백 내장)를 우선 사용합니다.",
        "auto_recover_open_orders": "시작 시 거래소에 잔존하는 미체결 주문을 감지하여 수동검토 큐에 자동 등록합니다.",
        "use_orderbook_guard": "매수 전 호가창 스프레드 및 잔량 깊이를 사전 점검하여 슬리피지를 방어합니다.",
        "max_orderbook_spread_bps": "허용 가능한 최대 호가창 스프레드(bps)입니다. 초과 시 매수를 보류합니다.",
        "order_ticket": "단일 종목 수동 주문 티켓입니다. 시장가/최유리를 지원하며, 지정가는 주문 검증(order/test)만 가능합니다.",
        "ticket_confirm": "체크 시 티켓 주문 전 확인 창을 표시합니다. LIVE에서는 항상 확인합니다.",
    }

    HELP_CONTENT = {
        "quick_start": """
## 빠른 시작

1. API 키를 입력하고 연결합니다.
2. 감시 코인을 입력합니다.
3. 리스크 설정을 확인합니다.
4. 고급 설정의 페이퍼 트레이딩으로 먼저 검증합니다.
5. 전략 설정에서 자동매매를 시작합니다.

## 단축키

- F1: 도움말
- F5: 트레이딩 화면 새로고침
- Ctrl+S: 설정 저장
- Ctrl+,: 시스템 설정
- Ctrl+1 ~ Ctrl+7: 화면 이동
""",
        "strategy": """
## 전략 개요

- 변동성 돌파 + MA 필터 기반 진입
- RSI/MACD/거래량 필터 옵션
- 트레일링 스탑/손절/분할익절 지원
- 전략 엔진(single/ensemble) 옵션 지원
""",
        "faq": """
## FAQ

Q. 프로그램 종료 시 자동매매는?
A. 즉시 중지됩니다.

Q. 페이퍼 모드는 실주문을 보내나요?
A. 보내지 않습니다.
""",
    }
