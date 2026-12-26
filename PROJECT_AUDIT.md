# Upbit Pro Algo-Trader — 기능 및 런타임 안정성 감사 보고서

- 기준일: 2026-12-26 (UTC)
- 대상: `C:\twbeatles-repos\upbit-autotrader` (Windows, Python 3.15 ARM64 환경에서 감사)
- 원칙: 제품 코드는 수정하지 않고 보고서만 작성함. 운영 데이터를 바꾸지 않았고, 감사에 불필요한 패키지를 설치하지 않았음.
- 판단 기준: Confirmed(재현 테스트 또는 구체적 실행 경로로 확인), Likely(코드 근거는 강하나 실행·재현에 제약),
  Speculative(가설, 별도 분리). 심각도는 Critical / High / Medium / Low.

## 1. Executive Summary — 전체 상태·위험도·중요 문제

전체적으로 주문·리스크·레짐·복구 파이프라인이 실제로 이어져 있고,
전체 테스트 280개 통과·5개 스킵, pyright 오류 0건으로 기본 체력은 양호하다.
치명적(Critical: 자금 유실·대규모 장애로 직결되는 확정 결함)은 확인되지 않았다.

다만 청산(exit) 경로를 막을 수 있는 두 가지 구조적 문제가 확인됐다.
첫째, 종목당 pending 슬롯이 하나라 매수 대기 중에 같은 종목 매도(손절·익절·긴급청산)가 차단된다.
둘째, 가격 피드가 멈추면 신규 진입뿐 아니라 청산 판단 자체가 동결되고, 스레드 재시작도 1회만 시도된다.
두 문제 모두 손실이 커지는 방향으로만 작동할 수 있어 우선순위가 가장 높다.
그다음으로 수동 주문(티켓·행 퀵버튼·긴급청산 일부)이 자동매매 경로와 달리
`orders/chance` 사전검증을 우회한다는 점이 확인됐다. 거래소 거부로 귀결되는 수준이지만,
최소주문금액·거래중지 마켓 같은 실패를 사전에 걸러내지 못한다.

데이터 손상 가능성은 낮다. JSON 영속화는 원자적 쓰기(`tmp` + `os.replace`)를 공유 헬퍼로 통일했고,
재시작 복구·수동검토 큐·주문 라이프사이클 로그가 갖춰져 있다.
예외는 리포트·CSV 같은 비원자 저장, 고정 파일명 덮어쓰기, 복구 저장 OFF 설정 같은 가장자리 경로다.

| ID | 심각도 | 신뢰도 | 한 줄 요약 |
|---|---|---|---|
| ISSUE-002 | High | Confirmed | 단일 pending 슬롯이 같은 종목 매도를 막음 |
| ISSUE-005 | High | Confirmed | 피드 stale 시 청산 판단 동결, 재시작 1회 |
| ISSUE-001 | Medium | Confirmed | 티켓·퀵주문이 chance 사전검증 우회 |
| ISSUE-003 | Medium | Confirmed | 수동검토 해제가 pending을 남김 |
| ISSUE-004 | Medium | Confirmed/Likely | 복구 저장 OFF·비정상 종료 시 상태 소실 |
| ISSUE-006 | Medium | Confirmed | 레짐 fail-closed가 일부 요소만 검사 |
| ISSUE-007 | Medium | Confirmed | TWAP 슬라이스 검증·영속화 공백 |
| ISSUE-008 | Medium | Confirmed | 예약금 덮어쓰기·캐시 잔고 기반 과다예약 |
| ISSUE-009 | Medium | Likely | 주문 재시도 멱등성 한계 |
| ISSUE-010 | Medium | Confirmed | 지표 WS 종료 누락·스레드 재시작 경합 |
| ISSUE-011 | Medium | Confirmed | 시작 시 UI 스레드 동기 네트워크 |
| ISSUE-012 | Low | Confirmed | CWD 상대경로·고정 리포트명·CSV 비원자 |
| ISSUE-013 | Low | Confirmed | Discord 웹훅 평문 저장 |

## 2. Project Understanding — 목적·구조·실행 흐름·저장·의존성

이 프로젝트는 업비트 OpenAPI 기반 24시간 퀀트 자동매매 데스크톱 앱이다.
진입점은 [upbit_trader.py](/C:/twbeatles-repos/upbit-autotrader/upbit_trader.py) 한 줄이며,
실체는 `UpbitProTrader` 파사드([trader.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/app/trader.py:38))와
컨트롤러 파사드(`trading_controller.py`, `ui_controller.py` 등)다.
실제 로직은 `controllers/trading_parts/`(주문·체결·리스크·신호·수명주기),
`controllers/ui_parts/`(티켓·행버튼·고급탭), `services/upbit/*`(네이티브 REST),
`runtime/*(QThread)`, `market_regime/`, `risk/`, `execution/`,
`strategies/`, `services/paper_order_service.py`에 나뉘어 있다.

핵심 흐름은 입력 → 검증 → 핵심 로직 → 상태 변경 → 외부 반영 → 결과·오류 처리 순이다.
자동매수는 `on_price_update`(Signal) → `_check_buy/sell_condition` → 리스크·레짐·호가 가드 →
`_validate_live_order_request` → `_reserve_krw_for_buy` → `_place_*_order` →
`mark_pending` + `transition_pending(wait)` + `_mark_reconciliation_dirty` →
`QTimer.singleShot(2000)` 폴링(`check_buy/sell_execution`) → 체결 반영·`add_trade_record` →
디바운스 저장(`HISTORY_FLUSH_DEBOUNCE_MS` 1000ms)이다.
수동 주문은 티켓·행버튼·일괄·긴급청산에서 같은 `_place_*`로 합류하지만,
사전검증 호출 여부가 경로마다 다르다(ISSUE-001).

