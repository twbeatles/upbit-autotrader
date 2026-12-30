# Upbit Pro Algo-Trader 기능 및 런타임 안정성 감사 보고서

- 기준일: 2026-12-30 (UTC)
- 대상: `C:\twbeatles-repos\upbit-autotrader` (Windows, Python 3.15 환경에서 감사)
- 원칙: 제품 코드는 수정하지 않고 보고서만 작성함. 운영 데이터를 바꾸지 않았고 감사에 불필요한 패키지를 설치하지 않음
- 판단 기준: Confirmed(재현 테스트 또는 구체적 실행 경로로 확인), Likely(코드 근거는 강하지만 실제 실행/재현에 제약), Speculative(추가 검증이 필요한 가설). 심각도는 Critical / High / Medium / Low이며 수정 우선순위와 분리 판단
- 베이스라인: 작업 트리에 이전 작업의 미커밋 변경이 포함되어 있음. `git status` 기준 수정 파일은 `controllers/trading_parts/order_api/query.py`, `services/upbit/account.py`, `services/upbit/market.py`, `services/upbit/order_cancel.py`, `services/upbit/order_query.py`, `services/upbit_websocket.py`이며, 신규 파일은 `tests/test_upbit_api_doc_parity_fixes.py`임. 본 감사는 이 현재 트리를 기준으로 수행했고, 아래 Findings는 해당 미커밋 변경과 무관한 문제를 다룸

## 1. Executive Summary — 전체 상태·위험도·중요한 문제·데이터 손상 가능성

전체적으로 주문·리스크·레짐·리컨실리에이션의 뼈대가 실제로 이어져 있고, 전체 테스트는 353건 통과·5건 스킵으로 녹색이다. 치명적(Critical)으로 단정할 문제는 확인되지 않았다.

다만 청산(exit) 경로를 막을 수 있는 구조적 문제 2가지가 확인됐다. 첫째, 매도 사전검증이 거래소 최소주문금액을 매수 때와 다르게 다루고, 기준가가 0이면 하한 검사를 그대로 통과시킨다. 둘째, 주문 호출 예외 경로에서 pending을 무조건 청산해서 거래소에 살아 있는 실주문이 고아가 될 수 있다. 추가로 복구 저장 OFF 종료 시 운영 메타데이터가 버려지는 문제가 확인됐다.

데이터 손상 가능성은 제한적이다. 거래 히스토리·설정·리컨실리에이션 저장은 모두 원자 저장(tmp + `os.replace`)을 사용한다. 단, 복구 저장 OFF 상태로 종료하면 수동검토큐·고아 이벤트·TWAP 계획이 버려진다(거래소 실주문 자체는 다음 시작 시 자동 복구로 다시 올라오므로 자금 관점 손실이 아니라 운영 메타데이터 유실이다).

가장 먼저 수정할 문제는 [ISSUE-001], [ISSUE-002], [ISSUE-003]이다. 근거는 9절에 정리했다. ([ISSUE-005]는 2026-12-30 재검증에서 오탐으로 철회했다.)

## 2. Project Understanding — 목적·구조·실행 흐름·저장 방식·외부 의존성

이 프로젝트는 Upbit OpenAPI 기반 24시간 퀀트 자동매매 데스크톱 앱이다. 변동성 돌파 등 7대 전략(단일/앙상블), 시장 레짐 필터, 다층 리스크, TWAP 분할 주문, 미체결 자동 복구, 페이퍼 트레이딩·백테스팅을 하나의 PySide6 데스크톱 앱에 넣는 것이 목적이다. 주문 티켓·입출금 조회·프리셋·트레이 상주가 포함된다.

구조는 파사드 2개가 중심이다. `upbit_autotrader/controllers/trading_controller.py`가 매매 파사드이고 실제 로직은 `controllers/trading_parts/`(account, lifecycle, order_api, execution, signal, risk 등)에 있다. `controllers/ui_controller.py`는 UI 파사드이다. 진입점은 `upbit_trader.py`에서 `upbit_autotrader/app/trader.py`의 `main()`을 호출하는 단일 경로다. 앱 부트스트랩은 `app/bootstrap_ops.py`, 스레드 수명주기는 `app/runtime_ops.py`가 담당한다.

