# pyupbit 의존성 전면 활용 점검서

작성일: 2026-12-10 / 대상: `requirements.txt`의 `pyupbit>=0.2.34` / 실측 버전: 0.2.34
범위: pyupbit 공개 API 표면과 이 저장소의 실제 사용처를 1대1로 대조하고, 미활용과 부족분을 구분한다.

조사 방법: 설치된 pyupbit 0.2.34의 모듈과 `Upbit` 클래스 소스를 `inspect`로 직접 확인했고,
저장소 전체에서 `pyupbit` 문자열과 API별 심볼을 검색했으며,
`upbit_autotrader/services/upbit/` 네이티브 클라이언트와 `tests/test_upbit_*.py`를 함께 읽었다.

## 1. 결론 먼저

- 직접 호출은 3종으로 좁다: `pyupbit.get_ohlcv`, `pyupbit.get_current_price`, `pyupbit.Upbit`.
- 그 3종조차 기본 경로는 네이티브 `UpbitRestClient`가 담당하고, pyupbit은 폴백 또는 일부 경로의 직접 호출이다.
- 로그인 기본값은 네이티브이다. `order_api/auth.py`의 `login`은
  `Config.DEFAULT_USE_NATIVE_UPBIT_CLIENT`가 참이면 `UpbitRestClient(access, secret)`를 쓰고,
  거짓일 때만 `pyupbit.Upbit(access, secret)`을 쓴다.
- 시세 조회 핵심은 네이티브가 pyupbit을 대체한다: `get_market_all`, `get_tickers`,
  `get_tickers_by_quote`, `get_orderbook`, `get_orderbook_instruments`, `get_recent_trades`,
  `get_candles_seconds/minutes/days/weeks/months`, `get_ohlcv`, `get_current_price`.
- 주문과 계좌 핵심도 네이티브가 pyupbit을 대체한다: `create_order`, `test_order`,
  `buy_market_order`, `sell_market_order`, `buy_limit_order`, `sell_limit_order`,
  `buy_best_order`, `sell_best_order`, `get_order`, `get_orders_by_uuids`,
  `get_open_orders`, `get_closed_orders`, `cancel_order`, `cancel_orders_by_uuids`,
  `cancel_open_orders`, `cancel_and_new_order`, `get_balances`, `get_balance`,
  `get_chance`, `get_pockets`, `get_sub_pocket_balance`, `list_api_keys` 계열,
  `universal_transfer`, `sub_pocket_transfer`와 이전내역 조회, 입출금 읽기 전용 API.
- 남은 pyupbit 고유 기능 중 의도적으로 쓰지 않아야 할 것은 분명하다:
  `WebSocketManager`, `WebSocketClient`, `get_tick_size`, 출금 실행 API,
  `contain_req`와 `limit_info`와 `verbose` 플래그 계열.
- 진짜 부족분은 pyupbit을 더 쓰는 것이 아니라 네이티브 클라이언트의 호환성 결함이다.
  대표 항목은 `get_ohlcv`의 200건 초과 페이지네이션 부재, 초 캔들 미지원,
  `get_current_price`의 대량 티커 분할 요청 부재,
  `get_avg_buy_price`와 `get_amount`와 `get_balance_t` 편의 헬퍼 부재,
  백테스팅 엔진의 pyupbit 직접 의존이다.

## 2. pyupbit 0.2.34 공개 API 표면 실측

### 2.1 모듈 함수

- `get_ohlcv(ticker, interval, count, to, period)`: 내부에서 `get_url_ohlcv`로 URL을 고르고,
  `count`가 200을 넘으면 200건씩 `to`를 과거로 이동하며 반복 조회한 뒤 concat한다.
  실패하면 예외 대신 `None`을 반환한다.
- `get_ohlcv_from(ticker, interval, fromDatetime, to, period)`: 시작 시각부터 종료 시각까지
  `while to > fromDatetime`으로 200건씩 가져온 뒤 `fromDatetime` 이후 행만 남긴다. 실패 시 `None`.