상태 저장은 전부 CWD 상대경로 JSON이다.
`upbit_settings.json`(v2, API 키만 DPAPI 암호화),
`trade_history.json`(디바운스 + `write_json_atomic`),
`reconciliation_state.json`(dirty 플래그 + 5초 주기·종료 시 강제 저장),
`strategy_performance.json`(원자 저장),
`logs/order_lifecycle.jsonl`(append)이다.
외부 의존성은 업비트 REST·WebSocket(public/private/info), Alternative Fear & Greed,
ETF 플로우(기본 OFF), Discord 웹훅, OS별 파일 열기다.
신규 안전 기능은 기본 OFF(레짐 필터·fail-closed·호가 가드·TWAP·메타 신호)라서,
기본값 상태의 앱은 레거시 목표가·리스크 한도 중심으로 동작한다.

## 3. Audit Coverage & Limitations — 확인 범위·도구·한계

CodeGraph MCP(`codegraph_explore`)를 우선 사용해 진입점, 주문 배치, 검증,
pending 라이프사이클, reconciliation, 설정·DPAPI, 가격·레짐 스레드, 재시도·레이트리밋,
원자 저장, 매수·매도 플로우, TWAP, WebSocket, 티켓·행버튼을 추적했다.
인덱스가 `price_updated` 같은 Signal 이름 일부를 찾지 못한 구간은
`muse.search`와 `muse.read_file`로 직접 교차 검증했다.
대체 분석 방법을 쓴 위치는 본문에 밝혀 둔다(예: Signal 연결은 `runtime_ops.py` 직접 확인).

실행한 검증은 다음과 같다. 수치는 pytest 자체 요약줄을 그대로 인용한다.

```text
23 passed in 6.10s
```

```text
25 passed in 1.04s
```

```text
280 passed, 5 skipped, 1 warning in 3.64s
```

```text
0 errors, 0 warnings, 0 informations
```

차례로 주문 안정성·주문 플로우·복구·실행모델 4종,
레짐·리스크·포지션사이징·호가·가격스레드·보안·문서가드 8종,
전체 스위트, pyright 결과다.
(PowerShell이 pytest의 stderr 경고를 NativeCommandError로 감쌌지만,
pytest 요약줄 기준으로는 전부 통과다.)

미확인 영역은 실제 업비트 실주문(키·자금이 없어 미수행),
GUI 수동 조작, `kill -9` 크래시 재현, macOS·Linux 실행,
장시간 소크·부하·동시성 soak이다.
따라서 재시도 중복주문 같은 교환기 의존 이슈는 Likely로만 판단했다.
기존 `PROJECT_AUDIT.md`·`PROJECT_AUDIT_BUILD.md` 잔재는 근거로 쓰지 않았다.
`AGENTS.md`는 저장소에 존재하지 않아 `CLAUDE.md`·`GEMINI.md`·`README.md`·
설정·스펙(`specs/001-ui-ux-overhaul/followups.md`,
`IMPLEMENTATION_GAP_REVIEW_2026-04-27.md`,
`PYUPBIT_DEPENDENCY_REVIEW.md`)을 기준으로 삼았다.

## 4. Findings

### [ISSUE-001] 수동 주문 경로가 `orders/chance` 사전검증을 우회함

- 위치: [order_ticket_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/ui_parts/order_ticket_ops.py:306)
  `submit_ticket_order` / [row_action_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/ui_parts/row_action_ops.py:69)
  `row_quick_buy`·`row_quick_sell` / [placement.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/order_api/placement.py:15)
  `_place_buy_order`·`_place_sell_order`
- 심각도 및 우선순위: Medium / 높음(사용자 자금이 직접 오가는 수동 경로라 수정 우선순위는 높음)
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  자동매수는 [buy_flow.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/execution/buy_flow.py:114)와
  [sell_flow.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/execution/sell_flow.py:54)에서
  `_validate_live_order_request`를 호출하지만,
  티켓은 종목·금액 양수 여부와 지정가 차단만 확인하고 곧바로 `_place_*`를 호출한다.
  행 퀵버튼도 같은 티켓 함수로 위임하므로 동일하다. 배치 매수는 검증한다
  ([batch_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/batch_parts/batch_ops.py:232)).
- 실제 영향:
  최소주문금액 미달·거래중지 마켓·미지원 주문타입이 클라이언트에서 걸러지지 않고 거래소까지 간다.
  실패 응답에는 `uuid`가 없어 pending이 남지 않으므로 유령 pending은 생기지 않지만,
  사용자는 거부 후에야 이유를 알게 된다. 매도 추정가(`qty × ref_price`) 검사도 건너뛴다.
- 코드·테스트 근거:
  `submit_ticket_order` 306~343행에 검증 호출이 없고,
  `placement.py` 15~93행에도 검증 호출이 없다.
  `validation.py` 52~81행의 마켓상태·`min_total`·주문타입 검사는 자동·배치 경로에서만 탄다.
  기존 테스트는 티켓 버튼 활성 상태 위주라 이 분기를 보호하지 않는다.
- 반증 검토 및 보호 장치:
  거래소 최종 거부가 있어 자금 집행으로 이어지지는 않는다.
  지정가 티켓은 버튼 비활성화 + 명시적 차단 메시지로 막힌다.
  그러나 최소금액·마켓상태는 보호 장치가 없다.