실행 흐름은 다음과 같다. 시작 시 `session_ops.start_trading`이 코인 입력 검증 → 계좌 보유 동기화 → 유니버스 구성(동기/비동기, 실패 시 동기 폴백) → 가격 스레드·레짐 스레드 시작 순으로 돈다. 가격은 `runtime/price_thread.py`가 WebSocket 우선·4초 무수신 시 REST 폴백으로 `signal_ops.on_price_update`에 뿌리고, 매수/매도 조건이 맞으면 `execution/buy_flow.py`·`execution/sell_flow.py`가 예약금 확보 → `orders/chance` 사전검증 → 발주 → pending 등록 → `QTimer.singleShot(2000)` 체결 확인 체인으로 이어진다. 미체결은 10초 주기(`core/config.py:270`, `PENDING_RECONCILE_INTERVAL_MS = 10000`)로 `_reconcile_pending_orders`가 재조회하고, 90초(`core/config.py:272`, `PENDING_STALE_TIMEOUT_SEC = 90`)를 넘기면 타임아웃 해소 절차를 탄다.

저장 방식은 전부 로컬 JSON이다. 설정(`upbit_settings.json`, 스키마 v2, DPAPI 암호화), 거래 히스토리(`trade_history.json`, 디바운스 flush), 리컨실리에이션(`reconciliation_state.json`), 전략 성과(`strategy_performance.json`)가 있다. 히스토리·설정·리컨실리에이션은 `services/atomic_file.py`의 원자 저장을 공유한다. DB·마이그레이션·ORM은 없다.

외부 의존성은 Upbit REST/WebSocket(JWT HS256, `services/upbit/` 네이티브 클라이언트와 `pyupbit` 폴백), 공포·탐욕 지수·ETF flow 등 레짐 외부 API, Discord 웹훅·Telegram·SMTP 알림, PySide6-Fluent-Widgets UI 스택이다. 네트워크 타임아웃은 REST 10초(`services/upbit/client.py:42`), 레짐 프로바이더 10초, Discord 10초, Telegram 5초, SMTP 10초로 걸려 있다.

## 3. Audit Coverage & Limitations — 확인한 모듈, 분석 도구, 수행한 테스트, 미확인 영역

CodeGraph MCP(`codegraph_explore`)를 우선 사용했고 정상 동작했다. 진입점·주문 배치·재시도·리컨실리에이션·설정 저장·세션 시작/중지·가격 스레드 흐름을 호출자/호출 관계와 함께 조회한 뒤, 지목된 파일은 원문으로 다시 읽어 교차 검증했다. 대체 분석 수단이 필요할 정도의 도구 장애는 없었다.

확인한 모듈은 진입점(`app/trader.py`, `app/bootstrap_ops.py`, `app/runtime_ops.py`), 세션(`trading_parts/session_ops.py`), 주문 검증·실행·TWAP·리컨실(`execution/validation.py`, `execution/buy_flow.py`, `execution/sell_flow.py`, `execution/twap.py`, `execution/reconcile.py`, `execution/ws_events.py`는 호출 관계만), 주문 API(`order_api/placement.py`, `order_api/query.py`, `order_api/retry.py`, `order_api/cancel.py`), 잔고·예약금(`account_ops.py`), 영속화(`services/settings_store.py`, `services/security.py`, `services/atomic_file.py`, `execution/reconciliation_store.py`, `controllers/history_controller.py`), 스레드(`runtime/price_thread.py`, `runtime/market_regime_thread.py`, `runtime/universe_init_thread.py`는 호출 관계만), 알림(`notifications/notifiers.py`), 주문티켓(`ui_parts/order_ticket_ops.py`), 파일 열기(`ui/file_opener.py`), 설정(`controllers/settings_controller.py` 일부), 코어(`core/config.py`, `core/tick_rules.py`), 페이퍼(`services/paper_order_service.py`)이다.

수행한 테스트는 `python -m pytest -q` 전체 실행 1회(353건 통과·5건 스킵, 경고 1건)뿐이다. 재현 스크립트 성격으로는 방향별 pending 슬롯 독립성을 `UpbitOrderService` 직접 실행으로 1건 확인했다(BUY pending 상태에서 SELL pending 없음·BUY pending 있음·슬롯 `KRW-BTC::BUY`). pyright·ruff·pre-commit은 이번 감사에서 실행하지 않았으므로 그 결과를 사실처럼 서술하지 않는다. 실거래·실API 호출·장시간 구동·GUI 실기동 검증은 하지 않았다.