- `get_daily_ohlcv_from_base(ticker, base)`: `minute60` 데이터를 24시간 리샘플로 일봉화한다. 실패 시 `None`.
- `get_current_price(ticker, limit_info, verbose)`: 단일 티커는 float 1건을 반환하고,
  복수 티커는 `{market: trade_price}` dict를 반환한다. 200개씩 잘라 요청한다.
  `limit_info`가 참이면 `(price, req_limit_info)` 튜플, `verbose`가 참이면 원본 파라미터를 반환한다.
- `get_orderbook(ticker, limit_info)`: 단일 티커는 dict 1건, 복수는 list를 반환한다.
- `get_tickers(fiat, is_details, limit_info, verbose)`: `/v1/market/all`을 조회한 뒤
  `fiat` 접두사로 필터한다. `is_details`나 `verbose`가 참이면 원본 dict list를 유지한다.
- `get_tick_size(price, method)`: `floor`와 `round`와 그 외 값에 대해 내림과 반올림과 올림을 지원한다.
  소스 주석에 `FIXME: tick size is updated`라고 적혀 있어 최신 고시 반영이 지체된 함수이다.
- `get_url_ohlcv(interval)`: `day`, `minute1`, `minute3`, `minute5`, `minute10`, `minute15`,
  `minute30`, `minute60`, `minute240`, `week`, `month`와 복수형 별칭을 매핑하고,
  그 외 입력은 일봉 URL로 떨어진다. `seconds` 매핑은 없다.

### 2.2 `Upbit` 클래스 메서드 실측

조회 계열: `get_balances`, `get_balance`, `get_balance_t`, `get_avg_buy_price`, `get_amount`,
`get_chance`, `get_order`, `get_api_key_list`, `get_deposit_list`,
`get_individual_deposit_order`, `get_withdraw_list`, `get_individual_withdraw_order`,
`get_deposit_withdraw_status`.
주문 계열: `buy_limit_order`, `sell_limit_order`, `buy_market_order`, `sell_market_order`,
`cancel_order`. 출금 실행 계열: `withdraw_coin`, `withdraw_cash`.
`get_order(ticker_or_uuid, ...)`는 UUID 형태이면 단건 조회, 아니면 시장별 목록 조회를 한다.
`get_balance(ticker)`는 `balance`만 보고, `get_balance_t(ticker)`는 `balance + locked`을 본다.
`get_avg_buy_price`와 `get_amount`는 `get_balances` 결과를 메모리에서 집계한다.

### 2.3 웹소켓과 에러 표면

- `WebSocketManager(type, codes, qsize)`: `multiprocessing.Process` 기반 공개 시세 구독기이다.
  예시 코드의 종목 표기가 `BTC_KRW`이며, 구독 종류는 `ticker`와 `trade`와 `orderbook`이다.
  인증과 비공개 스트림과 재연결 백오프가 없다.
- `WebSocketClient(type, codes, queue)`: 위 매니저가 내부에서 쓰는 워커이다.
- 에러 심볼: `CreateAskError`, `CreateBidError`, `ExpiredAccessKey`, `InValidAccessKey`,
  `InsufficientFundsAsk`, `InsufficientFundsBid`, `InvalidQueryPayload`, `NoAutorizationIP`,
  `NonceUsed`, `OutOfScope`, `TooManyRequests`, `UnderMinTotalAsk`, `UnderMinTotalBid`,
  `WidthdrawAddressNotRegisterd`, `ValidationError`, `RemainingReqParsingError` 등이
  `pyupbit.errors`와 `pyupbit.error_handler`에 있다.

## 3. 프로젝트의 실제 사용 현황

### 3.1 직접 호출 3종의 분포

- `get_ohlcv`: `backtesting/engine.py`, `indicators/facade.py`,
  `controllers/trading_parts/indicator_parts/compute_ops.py`,
  `controllers/trading_parts/indicator_parts/snapshot_ops.py` 경유,
  `controllers/trading_parts/risk_ops.py`의 상관관계 계산,
  `strategies/legacy_parts/`의 `context_ops.py`와 `indicators.py`,
  `market_regime/providers/`의 `breadth.py`와 `btc_trend.py`에서 호출한다.