- 호출 관계 및 영향 범위:
  티켓·행버튼·(최유리 포함) 모든 수동 단건 주문이 영향권이다.
  자동매매·배치 매수에는 영향이 없다.
- 권장 수정 방향:
  `submit_ticket_order` 진입점에서 매수면 `notional_krw=amount`,
  매도면 `qty=amount, ref_price=현재가`로 같은 validator를 호출하고,
  실패 시 상태 라벨에 사유를 표시한다. `order/test` dry-run과는 별개로 유지한다.
- 회귀 테스트:
  모의 chance에서 `market.state=suspended`·`min_total=6000`·금액 5000원을 티켓 함수에 넣으면
  주문 API 호출 없이 `False`와 사유 문자열이 반환돼야 한다.

### [ISSUE-002] 종목당 pending 1슬롯이 같은 종목 매도(손절)를 막음

- 위치: [order_service.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/services/order_service.py:28)
  `pending_orders: Dict[ticker, ...]` / [buy_flow.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/execution/buy_flow.py:42)
  / [sell_flow.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/execution/sell_flow.py:33)
  / [batch_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/batch_parts/batch_ops.py:359)
- 심각도 및 우선순위: High / 최우선
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  pending은 종목 키 1개라 매수·매도 방향을 가리지 않고 `has_pending`이면 전부 차단된다.
  매수 주문이 `wait`에 머무는 동안 같은 종목의 손절·익절·긴급청산이 모두 건너뛰어진다.
  긴급청산은 명시적으로 스킵 로그만 남긴다.
- 실제 영향:
  체결 지연·거래소 점검·타임아웃 상황에서 청산이 최대 `PENDING_STALE_TIMEOUT_SEC`(90초) 이상 늦어질 수 있다.
  급락장에서 손실이 커지는 방향이다. 폴링(`check_*_execution`)이 해소하면 풀리므로 영구 교착은 아니다.
- 코드·테스트 근거:
  `mark_pending` 37~69행이 종목 키로 덮어쓰고,
  매수·매도·긴급청산 진입부가 방향 구분 없이 차단한다.
  `test_order_stability.py`의 `clear_pending_if_uuid` 테스트는 오삭제 방지만 보호하고,
  반대방향 차단 자체는 의도된 동작으로 굳어 있다.
- 반증 검토 및 보호 장치:
  동일 종목 중복 매수를 막는 원래 목적은 정당하다.
  타임아웃 해소(`_resolve_timeout_pending` → 취소·재조회·수동검토)가 있어 영구 잠금은 아니다.
  그러나 해소까지 청산이 막힌다는 점은 보호 장치가 커버하지 않는다.
- 호출 관계 및 영향 범위:
  자동매수·자동매도·부분익절·TWAP·외부주문·긴급청산 전부 같은 슬롯을 공유한다.
  보유 종목이 많은 계좌일수록 한 종목 교착의 파급이 크다.
- 권장 수정 방향:
  슬롯을 `(ticker, side)`로 분리하거나, 최소한 SELL 계열은 BUY pending과 별개로 허용한다.
  부분체결 잔량과 예약금 귀속을 방향별로 나누는 작업이 선행돼야 한다.
- 회귀 테스트:
  BUY pending이 있는 종목에 시장가 매도를 요청하면 차단되지 않고 별도 pending으로 접수되며,
  두 pending이 서로의 `clear_pending_if_uuid`로 지워지지 않아야 한다.

### [ISSUE-003] 수동검토 해제가 pending을 그대로 남김

- 위치: [manual_review_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/manual_review_ops.py:173)
  `resolve_selected_manual_review`
- 심각도 및 우선순위: Medium / 높음
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  해제 동작은 큐에서 항목만 빼고(`pop`), `clear_pending`·`transition`을 호출하지 않는다.
  로그도 "pending 유지"를 명시한다. 운영자가 해결했다고 봐도 슬롯은 여전히 막혀 있다.
- 실제 영향:
  이후 같은 종목 주문이 계속 차단되고, 다음 reconcile이 같은 주문을 다시 수동검토로 올릴 수 있다.
  실제 체결 상태와 화면(큐 비움)이 어긋난다.
- 코드·테스트 근거:
  186~199행이 큐 제거·dirty 표시·이벤트·로그만 수행한다.
  재조회(`requery_*`)는 terminal 감지 시 `_reconcile_terminal_pending`으로 잇지만,
  해제에는 그런 분기가 없다.
- 반증 검토 및 보호 장치:
  만보기 방지용으로 pending을 남긴 의도일 수 있으나, UI 문구·라벨에 그 경고가 없다.
  재조회 후 해제를 유도하는 가드도 없다.
- 호출 관계 및 영향 범위: Ops 탭 수동검토 큐 → `order_service` 슬롯 → 이후 전 주문 경로.
- 권장 수정 방향:
  해제 시 거래소 상태를 1회 재조회하고, terminal이면 reconcile로 잇고,
  미확인이면 "pending 유지 해제"와 "주문 취소 후 해제"를 분리 버튼으로 제공한다.
- 회귀 테스트:
  `done` 상태 주문의 큐 항목을 해제하면 pending이 사라지고 universe 상태가 갱신되며,
  `wait` 상태 주문은 기본 해제에서 pending이 유지되고 경고가 표시돼야 한다.

### [ISSUE-004] 복구 저장 OFF·비정상 종료 시 pending 상태가 소실됨

- 위치: [lifecycle_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/lifecycle_ops.py:126)
  `_persist_reconciliation_state` / [runtime_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/app/runtime_ops.py:144)
  `closeEvent` / [session_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/session_ops.py:86)