미확인 영역은 `execution/ws_events.py` 본문, `market_regime/providers/` 내부 판정 로직, `strategies/` 엔진 상세, `backtesting/engine.py` 수치 정확도, `batch_controller.py`·긴급청산 전체 경로, Qt 위젯 초기화 순서 의존성이다. 아래 Findings는 확인한 범위에서만 단정한다.

## 4. Findings

### [ISSUE-001] 매도 사전검증이 거래소 최소주문금액을 무시하고 기준가 0이면 검사를 통과시킨다

- 위치: `upbit_autotrader/controllers/trading_parts/execution/validation.py:67-79` / 함수 `_validate_live_order_request` / 호출자 `execution/buy_flow.py`, `execution/sell_flow.py`, `ui_parts/order_ticket_ops.py`
- 심각도 및 우선순위: Medium / 1순위
- 신뢰도: Confirmed
- 문제 및 발생 조건: 매수는 `orders/chance` 응답의 `market.bid.min_total`을 읽어 비교하는데(`_extract_min_total`), 매도는 하드코딩 5000원을 쓰고 추정치(`qty × ref_price`)가 0 이하면 검사를 건너뛴다. 티켓 매도에서 현재가 조회가 실패하면 `ref_price`가 0이 되어(`order_ticket_ops.py:291-310`, `_ticket_ref_price`가 0 반환) 먼지(dust) 매도가 검증 없이 거래소로 나간다.
- 실제 영향: 자금 손실이 아니라 주문 거절·로그 소음이다. 서버가 막아주므로 체결되지는 않지만, 자동매매·티켓·퀵버튼이 공유하는 게이트의 비대칭이라 발생 빈도가 높다.
- 코드·테스트 근거: `validation.py:70-71` 매수 분기 vs `76-79` 매도 분기. 매도 분기에 `chance`의 ask 측 `min_total`을 읽는 코드가 없다. 관련 테스트(`test_order_stability.py` 등)는 매수 하한 위주로 커버한다.
- 반증 검토 및 보호 장치: 거래소 서버가 최종적으로 거절하므로 오체결로 이어지지 않는다. `chance` 호출 실패 시 검증을 통과시키는 fail-open(`52-61`)은 별도 판단이다.
- 호출 관계 및 영향 범위: 자동매도·부분익절·티켓·행 퀵버튼 전부 같은 함수를 쓰므로 수정 1건으로 전 경로가 고쳐진다.
- 권장 수정 방향: 매도 분기도 `chance` 응답의 ask 측 `min_total`을 읽도록 `_extract_min_total(chance, "ask", ...)`을 사용하고, 추정치 계산이 불가능하면(0 이하) 차단하거나 경고 후 차단하도록 바꾼다.
- 회귀 테스트: 입력 조건은 (a) ask `min_total`=5000인 chance에 4999원 상당 매도 → 차단 기대, (b) `ref_price`=0인 티켓 매도 → 차단 또는 명시 경고 기대, (c) 정상 금액 → 통과 기대이다.

### [ISSUE-002] 주문 호출 예외 경로에서 pending을 무조건 청산해 실주문이 고아가 될 수 있다

- 위치: `upbit_autotrader/controllers/trading_parts/execution/sell_flow.py:89-92` / 함수 `execute_sell` (매수 측 `buy_flow.py`의 대응 경로는 이번 감사에서 미확인)
- 심각도 및 우선순위: Medium / 1순위
- 신뢰도: Confirmed(구체적 실행 경로 확인, 발현에는 응답 유실 레이스가 필요)
- 문제 및 발생 조건: `_place_sell_order` 내부의 확인-우선(`confirm-first`) 재발행이 두 번 다 예외로 끝나면 예외가 `execute_sell`까지 올라오고, `except` 블록이 `clear_pending(ticker, side="SELL")`을 무조건 실행한다. 두 번의 시도 사이에 거래소가 주문을 접수했는데 응답만 유실된 경우, 살아 있는 실주문이 pending 추적에서 빠진다.
- 실제 영향: 고아 주문은 주기 리컨실(10초) 대상에서 제외되고 수동검토큐에도 안 올라가며, 다음 시작 시 자동 복구(`_recover_exchange_open_orders`) 때까지 방치된다. 발현 조건이 좁지만 방향이 자금 직결이다.
- 코드·테스트 근거: `placement.py:261-308`의 `_create_order_confirm_first`는 1차 실패 후 identifier 조회 → 없으면 같은 identifier로 1회 재발행하고, 그래도 실패하면 예외를 올린다. `sell_flow.py:89-92`는 그 예외를 받아 pending만 지운다. `reconcile.py:117-173`은 pending 목록 기준으로만 돌므로 지워진 주문은 못 본다.
- 반증 검토 및 보호 장치: identifier 멱등키로 중복 발행을 막으므로 2중 주문은 아니다. 시작 시 전수 재조회가 최후 안전망이다. 테스트는 정상 체결·취소 경로 위주이며 이중 응답-유실 주입 테스트는 없다.
- 호출 관계 및 영향 범위: `execute_sell`·`_execute_partial_sell`이 같은 패턴을 공유한다. 매수 측도 동일 구조일 가능성이 높아 함께 점검이 필요하다.
- 권장 수정 방향: 예외 블록에서 무조건 청산하지 말고 identifier로 1회 더 조회한 뒤, 찾으면 pending을 유지하고 리컨실에 맡기고, 못 찾았을 때만 수동검토큐에 등록한다.
- 회귀 테스트: 발주 함수가 2회 연속 예외를 던지되 2번째 시도 전에 거래소에 동일 identifier 주문이 존재하는 조건 → pending 유지 또는 수동검토 등록 기대, 무조건 청산 금지이다.