- `get_current_price`: `controllers/batch_controller.py`의 일괄 시세,
  `controllers/trading_parts/strategy_config_ops.py`의 설정 검증,
  `controllers/trading_parts/session_ops.py`의 세션 가격,
  `runtime/price_thread.py`의 REST 폴백,
  `services/holdings_service.py`의 보유 평가에서 호출한다.
- `Upbit`: `controllers/trading_parts/order_api/auth.py`의 로그인이
  네이티브 비활성화 설정일 때만 생성한다. 기본값은 네이티브이다.

### 3.2 호출 규율이 다른 두 갈래

- 컨트롤러와 런타임은 `try: import pyupbit / except ImportError: pyupbit = pyupbit_fallback`
  패턴을 쓰고, `services/pyupbit_compat.py`의 `MissingPyupbit`이
  호출 시점에 `ImportError`를 낸다. `price_thread.py`와 `holdings_service.py`와
  `trading_controller.py`와 `legacy_strategy.py`와 `market_regime/providers/`가 이 갈래이다.
- 지표와 전략과 리스크 일부는 파일 상단에 `pyupbit = cast(Any, None)`을 두고
  `trading_controller.bind_runtime`이나 `legacy_strategy`의 주입으로 받는다.
  `indicator_parts/compute_ops.py`와 `snapshot_ops.py`, `risk_ops.py`, `session_ops.py`,
  `strategies/legacy_parts/`가 이 갈래이다. 단독으로 import하면 해당 심볼은 `None`이며,
  주입 없이는 호출부가 조용히 비활성화된다.

## 4. 전면 활용 평가: 잘 쓰고 있는 것과 대체한 것

### 4.1 pyupbit 대비 네이티브가 앞선 영역

- 시세: pyupbit의 `get_tickers`와 `get_orderbook`은 직접 호출이 없고,
  `market.py`의 `get_market_all`과 `get_tickers`와 `get_tickers_by_quote`,
  `get_orderbook`과 `get_orderbook_instruments`, `get_recent_trades`가 대신한다.
  `trading_view_ops.py`는 `get_tickers`와 `get_orderbook`을 덕타이핑으로 호출하므로
  네이티브가 pyupbit 자리를 그대로 대신한다. `get_orderbook_instruments`의
  `count` 최대 30 클램프와 종목별 호가 정책 조회는 pyupbit에 없는 2025년 이후 규격이다.
- 캔들: `get_candles_seconds`와 `get_candles_minutes`와 `get_candles_days`와
  `get_candles_weeks`와 `get_candles_months`는 pyupbit의 URL 분기보다 명시적이다.
  분 봉 `unit` 검증 집합 `{1, 3, 5, 10, 15, 30, 60, 240}`과 `count` 200 클램프가 들어 있다.
- 주문: `create_order`의 `post_only`와 `smp_type` 상호배타 검증,
  `test_order`의 dry-run 분리, `buy_best_order`와 `sell_best_order`의 `best`와 `ioc` 기본값,
  `cancel_and_new_order`의 원자적 취소 후 재주문, `cancel_open_orders`의
  `order-cancel-all` 레이트 그룹 분리, `cancel_orders_by_uuids`의 최대 20건 일괄 취소,
  `get_open_orders`와 `get_closed_orders`의 페이지네이션과 `states` 배열은
  pyupbit `Upbit` 클래스에 없는 2026년 규격이다.
- 계좌와 포켓: `get_pockets`, `get_sub_pocket_balance`, `list_pocket_api_keys`,
  `list_api_keys`, `universal_transfer`, `list_universal_transfers`,
  `sub_pocket_transfer`, `list_sub_pocket_transfers`는 pyupbit 대응물이 없다.
  `get_withdraw_chance`와 `get_deposit_address`를 포함한 입출금 읽기 전용 API도
  실행 API와 분리되어 있어 안전 경계가 분명하다.
- 웹소켓: `services/upbit_websocket.py`의 `UpbitWebSocketClient`는
  공개 `ticker`와 선택적 `trade`와 `orderbook`, 비공개 `myOrder`와 `myAsset`,
  공지 `announcement`, 지표 `indicator`와 `indicator_signal`, `LIST_SUBSCRIPTIONS`,
  JWT 인증, 재연결 백오프, `/private`과 `/info` 엔드포인트 분리를 지원한다.
  `price_thread.py`는 이 클라이언트를 1순위로 쓰고 REST를 4초 무수신 폴백으로만 쓴다.
  pyupbit `WebSocketManager`를 쓸 이유가 없다.