- 심각도 및 우선순위: Medium / 높음
- 신뢰도: Confirmed( OFF 시 미저장 ) / Likely( 크래시 순간 손실, 별도 재현 없음 )
- 문제 및 발생 조건:
  `persist_reconciliation_state`가 OFF면 dirty와 무관하게 저장을 건너뛴다.
  기본값은 ON([config.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/core/config.py:168) `True`)이나
  UI에서 끌 수 있고, 끄면 시작 시 경고만 남는다.
  정상 종료는 강제 저장하지만, 프로세스 kill·정전은 마지막 5초 주기 이후 변경분을 잃는다.
- 실제 영향:
  재시작 후 메모리 pending이 비어 있어 자동 reconcile 대상에서 빠진다.
  `auto_recover_open_orders`(기본 ON)가 거래소 미체결을 다시 잡아주지만,
  이마저 OFF면 잔존 주문이 화면에 보이지 않는다.
- 코드·테스트 근거:
  128~129행의 조기 반환, `closeEvent` 144~145행의 강제 저장,
  `session_ops` 86~95행의 OFF 경고가 근거다.
  복구 테스트는 ON 상태의 저장·로드만 다룬다.
- 반증 검토 및 보호 장치:
  기본값 ON + OFF 경고 + 거래소 미체결 재감지로 3중 완화는 돼 있다.
  히스토리·설정은 별도 경로라 같이 날아가지 않는다.
- 호출 관계 및 영향 범위: pending·수동검토·orphan·예약금·세션 ID 전체.
- 권장 수정 방향:
  OFF 상태에서도 최소 `pending_orders`(uuid·ticker·side)만은 항상 저장하거나,
  시작 시 OFF라면 reconcile 대신 미체결 전수 재조회를 강제한다.
- 회귀 테스트:
  OFF 상태에서 주문 후 재시작해도 거래소 `wait` 주문이 수동검토 큐에 다시 나타나야 한다.

### [ISSUE-005] 가격 피드 stale 시 진입뿐 아니라 청산 판단도 멈춤

- 위치: [runtime_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/app/runtime_ops.py:84)
  `on_timer_tick` / [signal_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/signal_ops.py:95)
  `on_price_update`
- 심각도 및 우선순위: High / 최우선
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  stale 감지(`DEFAULT_PRICE_FEED_STALE_SEC` 15초)는 경고 + `_restart_price_thread` 1회로 끝난다.
  재시작 플래그는 가격 업데이트가 와야 해제된다.
  그런데 매도 조건·트레일링·손절은 `on_price_update` 안에서만 평가되므로,
  피드가 멈춘 동안 청산 로직은 아예 실행되지 않는다.
- 실제 영향:
  진입은 결과적으로 멈추지만(새 가격이 없어 신호가 안 돈다),
  보유 포지션의 손절·트레일링도 동시에 동결된다. 폭락·점검 구간에서 보호가 없다.
  REST 폴백이 `price_thread` 안에 있어 스레드 자체가 죽으면 폴백도 함께 죽는다.
- 코드·테스트 근거:
  `runtime_ops` 88~101행(1회 재시작), `signal_ops` 123~127행(매도 분기는 가격 콜백 내부),
  `price_thread` 127~156행(스레드 내 폴백)을 직접 확인했다.
  가격 스레드 테스트는 동시성·재시작 호출 위주라 stale-청산 동결은 다루지 않는다.
- 반증 검토 및 보호 장치:
  새 가격 없이 섣불리 청산하지 않는 것은 오작동 방지 측면이 있다.
  일일손실·리스크 한도는 다음 가격 때 평가된다. 그러나 "멈추면 안전"이 아니라
  "멈추면 무방비"라는 점이 핵심이다.
- 호출 관계 및 영향 범위: 가격 스레드 → `on_price_update` → 전 매수·매도 조건.
- 권장 수정 방향:
  stale 지속 시 (1) 신규 진입 차단 유지, (2) 보유 종목은 REST 1회성 재조회로 손절 조건만 평가,
  (3) N회 실패 시 전량청산 옵션(기본 OFF)을 두는 3단계를 권한다.
- 회귀 테스트:
  가격 콜백을 20초 끊고 보유 종목이 손절가 아래에 있으면,
  REST 재조회 경로로 매도 주문이 나가거나 명시적 경고 상태가 돼야 한다.

### [ISSUE-006] 레짐 fail-closed가 핵심 요소 일부만 검사함

- 위치: [market_regime_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/market_regime_ops.py:112)
  `_apply_market_regime_filter`
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  툴팁·문서는 "핵심 시장 레짐 데이터가 stale/error이면 차단"이라 설명하지만,
  실제 교집합 검사는 `{"local_breadth", "btc_trend_vol"}` 두 요소뿐이다.
  공포탐욕·ETF·글로벌 요소가 stale이어도 점수(neutral 폴백)만으로 통과할 수 있다.
- 실제 영향:
  외부 데이터 일부 실패 시 필터가 켜져 있어도 진입이 계속된다.
  기본값이 필터 OFF·fail-closed OFF라 기본 설치 영향은 없다.
- 코드·테스트 근거: 117~121행을 직접 확인.
  레짐 테스트는 점수·스냅샷 위주라 stale 조합 커버가 없다.
- 반증 검토 및 보호 장치:
  neutral 폴백(50점) + 임계값(55점) 조합이라 폴백 상태에서는 대부분 차단된다.
  즉 두 요소 외 실패가 단독으로 구멍이 되는 경우는 임계값을 낮췄을 때다.