### [ISSUE-003] 복구 저장 OFF로 종료하면 수동검토큐·고아 이벤트·TWAP 계획이 버려진다

- 위치: `upbit_autotrader/controllers/trading_parts/lifecycle_ops.py:178-227` / 함수 `_persist_reconciliation_state`, `_load_reconciliation_state`
- 심각도 및 우선순위: Medium / 2순위
- 신뢰도: Confirmed
- 문제 및 발생 조건: `persist_reconciliation_state`가 OFF이면 종료 시(`force=True`) 최소 pending만 저장하고 수동검토큐·고아·예약금·TWAP은 빈 값으로 저장한다. 다음 시작 때도 OFF이면 pending만 복원하고 나머지는 복원하지 않는다.
- 실제 영향: 운영 메타데이터 유실이다. 거래소 실주문은 시작 시 `_recover_exchange_open_orders`로 다시 수동검토에 오르므로 자금이 증발하지는 않는다. 다만 타임아웃 사유·수동검토 맥락·TWAP 잔여 계획은 사라진다.
- 코드·테스트 근거: `lifecycle_ops.py:183-197`(최소 저장), `207-227`(OFF 시 pending만 복원). 기본값은 ON(`core/config.py`의 `DEFAULT_PERSIST_RECONCILIATION_STATE`, 부트스트랩 63행)이라 사용자가 끄지 않으면 맞지 않는다.
- 반증 검토 및 보호 장치: 시작 시 전수 재조회가 실주문 세트를 복원한다. 페이퍼 모드는 제외된다.
- 호출 관계 및 영향 범위: `closeEvent` → `_persist_reconciliation_state(force=True)` → 다음 시작 `_load_reconciliation_state`로 이어진다.
- 권장 수정 방향: OFF의 의미를 바꾸지 않더라도 종료 시점에 한해 수동검토큐까지 포함하는 `force` 저장을 하거나, OFF 종료 시 사용자에게 검토큐가 버려짐을 명시 경고한다.
- 회귀 테스트: OFF 상태에서 수동검토 1건·TWAP 계획 1건을 두고 종료 저장 후 재시작 로드 → 현재 동작은 둘 다 소실(버그 확인용), 수정 후에는 보존 또는 명시 경고 기대이다.

### [ISSUE-004] 세션 불일치 비터미널 pending이 재스케줄 없이 10초 리컨실에만 의존한다

- 위치: `upbit_autotrader/controllers/trading_parts/execution/buy_flow.py:245-255` / 함수 `check_buy_execution` (매도 측은 이번 감사에서 원문 미확인)
- 심각도 및 우선순위: Low / 3순위 이후
- 신뢰도: Confirmed
- 문제 및 발생 조건: `session_id`가 바뀌었는데 주문 상태가 터미널(`done`/`cancel`)이 아니면 그냥 `return`한다. 2초 `singleShot` 체인이 끊기고, 다음 조치는 10초 주기 리컨실이 맡는다.
- 실제 영향: 체결 확인이 최대 한 주기 늦어진다. 세션 전환(재시작·수동 중단 후 시작) 직후에만 해당하고 자금 오작동은 아니다.
- 코드·테스트 근거: `buy_flow.py:245-255`. 리컨실 주기는 `core/config.py:270` 10초이다.
- 반증 검토 및 보호 장치: `_resolve_timeout_pending`·수동검토 경로가 살아 있고, 상태가 터미널이면 세션 불일치 처리가 동작한다.
- 호출 관계 및 영향 범위: 매수 확인 체인 한정. 매도 측 동일 패턴 여부는 미확인이라 단정하지 않는다.
- 권장 수정 방향: 비터미널 세션 불일치에도 리컨실 즉시 1회 호출(`_reconcile_pending_orders(force=False)`)을 걸어 지연을 없앤다.
- 회귀 테스트: 구 세션 pending + 상태 `wait` 조건 → 즉시 리컨실 호출 1회 기대이다.