- 틱: `core/tick_rules.py`의 `KRW_TICK_RULES`와 `get_tick_size`와 `snap_to_tick_size`는
  `Decimal` 기반 `round`와 `floor`와 `ceil`을 지원하고 BTC와 USDT 마켓 분기를 둔다.
  pyupbit `get_tick_size`의 `FIXME` 주석과 달리 저장소 규칙은 명시적 테이블이다.

### 4.2 의도적으로 쓰지 않는 것이 맞는 pyupbit 표면

- `WebSocketManager`와 `WebSocketClient`: 프로세스 기반 공개 전용 구독기라서
  비공개 주문과 자산과 공지와 지표 이벤트를 받을 수 없다. 저장소에 사용처가 없고, 유지가 맞다.
- `get_tick_size`: pyupbit 구현이 구 규격일 수 있다는 주석이 있고,
  주문 전 스냅은 `core/tick_rules.py`가 담당한다. 중복 도입은 혼란만 키운다.
- `withdraw_coin`과 `withdraw_cash`: 네이티브는 읽기 전용 입출금 조회만 노출한다.
  자동 출금 실행을 트레이더 프로세스에 넣지 않는 현재 경계가 안전상 맞다.
- `contain_req`와 `limit_info`와 `verbose`: pyupbit 호출마다 남은 요청 수와 원본 응답을
  함께 받는 플래그이다. 저장소는 `RateLimitState.observe_response`와
  `Remaining-Req` 헤더 감시로 같은 역할을 중앙에서 하므로 호출부 분기가 필요 없다.
- `get_api_key_list`: 네이티브 `list_api_keys`와 `list_pocket_api_keys`가 상위 집합이다.
- `get_individual_deposit_order`와 `get_individual_withdraw_order`와
  `get_deposit_withdraw_status`: 네이티브 `get_deposits`와 `get_withdraws`와
  `get_withdraw_chance`와 `get_deposit_address` 조합이 읽기 전용으로 같은 수요를 덮는다.

## 5. 모자란 부분과 갭

### 5.1 P0: 동작 차이로 이어질 수 있는 결함

- 네이티브 `get_ohlcv`는 200건 초과 페이지네이션이 없다.
  pyupbit `get_ohlcv`는 `count`가 200을 넘으면 `to`를 과거로 이동하며 반복 조회하지만,
  `services/upbit/market.py`의 `get_ohlcv`는 분기와 일과 주와 월 각각 1회 호출 뒤 종료한다.
  `interval` 해석도 `minute` 접두사와 `week`과 `month`와 그 외 일봉뿐이라
  `seconds`는 일봉으로 떨어진다. 200건 초과 백테스트와 장기 지표가 조용히 짧아질 수 있다.
  영향 파일: `services/upbit/market.py`, 호출부 `backtesting/engine.py`와 지표 연산부.
- `backtesting/engine.py`와 `indicators/facade.py`가 pyupbit에 직접 의존한다.
  저장소 나머지 시세 경로는 `self.upbit` 덕타이핑과 `bind_runtime` 주입인데,
  이 두 파일만 `import pyupbit` 고정이라서 네이티브 레이트리밋과 모킹과 폴백 규율을 벗어난다.
  `indicators/facade.py`는 `get_ohlcv` 실패 시 구조가 다르고,
  `backtesting/engine.py`의 `get_historical_data`는 `value` 컬럼을 버리고
  `datetime, open, high, low, close, volume` 6컬럼으로 바꿔 네이티브 DataFrame과 스키마도 다르다.
- `indicator_parts`와 `legacy_parts`와 `risk_ops.py`와 `session_ops.py`의
  `pyupbit = cast(Any, None)` 패턴은 주입 없이는 조용히 비활성화된다.
  `compute_ops.py`는 `pyupbit is not None`일 때만 조회하고,
  `snapshot_ops.py`는 `pyupbit is None or pd is None`이면 빈 스냅샷을 낸다.
  단독 import 상태에서는 테스트가 주입을 강제하므로 실사용 결함은 아니지만,
  정적 판독 시에는 죽은 분기로 보여 오해하기 쉽다.