- 호출 관계 및 영향 범위: 자동매수 진입 게이트 전용. 매도에는 영향 없다.
- 권장 수정 방향:
  fail-closed 대상을 설정(콤마 목록)으로 노출하거나,
  최소한 "사용 중인 provider 중 하나라도 stale이면 차단"으로 바꾼다.
- 회귀 테스트:
  fear-greed만 stale인 출력에서 fail-closed ON이면 매수 조건이 차단돼야 한다.

### [ISSUE-007] TWAP 슬라이스의 per-slice 검증·영속화 공백

- 위치: [twap.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/execution/twap.py:16)
  `_start_twap_buy`·`_run_next_twap_buy_slice`
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  전체 금액 검증·호가 가드는 TWAP 시작 전에 1회만 돈다.
  각 슬라이스는 5000원 미만이면 로그 없이 다음으로 넘어가고(45~48행),
  `_place_buy_order`를 직접 호출해 per-slice chance 검증·가드를 타지 않는다.
  슬라이스 계획(`_twap_buy_plans`)은 메모리에만 있어 재시작하면 잔여 슬라이스가 사라진다.
- 실제 영향:
  슬라이스 사이에 마켓이 바뀌어도 남은 분할이 계속 나가고,
  5000원 미만 조각이 얼마나 버려졌는지(`twap_skipped_slices`는 항상 0) 알 수 없다.
  재시작 시 분할 매수가 중간에 끊긴다.
- 코드·테스트 근거: 38~66행을 직접 확인.
  `buy_flow` 157~170행의 fallback 메타는 시작 실패만 기록한다.
  실행모델 테스트는 분할 계획 수치 위주다.
- 반증 검토 및 보호 장치:
  슬라이스마다 예약금·pending 검사는 한다(35·51행).
  실패 시 계획을 파기하고 로그를 남긴다(64~66행).
- 호출 관계 및 영향 범위: TWAP 모드 매수 전용. 매도는 단일 시장가로 고정돼 있다.
- 권장 수정 방향:
  슬라이스 실행 직전에 chance 검증 1회 + 버려진 조각 수·금액을 pending 메타에 누적하고,
  잔여 슬라이스를 reconciliation 상태에 포함한다.
- 회귀 테스트:
  3슬라이스 중 1개가 5000원 미만이면 스킵 카운트가 1로 기록되고,
  재시작 후에도 잔여 슬라이스가 복원되거나 명시적 중단 로그가 남아야 한다.

### [ISSUE-008] 예약금 덮어쓰기·캐시 잔고 기반 과다예약 가능

- 위치: [account_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/account_ops.py:127)
  `_reserve_krw_for_buy` / 87행 `_get_available_krw`
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  예약금은 종목 키 덮어쓰기라 같은 종목 2건 예약 시 첫 건이 사라진다.
  가용금은 마지막 조회 `balance` 캐시에서 예약금을 뺀 값이라,
  잔고 폴링 사이에 자동·수동·배치가 겹치면 합계가 실제 잔고를 넘을 수 있다.
  배치는 반복마다 잔고를 다시 읽어(221행) 괜찮지만 자동·티켓은 캐시를 쓴다.
- 실제 영향:
  과다예약돼도 거래소가 최종 거부하므로 자금 초과 집행은 아니다.
  다만 주문 실패·예약금-pending 불일치·`_sync_reserved_with_pending` 정리 타이밍에 따라
  일시적으로 가용금이 왜곡된다.
- 코드·테스트 근거: 132~138행(덮어쓰기), 87~89행(캐시 기반)을 직접 확인.
  예약금 테스트는 단일 종목 성공·실패 위주다.
- 반증 검토 및 보호 장치:
  실패 시 즉시 해제(`buy_flow` 202~208행), 주기 동기화(149~161행),
  거래소 최종 검증이 있다. 단일 pending 슬롯(ISSUE-002) 덕에 같은 종목 중복은 실제로 어렵다.
- 호출 관계 및 영향 범위: 자동·TWAP·배치·티켓 매수 전체.
- 권장 수정 방향:
  예약을 가산식으로 바꾸고, 주문 직전 `get_balance` 1회성 재조회(짧은 TTL 캐시)를 둔다.
- 회귀 테스트:
  같은 종목에 2회 연속 예약 시도가 있으면 두 번째가 거부되고 예약금이 첫 건 그대로여야 한다.

### [ISSUE-009] 주문 재시도의 멱등성 한계

- 위치: [retry.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/order_api/retry.py:44)
  `api_call_with_retry` / [batch_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/batch_parts/batch_ops.py:257)
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Likely(교환기 중복집행 여부는 실거래 재현 불가)
- 문제 및 발생 조건:
  재시도 래퍼는 예외면 최대 3회 지수 백오프로 재호출한다.
  배치 주문은 `identifier`를 전달하고 서버가 `cancel_and_new`·`identifier`를 지원하지만,
  첫 요청이 실제로 체결됐는데 응답만 유실된 경우 중복될余地가 있다.
  배치 폴백(`order_service.place_buy_market` 직접 호출)은 재시도·식별자 없이 1회 호출이다.
- 실제 영향:
  응답 유실 + 재시도 조합에서 동일 종목 중복 주문 가능.
  타임아웃 해소 경로가 취소 후 재조회를 해서 완화는 된다.
- 코드·테스트 근거:
  59~89행 재시도 루프, 175~195행 식별자 전달(지원 시のみ)을 직접 확인.
  재시도 테스트는 mock 함수 기준이라 교환기 동작은 검증하지 않는다.