### [ISSUE-005] (2026-12-30 정정: 오탐 — 코드 변경 없음)

- 위치: `upbit_autotrader/controllers/trading_parts/signal_ops.py:99-137` / 함수 `_evaluate_stale_sell_only`, 호출 `app/runtime_ops.py:113-120`
- 심각도 및 우선순위: 해당 없음(오탐으로 철회)
- 신뢰도: 철회 — 함수명·주석("손절 전용")만 보고 단정했으나, 실제 호출 대상인 `_check_sell_condition`은 손절·보유시간 청산·전략 청산·분할익절·트레일링스탑을 모두 평가하는 전체 매도 조건 함수이다. stale 구간 1회 REST 평가에도 익절·트레일링이 포함되므로 "익절 방치" 문제는 존재하지 않는다.
- 정정 근거: `_evaluate_stale_sell_only` 본문이 종목마다 `_check_sell_condition(self, ticker, price, info)`을 그대로 호출하며, 해당 함수는 분할익절(`PARTIAL_TAKE_PROFIT`)·트레일링스탑·전략 청산을 포함한다.
- 교훈: 함수명·주석이 아닌 실제 호출 함수의 분기를 끝까지 확인할 것. 본 보고의 1·7·9절에서 이 항목을 1순위에서 제외한다.

### [ISSUE-006] 페이퍼 체결이 즉시·전량이라 실전 pending·부분체결과 다르다

- 위치: `upbit_autotrader/services/paper_order_service.py:46-94` / 함수 `place_buy_market`, `place_sell_market`
- 심각도 및 우선순위: Medium / 구조 개선
- 신뢰도: Confirmed
- 문제 및 발생 조건: 페이퍼는 슬리피지 적용가로 즉시 `state=done` 전량 체결한다. 실전은 지정가·최유리에서 부분체결·대기·취소 잔여가 발생하고 pending·리컨실·수동검토를 탄다.
- 실제 영향: 페이퍼에서 검증한 전략·리스크·TWAP 거동이 실전에서 달라진다. 자금 손실이 아니라 테스트 충실도 문제이다.
- 코드·테스트 근거: 페이퍼 `state=done` 고정, `executed_volume` 전량. 실전 `check_buy_execution`의 `terminal_with_fill`·취소 잔여 분기(`buy_flow.py:234`, `257`, `383`)와 대조된다.
- 반증 검토 및 보호 장치: 페이퍼는 잔고·수수료·슬리피지를 반영하므로 1차 검증 용도로는 유효하다.
- 호출 관계 및 영향 범위: `_place_buy_order`·`_place_sell_order`의 페이퍼 분기 전체.
- 권장 수정 방향: 페이퍼에 부분체결·지연 체결 옵션을 넣기보다, 먼저 페이퍼 한계를 README·리포트에 명시하고 부분체결 시뮬레이션을 선택 옵션으로 추가한다.
- 회귀 테스트: 부분체결 옵션 ON 페이퍼 매수 → `done`이 아닌 분할 체결 기록과 잔여 처리 기대이다.

### [ISSUE-007] 예약금-잔고 검사에 좁은 TOCTOU 창이 남아 있다