### 5.2 P1: 있으면 좋은 호환성 보완

- 네이티브 `get_current_price`는 대량 티커 분할이 없다.
  pyupbit는 200개씩 잘라 요청하지만, 네이티브는 `markets`를 쉼표로 합쳐 1회 호출한다.
  현재 유니버스 규모에서는 문제가 없으나 종목 수가 늘면 URL 길이와 1회 실패 영향이 커진다.
  영향 파일: `services/upbit/market.py`, 호출부 `price_thread.py`와 `holdings_service.py`.
- 네이티브에 `get_avg_buy_price`와 `get_amount`와 `get_balance_t` 대응 헬퍼가 없다.
  pyupbit는 `get_balances` 1회 뒤 메모리 집계로 평균매수가와 매수금액과 잠금 포함 잔고를 낸다.
  저장소는 `history_controller.py`와 보유 평가에서 같은 집계를 호출부마다 반복한다.
  `UpbitAccountMixin`에 읽기 전용 집계 헬퍼를 두면 중복이 준다.
- `get_ohlcv_from`과 `get_daily_ohlcv_from_base` 대응물이 없다.
  기간 지정 조회는 호출부가 `to`를 손으로 이동해야 하고,
  60분봉 리샘플 일봉은 전략별로 다시 구현해야 한다. 당장 쓰는 곳은 없지만
  장기 백테스트가 필요해지면 `market.py`에 기간 조회 1종이 필요하다.
- `to` 파라미터 파싱이 pyupbit보다 좁다. pyupbit는 `str`과 `Timestamp`와 `datetime`을 받지만,
  네이티브 캔들 메서드는 `to` 문자열을 그대로 전달한다. 호출부가 형식을 맞추지 않으면
  서버 400으로 떨어질 수 있다.

### 5.3 P2: 선택 과제와 문서화 과제

- pyupbit 에러 택소노미가 미매핑이다. `transport.py`는 HTTP 429와 418을 레이트리밋으로,
  그 외는 `error.name` 기준 `RuntimeError`로 낸다. `InsufficientFundsAsk`와
  `UnderMinTotalBid` 같은 주문 특화 에러를 구분하지 않으므로 UI 문구가 뭉뚱그려질 수 있다.
  다만 현재 재시도 정책(`order_api/retry.py`)이 문자열 매칭 없이 레이트 그룹으로 동작해서
  당장 장애는 아니다.
- `requirements.txt`의 `pyupbit>=0.2.34`는 상한이 없다. 나머지가 `pandas`와 `numpy`까지 포함해
  메이저 상한 없이 하한만 둔 구조라 일관성은 있으나, pyupbit 0.3대 변경이
  `get_ohlcv` 반환 스키마를 바꾸면 백테스팅과 지표가 먼저 깨진다. 상한 고정이 아니라면
  최소한 스키마 단언 테스트가 필요하다.
- 저가 KRW 종목의 틱 하한이 pyupbit와 다르다. pyupbit는 1원 아래에서
  `0.001`과 `0.0001`과 그 아래 자릿수를 나누지만, 저장소 `KRW_TICK_RULES`는
  `0.0` 구간 틱을 `0.0001` 하나로 둔다. KRW 1원 미만 종목이 드물어 실영향은 작지만,
  테이블 출처와 고시 일자를 주석에 남기면 나중에 논쟁이 없다.

## 6. 권장 조치 우선순위

1. `market.py`의 `get_ohlcv`에 200건 초과 페이지네이션을 넣는다.
   pyupbit처럼 `to`를 과거로 이동하며 반복 조회하고 concat한 뒤 정렬한다.
   `seconds` interval 분기도 `get_candles_seconds`로 연결한다.
2. `backtesting/engine.py`와 `indicators/facade.py`의 `import pyupbit` 고정을 끊는다.
   데이터 소스를 인자로 받거나 네이티브 `UpbitRestClient.get_ohlcv`를 쓰게 하고,
   DataFrame 스키마를 네이티브와 같은 `open, high, low, close, volume, value`로 맞춘다.