- 반증 검토 및 보호 장치:
  단일 pending 슬롯이 중복 접수를 1차로 막고,
  `identifier`가 서버 측 중복 방지를 돕는다(지원 시).
  타임아웃 경로는 취소 우선이라 안전하다.
- 호출 관계 및 영향 범위: 배치·취소·재주문·일괄취소 포함 전 주문 쓰기 경로.
- 권장 수정 방향:
  주문 생성 재시도는 `identifier` 필수 + 응답 유실 시 재발행이 아니라 `get_order` 확인 우선으로 바꾼다.
  배치 폴백도 래퍼로 통일한다.
- 회귀 테스트:
  첫 호출이 타임아웃·두 번째 조회가 `done`인 mock에서 중복 발주가 0건이어야 한다.

### [ISSUE-010] 지표 WS 종료 누락·가격 스레드 재시작 경합

- 위치: [price_thread.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/runtime/price_thread.py:173)
  `stop` / [runtime_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/app/runtime_ops.py:30)
  `_restart_price_thread`
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  `stop()`은 `_ws_client`만 닫고 `_ws_info_client`(지표 전용 2번째 연결)는 닫지 않는다.
  종료는 `run()` 말미 정리(158~169행)에 맡겨져 있어, 재시작 대기(`wait(2000)`) 안에
  스레드가 안 끝나면 지표 소켓이 떠 있는 채로 새 스레드가 생길 수 있다.
  재시작 함수는 스레드가 아직 살아 있으면 새 스레드 없이 기존 스레드에
  `set_coins`+`start()`를 호출하는데, 실행 중 `QThread.start()`는 경고만 남기고 끝난다.
- 실제 영향:
  좀비 지표 연결이 남아 업비트 계정당 연결 수(5개) 제한을 갉아먹고,
  재시작이 실패한 것처럼 보여도 로그상 정상으로 보인다.
- 코드·테스트 근거: `stop` 173~180행과 `run` 정리 구간을 대조해 직접 확인.
  재시작 분기는 31~41행. 스레드 테스트는 mock 스레드라 실제 소켓 누수를 검증하지 않는다.
- 반증 검토 및 보호 장치:
  스레드가 정상 종료되면 `run()` 말미에서 둘 다 정리된다.
  지표 구독 기본값이 빈 목록이라 기본 설치에서는 2번째 연결이 생기지 않는다.
- 호출 관계 및 영향 범위: 가격 스레드 생명주기 전체 + 지표 구독 사용자에게만 해당.
- 권장 수정 방향:
  `stop()`에서 두 클라이언트를 모두 닫고, 재시작은 `wait()` 후 살아 있으면
  `terminate()` 대신 경고 + 다음 틱에 재시도로 미룬다.
- 회귀 테스트:
  지표 구독이 있는 상태에서 재시작을 호출하면 기존 두 소켓이 모두 닫히고 스레드가 종료돼야 한다.

### [ISSUE-011] 시작 시 UI 스레드 동기 네트워크 호출

- 위치: [session_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/session_ops.py:114)
  `start_trading` 초기화 루프
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  감시 종목마다 목표가·MA·현재가를 UI 스레드에서 순차 조회한다.
  종목이 늘거나 거래소 응답이 느려지면 창이 멈춘다.
  이는 `followups.md` N1이 이미 기록한 알려진 과제와 일치한다.
- 실제 영향: 시작 지연·UI 프리즈. 주문 정확성 자체는 깨지지 않는다.
- 코드·테스트 근거: 114~126행 루프 + `pyupbit.get_current_price` 동기 호출을 직접 확인.
  `specs/001-ui-ux-overhaul/followups.md` N1이 동일 문제를 문서화했다.
- 반증 검토 및 보호 장치: 시작 시 1회성이라 운용 중 틱 처리는 Signal 기반이다.
- 호출 관계 및 영향 범위: 시작 플로우 전용. 시세·로그인·백테스트 버튼도 유사 패턴이다.
- 권장 수정 방향: N1대로 작업 스레드 분리 + 진행률 표시. 클라이언트 스레드 안전성 검토가 선행돼야 한다.
- 회귀 테스트:
  20종목 시작 시 UI 이벤트 루프가 100ms 이상 막히지 않아야 한다(타이머 콜백 지연 측정).

### [ISSUE-012] CWD 상대경로 상태·고정 리포트명·CSV 비원자 저장

- 위치: [config.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/core/config.py:210)
  파일 상수 / [history_controller.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/history_controller.py:307)
  `export_history`
- 심각도 및 우선순위: Low / 낮음
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  설정·히스토리·복구·리포트가 전부 실행 CWD 상대경로라,
  바로가기·작업 디렉터리가 다른 실행은 상태를 따로 갖는다.
  `backtest_report.html`·`analytics_report.html`은 고정명이라 이전 결과가 조용히 덮인다.
  CSV 내보내기는 `open(filename, "w")` 직접 쓰기라 중단 시 잘린 파일이 남는다.
  "오늘 기록 삭제"는 확인창 후 즉시 영속 삭제되고 백업이 없다.
- 실제 영향: 상태 분산·리포트 덮어쓰기·내보내기 실패 정도. 주문·자금에는 영향 없다.
- 코드·테스트 근거: 210~216행 상대경로, 325행 직접 쓰기, 287~305행 삭제 후 `save_trade_history`를 직접 확인.
  삭제 확인창은 차단형이라 UI 규칙과는 일치한다.
- 반증 검토 및 보호 장치:
  핵심 JSON은 원자 저장이라 반쯤 쓴 파일 문제는 없다.
  삭제는 명시적 확인을 거친다.