- 위치: `upbit_autotrader/controllers/trading_parts/account_ops.py:128-184` / 함수 `_refresh_cached_balance`, `_reserve_krw_for_buy`
- 심각도 및 우선순위: Low / 구조 개선
- 신뢰도: Likely
- 문제 및 발생 조건: 주문 직전 잔고를 최대 5초 TTL로 재조회한 뒤 예약금을 잡는다. 조회와 예약 사이에 다른 예약이 끼면 초과 예약이 가능하다.
- 실제 영향: 초과 발주로 이어져도 거래소가 최종 거절하므로 자금 손실은 아니다. 과다예약 방지는 종목당 단일 슬롯(`existing > 0` 거부)으로 1차 막혀 있다.
- 코드·테스트 근거: `account_ops.py:139-142`(TTL), `170-182`(검사 후 예약). 완화 근거로 대부분의 주문·타이머 콜백이 Qt 시그널 경유 GUI 스레드에서 직렬 실행된다(`price_thread`는 시그널만 emit, `price_thread.py:42-64`).
- 반증 검토 및 보호 장치: 종목당 1예약 제한, 잔액-예약 차감(`_get_available_krw`), 거래소 최종 거절이 겹겹이 있다. 실제 동시 실행을 재현하지는 못했다.
- 호출 관계 및 영향 범위: `execute_buy`·TWAP 슬라이스·티켓 매수가 공유한다.
- 권장 수정 방향: 예약을 비교-설정(CAS) 형태로 묶거나, 예약 실패 시 잔고 캐시를 무효화하고 1회 재시도한다.
- 회귀 테스트: 동일 종목 동시 예약 2건 → 1건만 성공 기대(이미 테스트가 있을 수 있어 추가 전 기존 커버 확인 필요)이다.

### [ISSUE-008] 알림 전송 실패가 조용히 사라지고 관측 수단이 없다

- 위치: `upbit_autotrader/notifications/notifiers.py:65-109`(Discord), `156-181`(Telegram)
- 심각도 및 우선순위: Low / 구조 개선
- 신뢰도: Confirmed
- 문제 및 발생 조건: Discord `send`는 큐 적재 성공만 반환하고 실제 도달을 보장하지 않는다고 주석에 명시되어 있다. Telegram `send`는 큐가 무제한이라 워커가 멈추면 쌓이기만 한다. 실패는 `logging.warning` 한 줄뿐이라 운영자가 체결 알림 누락을 모른다.
- 실제 영향: 매매 자체가 아니라 운영 가시성 문제이다. 점검이나 장애 알림을 놓칠 수 있다.
- 코드·테스트 근거: `notifiers.py:89`(적재만 보장), `149`(무제한 큐), Telegram 타임아웃 5초(`169`)·Discord 10초(`80`)는 걸려 있어 스레드 고착은 아니다.
- 반증 검토 및 보호 장치: 워커 스레드가 데몬·타임아웃付き라 앱을 멈추지는 않는다. 핵심 주문 흐름은 알림 실패와 무관하게 진행된다.
- 호출 관계 및 영향 범위: 체결·에러 알림 전체. `notify_buy` 호출부(`buy_flow.py:359-364`)는 예외를 삼킨다.
- 권장 수정 방향: 실패 카운터·주기 로그·UI 상태 표시 중 하나를 붙이고, Telegram 큐에 상한을 둔다.
- 회귀 테스트: 웹훅 URL 불능 + 전송 3회 → 실패 카운터 3 또는 UI 경고 1회 기대이다.

## 5. Potential Functional Gaps — 확인된 공백, 가능성 높은 공백, 검증 필요 가설

확인된 공백이다. 매도 TWAP가 미구현이다. `sell_flow.py:52-53`에서 실행 계획이 `twap_market`이면 "현재 단일 시장가로 실행" 로그만 남기고 단일 시장가로 나간다. 매수 TWAP(`twap.py`)와 비대칭이며 UI·설정에 TWAP가 매수·매도 공통처럼 보인다면 기대와 다르다.

가능성 높은 공백이다. 지정가 티켓 주문이 차단된다(`order_ticket_ops.py:373-380`). README도 "지정가 티켓 미지원"을 명시하므로 문서와 코드는 일치하고, 주문 검증(`order/test`)만 가능한 구조다. 공백이라기보다 완결성 선택에 가깝다.

검증 필요 가설이며 결함으로 단정하지 않는다. 첫째, 레짐 스레드 장기 장애 시 중립값 고정이 조용히 이어질 가능성이다. 스레드 내 예외는 로그만 남기고(`market_regime_thread.py:50-51`) 다음 주기에 재시도하므로, 외부 API 장기 장애가 조용한 중립 운용으로 이어지는지는 이번 감사에서 실행으로 확인하지 못했다. 둘째, 배치 일괄매도·긴급청산 전체 경로의 예외 시 pending 정합성이다. 해당 모듈 본문을 끝까지 읽지 않아 가설로만 둔다.

## 6. Documentation Mismatches

실제 불일치 1건이었으나 2026-12-30 조치에서 수정했다. README가 `PySide6 == 6.12.0`이라 적혀 있었는데 `requirements.txt`는 `PySide6==6.12.1` 핀이었다. README를 6.12.1로 고쳤다.