3. `market.py`의 `get_current_price`에 200개 분할 요청을 넣는다.
   pyupbit의 슬라이싱과 같은 이유로 URL 길이와 부분 실패를 줄인다.
4. `UpbitAccountMixin`에 읽기 전용 집계 헬퍼 3종을 둔다:
   평균매수가, 매수금액, 잠금 포함 잔고. pyupbit의 `get_avg_buy_price`와
   `get_amount`와 `get_balance_t`를 네이티브 `get_balances` 1회 집계로 재현한다.
5. `cast(Any, None)` 주입 패턴에 주석 1줄을 단다: 단독 import에서는 `None`이며
   `bind_runtime` 주입이 정상 경로라는 점을 명시한다. 코드는 그대로 둔다.
6. 상한 고정 대신 스키마 테스트를 둔다: `get_ohlcv` 반환 컬럼과 인덱스 정렬,
   `get_current_price`의 단일 float와 복수 dict 분기를 네이티브와 pyupbit 폴백 양쪽에서 단언한다.

하지 말아야 할 일: `WebSocketManager` 도입, `get_tick_size` 병행 사용,
출금 실행 API 노출, `contain_req`와 `limit_info` 호출부 분산. 이미 상위 대체물이 있다.

## 부록 A. API 대응표

| pyupbit 표면 | 저장소 대응 | 상태 |
|---|---|---|
| `get_ohlcv` | `market.py get_ohlcv`와 직접 호출 병행 | 부분 중복, 페이지네이션은 pyupbit만 있음 |
| `get_current_price` | `market.py get_current_price`와 직접 호출 병행 | 부분 중복, 분할 요청은 pyupbit만 있음 |
| `Upbit` 매수와 매도와 취소 | `order_placement.py`와 `order_cancel.py` | 네이티브가 상위 집합 |
| `get_order`와 `cancel_order` | `order_query.py`와 `order_cancel.py` | 네이티브가 상위 집합 |
| `get_balances`와 `get_balance`와 `get_chance` | `account.py` 동일명 메서드 | 동등, 집계 헬퍼만 없음 |
| `get_tickers` | `get_market_all`과 `get_tickers`와 `get_tickers_by_quote` | 네이티브가 상위 집합 |
| `get_orderbook` | `market.py get_orderbook` | 동등, 반환이 항상 list라서 호출부가 list를 가정함 |
| `get_tickers`와 `get_orderbook` 직접 호출 | 사용처 없음 | 의도적 미사용이 맞음 |
| `get_tick_size` | `core/tick_rules.py` | 대체 완료, 병행 금지 |
| `WebSocketManager`와 `WebSocketClient` | `UpbitWebSocketClient` | 대체 완료, 도입 금지 |
| `get_ohlcv_from` | 대응 없음 | 필요시 신규 1종 |
| `get_daily_ohlcv_from_base` | 대응 없음 | 필요시 신규 1종 |
| `get_url_ohlcv` | `get_candles_*` 분리로 불필요 | 미사용이 맞음 |
| `get_avg_buy_price`와 `get_amount`와 `get_balance_t` | 대응 없음 | P1 신규 권장 |
| `withdraw_coin`과 `withdraw_cash` | 읽기 전용만 있음 | 미노출 유지 권장 |
| 에러 클래스군 | `transport.py`의 `error.name` 기반 `RuntimeError` | 미매핑, P2 |

## 7. 이행 상태 (2026-12-10 구현 반영)

1. `market.py get_ohlcv` 페이지네이션과 `seconds` 분기를 구현했다. 200건 초과 시
   `to`를 과거로 이동하며 반복 조회하고, 페이지 경계 중복은 시각 기준으로 제거한다.
2. `backtesting/engine.py`와 `indicators/facade.py`의 모듈 상단 `import pyupbit`을
   제거하고 `default_ohlcv_fetcher`와 `ohlcv_fetcher` 주입 인자로 격리했다.
   엔진은 pyupbit형과 네이티브형 모두 `datetime, open, high, low, close, volume[, value]`로
   정규화한다. 기존 6컬럼 강제 대입(`df.columns = [...]`)은 실제 7컬럼 입력에
   `ValueError`를 내어 빈 결과를 만들던 결함이라 함께 수정했다.