- 호출 관계 및 영향 범위: 내보내기·리포트·삭제 전용.
- 권장 수정 방향:
  상태 파일은 실행 파일 기준 고정 디렉토리로, 리포트는 타임스탬프명으로,
  CSV는 `write_json_atomic`처럼 tmp+replace로 바꾼다.
- 회귀 테스트:
  내보내기 중 강제 실패를 주입해도 기존 CSV가 그대로 남아야 한다.

### [ISSUE-013] Discord 웹훅 URL 평문 저장

- 위치: [settings_store.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/services/settings_store.py:44)
  `save_settings` / [config.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/core/config.py:166)
- 심각도 및 우선순위: Low / 낮음
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  v2 스키마에서 DPAPI 암호화 대상은 API 키 2종뿐이고,
  Discord 웹훅은 평문으로 `upbit_settings.json`에 남는다.
- 실제 영향:
  웹훅 유출 시 공격자가 해당 채널에 메시지를 보낼 수 있다. 자금 탈취로는 이어지지 않는다.
- 코드·테스트 근거:
  56~79행이 키만 분리·암호화하고 나머지는 그대로 저장한다.
  로컬 설정 키 목록을 직접 덤프해 `discord_webhook` 평문 존재를 확인했다(값은 읽지 않음).
- 반증 검토 및 보호 장치: API 키 자체는 암호화돼 있다. 웹훅은 알림 발신용이라 읽기 전용 비밀은 아니다.
- 호출 관계 및 영향 범위: 설정 저장·로드·Discord 알림.
- 권장 수정 방향: 웹훅도 DPAPI 대상으로 포함하거나, 저장 시 마스킹 표시 + 재입력 방식으로 바꾼다.
- 회귀 테스트:
  저장 후 JSON에 웹훅 원문이 없어야 하고, 로드 후 알림 전송이 정상 동작해야 한다.

## 5. Potential Functional Gaps — 기능 공백

확인된 공백(코드·문서로 확정):

- 백테스트가 UI 입력과 무관하게 고정값(초기 자본 1000만, 일봉, 200개)으로 돈다
  ([history_controller.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/history_controller.py:401) 부근).
  고급 설정의 수수료·슬리피지·전략 선택과 결과가 어긋날 수 있다.
- 지정가 티켓은 선택지에 있으나 주문이 영구 차단된다. `followups.md` N4도 동일 지적.
  지원이든 제거든 결정이 필요하다.
- TWAP는 매수만 있고 매도·부분익절은 단일 시장가로 고정된다는 로그만 남는다
  ([sell_flow.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/sell_flow.py:52) 부근).
- 페이퍼 시드는 시작 시 1회만 주입된다. 세션 중 시드 변경은 다음 시작까지 반영되지 않는다.
- 동일 앱 2중 실행을 막는 잠금이 없다. 두 인스턴스가 같은 JSON을 번갈아 쓰면
  마지막 쓰기가 이기고, 같은 계정에 중복 주문이 나갈 수 있다.

가능성 높은 공백(코드 정황이 강함, 별도 재현 필요):

- 손상된 `upbit_settings.json`은 경고 후 기본값으로 동작한다.
  손상 시 백업·격리 없이 넘어가므로, 페이퍼/라이브 모드가 의도와 달라질 수 있다.
- 잔고·포지션 기준 시각이 서로 다르다(REST 폴링·WS 자산 이벤트 last-writer-wins).
  리스크 스냅샷 TTL 5초와 결합하면 한계 상황에서 한도 판단이 흔들릴 수 있다.

검증 필요 가설(별도 확인 전 결함으로 보지 않음):

- `identifier` 서버 측 멱등 보장 범위(중복 주문 방지 실효성).
- DPAPI 머신·사용자 스코프와 PC 교체 시 키 이식성.
- 장시간 운용 시 `order_lifecycle.jsonl` 무한 증가에 대한 로테이션 필요성.

## 6. Documentation Mismatches — 문서와 코드의 불일치

- `AGENTS.md`가 저장소에 없다. 이번 감사 지시는 `AGENTS.md` 확인을 요구했으나 대상 파일 자체가 없어,
  `CLAUDE.md`를 개발 기준으로 삼았다.
- 테스트 수·환경 표기가 낡았다. `requirements.txt` 머리말은 "229 passed"라 적혀 있으나
  이번 실행은 280 passed·5 skipped다. `README.md`의 검증 섹션과 `CLAUDE.md`의 테스트 목록도 서로 다르다.
  (`README`는 파사드·고급탭·디자인규칙 위주, `CLAUDE`는 주문·레짐·소켓까지 열거)
- `README.md` 시스템 요구사항은 "Python 3.10 이상"이나, `requirements.txt`는 Python 3.15 검증 기준으로 고정돼 있다.
- `Config.TOOLTIPS["order_ticket"]`은 "시장가/지정가/최유리를 지원"이라 적혀 있으나
  실제 지정가 주문은 차단된다. `followups.md` N4와 모순되는 잔재 문구다.
- `README.md`는 레짐을 "0.5x ~ 1.15x 스케일링"으로 소개하지만, 이는 리스크 스케일링 옵션을 켠 경우에만 해당한다.
  기본값 OFF라는 전제가 본문에 약하다.
- `specs/001-ui-ux-overhaul/followups.md`가 "`.venv` 기반 Python 삭제"와 "ARM64만 빌드"를 기록했는데,
  감사 환경의 `.venv`와 tested 인터프리터는 ARM64 Python 3.15로 동작했다.
  환경 메모가 최신 상태를 반영하지 않는다.