일치하는 것으로 확인한 항목이다. DPAPI Windows 전용이라는 README 76행 설명은 `services/security.py`의 비Windows `DPAPIError` 처리, `settings_store.py`의 키 유실 방지 저장과 일치한다. 주문티켓 지정가 미지원은 README 63행과 `order_ticket_ops.py:373-380`이 일치한다. 트레이 최소화 종료 동작은 README 65행과 `runtime_ops.py:134-142`의 `closeEvent`가 일치한다.

## 7. Recommended Fix Plan — 즉시 수정 / 안정성 개선 / 구조 개선, 의존 순서와 예상 난이도

즉시 수정(동작 변경 작고 효과 큼)이다. [ISSUE-001] 매도 `min_total` 대칭화(소, 1개 함수), [ISSUE-002] 예외 경로 orphan 처리(소, 매수·매도·분할매도·TWAP 슬라이스 경로 함께), [ISSUE-003] OFF 종료 시 전체 스냅샷 저장·복원(소) 순이다. 서로 의존이 없어 병렬 가능하다.

안정성 개선(다음 릴리스)이다. [ISSUE-004] 세션 불일치 즉시 리컨실(소), [ISSUE-007] 예약금 재조회 1회(소), [ISSUE-008] 알림 관측성(소) 순이다. 모두 기존 테스트가 깨질 가능성이 낮다.

구조 개선(시간을 두고)이다. [ISSUE-006] 페이퍼 부분체결 옵션(중), 매도 TWAP(중, 실행 모델 합의 선행) 순이다. ([ISSUE-005]는 오탐으로 제외.)

## 8. Test Recommendations — 단위·통합·E2E·동시성·플랫폼별 테스트 중 필요한 항목

단위 테스트가 필요한 항목이다. 매도 `min_total` 대칭(ask chance·0원 추정·정상 3케이스), 예외 경로 orphan(identifier 조회 후 유지·수동검토 등록), 세션 불일치 즉시 리컨실 호출, OFF 종료 저장·복원 범위(pending만 vs 전체)이다. 기존 `test_order_stability.py`·`test_audit_phase3.py` 옆에 두면 된다.

통합 테스트가 필요한 항목이다. stale 1회성 평가에서 손절·익절 분기, TWAP 잔여 계획 재시작 이어받기(`_resume_restored_twap_plans`), 시작 시 거래소 전수 복구와 pending 병합이다. 네트워크는 전부 mock으로 하고 상태 전이·큐 내용을 assert한다.

E2E·플랫폼 테스트는 실GUI 기동 없이 어렵다. 권장 범위는 paper 모드 종단(발주→체결 기록→리포트) 자동화와 비Windows 저장 경로(DPAPI 불가 시 키 유실 경고 노출) 확인이다. 5건 스킵 중인 테스트가 GUI 의존인지 이번 감사에서 사유를 확정하지 못했으므로, 스킵 사유 라벨링부터 정리할 것을 권장한다.

동시성 테스트는 과도한 멀티스레드 시나리오보다 Qt 시그널 직렬화 가정에 대한 테스트가 맞다. 예약 이중 획득 시도, 리컨실 타이머와 `singleShot` 확인 체인의 중복 실행, 가격 스레드 재시작 중 `set_coins` 호출(`price_thread.py:70-74`) 3건이면 충분하다.

## 9. Final Assessment — 기능 정확성, 안정성, 데이터 무결성, 오류 복구, 호환성, 테스트 신뢰도를 근거와 함께 평가

기능 정확성은 양호하다. 주문 검증·방향별 pending 슬롯(실행 확인 결과 BUY pending이 SELL을 막지 않음)·chance 게이트·티켓 확인 게이트가 실제로 이어져 있고, 370건 테스트가 뒷받침한다. [ISSUE-001]의 매수·매도 비대칭이 수정 전 정확성을 깎는 요인이었다.

안정성은 보통 이상이다. 가격 스레드 WebSocket→REST 폴백, 스레드 종료 대기(`wait(2000)`), 시작 초기화 실패 시 동기 폴백, 10초 리컨실·90초 stale 타임아웃이 겹겹이 있다. [ISSUE-002]의 고아 가능성과 [ISSUE-004]의 확인 지연이 남는다.