3. `market.py get_current_price`에 200개 분할 요청을 넣었다. 단일 티커 float와
   복수 티커 dict 반환 규격은 그대로 둔다.
4. `account.py`에 `get_avg_buy_price`, `get_amount`(`ALL` 포함), `get_balance_t`를
   `get_balances` 1회 집계로 추가했다.
5. `cast(Any, None)` 주입 10곳에 정상 경로 주석을 달았다.
6. `tests/test_pyupbit_schema_parity.py` 12건을 추가했다: 단일 페이지 스키마,
   초봉 라우팅, 200건 초과 페이지네이션과 중복 제거, 단페이지 조기 종료,
   대량 티커 분할, 단일과 복수 반환 분기, 집계 헬퍼 3종, 엔진 스키마 정규화와
   주입 백테스트와 실패 내성, facade 주입과 `None` 정규화.
7. 하지 않은 일: `WebSocketManager` 도입, `get_tick_size` 병행, 출금 실행 API,
   `contain_req`와 `limit_info` 분산, `requirements.txt` 상한 고정. 문서 6장 근거 유지.

## 8. 잔여 오류 정리 (2026-12-10 추가)

1. `tests/test_upbit_websocket.py`의 pyright 오류 2건을 저장소 관례인
   `type: ignore[arg-type]`로 해소했다. 핸들러 시그니처는 `dict` 그대로 두어
   실제 호출 계약을 유지하고, 비정상 입력 방어 검사는 테스트가 계속 보장한다.
   현재 `python -m pyright` 결과는 0 errors이다.
2. 이 환경의 Qt import 실패는 `PySide6/__init__.py` 소실이 원인이었다.
   네임스페이스 패키지로 취급되어 DLL 경로 설정이 실행되지 않았고,
   `PySide6-Essentials==6.12.1` 동일 버전 재설치로 복구했다. 저장소 변경이 아니다.
3. 전체 스위트 장시간 정지는 첫 실행 모달(`check_first_run`)이 원인이었다.
   `upbit_settings.json`이 gitignore 대상이라 없는 환경에서 `UpbitProTrader()` 생성 시
   `QMessageBox.question`이 headless에서도 블로킹됐다. 문서화된 로컬 준비물과 같은
   `{"settings_version": 2}` 스텁을 두어 해소했다. 저장소 변경이 아니다.
4. 최종 상태: 전체 257건 통과, ruff 저장소 전체 통과, pyright 0 errors.

## 부록 B. 확인한 증거

- `pip show pyupbit` 결과 버전 0.2.34, 위치 `site-packages/pyupbit/__init__.py`.
- `dir(pyupbit)`와 `dir(pyupbit.Upbit)`와 `dir(WebSocketManager)` 실측,
  `get_ohlcv`와 `get_current_price`와 `get_orderbook`와 `get_tickers`와
  `get_tick_size`와 `get_ohlcv_from`와 `get_daily_ohlcv_from_base`와
  `get_url_ohlcv` 소스 열람, `Upbit.get_balances`와 `get_balance`와
  `get_order`와 `cancel_order`와 `get_chance`와 `get_avg_buy_price`와
  `get_amount`와 `get_balance_t`와 `buy_limit_order`와 `get_api_key_list` 소스 열람.
- 저장소 검색: `pyupbit` 직접 언급 약 90건, 직접 호출은 위 3종에 집중.
  `WebSocketManager` 사용처 없음, `get_tick_size` 사용처는 자사 `tick_rules`만 존재.
- `tests/test_upbit_missing_endpoints.py`와 `tests/test_upbit_api_latest_spec.py`는
  네이티브가 pyupbit 범위를 넘어선 2026년 규격을 이미 커버함을 보여준다:
  `cancel_and_new`, `cancel_open_orders`, 포켓 이전, `order/test`,
  `get_recent_trades`, `get_closed_orders`의 `states` 배열, 418 처리, 경로 정규화.