## 7. Recommended Fix Plan — 수정 계획

즉시(운용 안전 직결, 의존성 없음):

1. ISSUE-002 반대방향 슬롯 분리(또는 SELL 우선 허용) — 최우선. 예약금 귀속 분리 포함.
2. ISSUE-005 stale 시 손절 전용 REST 평가 + 진입 차단 유지 — 최우선.
3. ISSUE-001 티켓·퀵주문에 chance 검증 추가 — 상위 2건 다음.

안정성 개선(1~2주, 테스트 동반):

4. ISSUE-003 해제 플로우를 재조회-분기형으로 교체.
5. ISSUE-004 OFF이어도 최소 pending 영속화 또는 시작 시 전수 재조회 강제.
6. ISSUE-007 TWAP per-slice 검증·스킵 집계·잔여 계획 영속화.
7. ISSUE-009 주문 생성 재시도를 확인-우선으로 변경, 배치 폴백을 래퍼로 통일.
8. ISSUE-010 두 WS 클라이언트 종료 통일 + 재시작 경합 정리.
9. ISSUE-011 시작 루프의 네트워크 부분을 작업 스레드로 분리(N1).

구조 개선(중기):

10. 상태 파일 CWD 의존 제거 + 리포트 타임스탬프 + CSV 원자 저장(ISSUE-012).
11. 웹훅 암호화 저장(ISSUE-013) + 설정 손상 시 백업·격리.
12. 단일 인스턴스 잠금 + 백테스트 파라미터 UI 연동 + 지정가 지원/제거 결정.

난이도 감: 1·3·6·8은 단일 모듈 수정으로 작다.
2·4·7은 스레드·상태기계라 중간, 9·11은 동시성·구조라 크다.

## 8. Test Recommendations — 추가 테스트

- 단위:
  티켓 경로 chance 거부 케이스(마켓 중지·최소금액·미지원 타입),
  `(ticker, side)` 슬롯 분리, 수동검토 해제 분기,
  TWAP 스킵 집계, 예약금 가산, 웹훅 비평문 저장.
- 통합:
  재시작 복원(ON·OFF·크래시 주입), stale 피드에서 손절 평가,
  레짐 stale 조합별 fail-closed, 주문 응답 유실 시 중복 발주 0건.
- 동시성:
  가격 콜백 중 주문·재시작 경합, WS 2연결 종료, 2중 실행 잠금.
  현재 mock 스레드 테스트를 실제 `QThread` 생명주기 테스트로 보강한다.
- E2E(페이퍼):
  `followups.md` 실거래 전 체크리스트(티켓 매수·매도, 최유리 확인, 트레이·종료 동작)를
  페이퍼 모드 스크립트로 고정한다. 실계정·실주문은 감사 범위 밖이라 요구하지 않는다.
- 플랫폼:
  Windows 실기 + (가능하면) macOS·Linux에서 설정 저장(DPAPI 대체 문구),
  리포트 열기, CWD가 다른 실행을 확인한다.
- 불안정 테스트 대책:
  pytest-asyncio 스코프 경고 설정을 고정하고,
  시간 의존 테스트(stale·디바운스·재시도 백오프)는 가짜 시계로 격리한다.

## 9. Final Assessment — 최종 평가

기능 정확성은 양호하다. 자동매매 진입 게이트(전략·리스크·레짐·호가·chance·예약금)가 순서대로 이어지고,
체결 반영·수수료·슬리피지·메타 기록이 `trade_history`까지 남는다.
다만 수동 경로가 같은 게이트를 타지 않아(ISSUE-001) 정확성이 경로 의존적이다.

안정성은 조건부 양호다. 정상 종료·재시작·타임아웃 해소는 잘 갖춰져 있으나,
피드 중단과 pending 교착이라는 두 가지 "멈추면 손해" 구간이 있다(ISSUE-002·005).
데이터 무결성은 핵심 JSON이 원자 저장이라 양호하고, 오류 복구는 취소-재조회-수동검토
3단계라 양호하다. 호환성은 Windows 실사용 기준 양호, macOS·Linux는 키 저장 제한을 문서화済라 조건부다.
테스트 신뢰도는 높다(280 passed·pyright 0건). 그러나 스레드·소켓 실물과 교환기 동작은
mock 너머로 검증되지 않아, 그 경계에 있는 이슈들은 Likely로만 판단했다.

가장 먼저 수정할 문제 3개:

1. [ISSUE-002] 단일 pending 슬롯의 매도 차단 — 손절이 막히는 구조라 손실 직결.
2. [ISSUE-005] stale 피드에서 청산 동결 — 방치 시 무방비 보유가 된다.
3. [ISSUE-001] 티켓·퀵주문 검증 우회 — 매일 쓰는 수동 경로라 실패율이 체감된다.

## 10. 수정 반영 현황 (2026-12-26, 2차)

ISSUE-001~013 전건을 수정하고 `tests/test_audit_phase1_orders.py`(16개),
`tests/test_audit_phase2.py`(17개), `tests/test_audit_phase3.py`(18개)를 추가했다.
최종 검증: 전체 pytest 331 passed·5 skipped(종료코드 0, 2~3회 연속),
pyright 0 errors·0 warnings. 커밋 없이 uncommitted 상태로 두었다.
남은 항목: pre-commit 미설치로 해당 게이트 미실행,
pytest-asyncio deprecation 경고 1건과 테스트용 JWT 키 경고 1건(실패 아님).
이 문서의 수치 서술(280 passed 등)은 수정 전 기준이니 해석에 주의한다.