데이터 무결성은 양호하다. JSON 저장은 전부 원자 저장이고 히스토리 flush 실패 시 dirty 유지·재시도(`history_controller.py:178-197`)가 있다. 설정 로드는 컨트롤러 try/except(`settings_controller.py:63-122`)라 손상 파일에 앱이 죽지 않는다. [ISSUE-003]의 OFF 유실만 예외다.

오류 복구는 보통이다. 시작 시 거래소 전수 복구·pending 재조회·수동검토 이관이 있고 종료 시 강제 영속화가 있다. 복구 과정에서 dropped되는 메타데이터([ISSUE-003])와 세션 전환 지연([ISSUE-004])이 약점이다.

호환성은 양호하다. DPAPI 비Windows 분기, `os.startfile`→`open`→`xdg-open` 폴백(`ui/file_opener.py:15-26`), 고정 바이너리만 쓰는 subprocess 사용이라 주입 우려가 없다. SQL·셸 조합·사용자 경로 연결이 없어 주입면이 좁다. 비밀정보는 메모리 평문 보관 외에 로그 유출 징후가 없다.

테스트 신뢰도는 보통이다. 통과율은 높지만 실전 편차([ISSUE-006])·GUI 스킵 5건·응답 유실 주입 부재가 신뢰 상한을 누른다.

가장 먼저 수정할 문제 3개는 [ISSUE-001](매도 하한 비대칭, 빈번·수정 소), [ISSUE-002](고아 주문, 자금 직결·수정 소), [ISSUE-003](OFF 종료 유실, 수정 소)이다.

## 10. Follow-up Actions (2026-12-30) — 본 감사 지적 조치 현황

[ISSUE-001] 매도 `min_total`을 ask 측 값으로 읽고 기준가 0이면 차단한다(`execution/validation.py`). 회귀 테스트 3건(`tests/test_audit_followup_fixes.py`).

[ISSUE-002] 발주 예외 시 identifier로 거래소를 먼저 조회한다. 있으면 pending을 유지해 리컨실에 맡기고, 없으면 수동검토큐에 등록한다(`order_api/placement.py` `_recover_uncertain_order`, 매수·매도·분할매도·TWAP 슬라이스 경로 적용). 구형 오버라이드와 호환되도록 identifier 전달은 지원하는 시그니처에만 한다. 회귀 테스트 3건.

[ISSUE-003] 복구 저장 OFF여도 종료 시점에는 전체 스냅샷을 저장하고, 다음 시작 때 pending·수동검토큐·TWAP 계획·예약금을 함께 복원한다(`lifecycle_ops.py`). 기존 OFF 관련 테스트 3건은 그대로 통과한다. 회귀 테스트 2건.

[ISSUE-004] 비터미널 세션 불일치 시 주기 리컨실을 기다리지 않고 즉시 1회 재조회한다(매수·매도·분할매도 확인 체인). 회귀 테스트 1건.

[ISSUE-005] 오탐으로 철회했다. 코드 변경 없음(본 절 상단 정정 참조).

[ISSUE-006] 부분체결 시뮬레이션은 넣지 않고, 페이퍼 한계(즉시·전량 체결)를 README와 시작 시 경고 로그에 명시했다(`session_ops.py`, README 254행).

[ISSUE-007] 예약금 부족 판정 시 잔고 캐시를 무효화하고 1회만 재조회한다(`account_ops.py`). 회귀 테스트 1건.

[ISSUE-008] Discord/Telegram 전송 실패 카운터·마지막 오류 조회(`stats()`), Telegram 큐 상한 100을 넣었다(`notifications/notifiers.py`). 회귀 테스트 2건.

매도 TWAP(기능 공백 G-1 해소)를 새로 구현했다. 매수 TWAP와 대칭되는 `_start_twap_sell`·`_run_next_twap_sell_slice`·`_schedule_next_twap_sell_slice`(5000원 미만 조각 스킵 포함), 종료 확인 후 다음 조각 스케줄, 재시작 이어받기, 영속화(`twap_sell_plans` 키, 구 저장 파일과 호환)를 포함한다. 회귀 테스트 5건.

문서는 README(PySide6 핀·페이퍼 한계·매도 TWAP·공식 API 최우선 반영), `AGENTS.md`·`CLAUDE.md`·`GEMINI.md`(공식 API 규격 변경 최우선 원칙), 본 보고서(ISSUE-005 정정·본 절)를 고쳤다. 검증은 전체 테스트 370건 통과·5건 스킵, `pyright`·`ruff check` 통과 후 커밋·푸시했다.
