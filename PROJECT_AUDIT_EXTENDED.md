# 확장 감사 보고서 — 전략·백테스트·알림·클라이언트·레짐·리스크·프리셋·로깅

- 기준일: 2026-12-26 (UTC), 대상: `C:\twbeatles-repos\upbit-autotrader`
- 성격: [PROJECT_AUDIT.md](/C:/twbeatles-repos/upbit-autotrader/PROJECT_AUDIT.md) (ISSUE-001~013, 주문·스레드·영속화 중심)의
  후속으로, 이전에 다루지 않은 범위를 같은 방식(Confirmed/Likely/Speculative × Critical/High/Medium/Low)으로 감사한 결과다.
- 원칙: 제품 코드는 수정하지 않았고, 새 테스트도 실행하지 않았다.
  기존 수정 워크플로(Phase 1~3 + 검증)가 같은 체크아웃에서 실행 중이라,
  이 보고서는 읽기 전용 분석이며 수치 검증은 워크플로 완료 후 수행한다.
- 번호는 EXT-001부터 시작하고, 기존 ISSUE와 중복되는 내용은 제외했다.

## 1. Executive Summary

새 범위에서 Critical은 없다. 가장 손질이 필요한 것은 알림 경로다.
Discord·이메일 발송이 GUI 스레드에서 동기 실행돼 외부 장애가 UI 프리로 이어진다(EXT-001).
다음으로 전략 엔진의 임계값·가드가 하드코딩과 로그인 시점 잔고에 묶여 있어
사용자 설정과 문서 규칙(`initial_balance` 호환용·equity 기준)과 어긋난다(EXT-002·003).
프리셋 키 충돌·로그 무한 증가·백테스트와 실전 모델 괴리는 영향이 작지만 확정적이다.
프리셋·설정에 API 키 평문이 섞이는지는 직접 확인했고, 누출은 없다.

| ID | 심각도 | 신뢰도 | 한 줄 요약 |
|---|---|---|---|
| EXT-001 | Medium | Confirmed | Discord·이메일 동기 발송이 GUI 스레드 차단 |
| EXT-002 | Medium | Confirmed | 단일모드 임계 50 고정·청산 임계 하드코딩·이중 레짐 게이트 |
| EXT-003 | Medium | Confirmed | 손실 가드가 로그인 시점 잔고 기준(문서 규칙과 불일치) |
| EXT-004 | Low | Confirmed | 프리셋 키 충돌 시 조용한 덮어쓰기 |
| EXT-005 | Low | Confirmed | 로그·라이프사이클 파일 무한 증가 |
| EXT-006 | Low | Likely | 백테스트 올인 모델과 실전 사이징의 괴리 |
| EXT-007 | Low | Confirmed | 페이퍼 보유가 평가를 전역 pyupbit에 의존 |
| EXT-008 | Low | Likely | 레짐 details 폴백 50 표시가 오해를 유발 |

## 2. Audit Coverage & Limitations

CodeGraph로 전략 엔진, 백테스트 엔진, 알림, 네이티브 REST 클라이언트,
레짐 스냅샷·엔진, 사이징·호가 가드·실행 모델, 로그인·보유, 프리셋, 로깅·타이머를 추적하고
`read_file`·`search`로 교차 검증했다.
대체 분석을 쓴 부분은 본문에 표기했다(예: Signal 연결은 직접 확인).

미확인 영역: UI 셸 내부(내비게이션·메뉴·차트 페인팅·다이얼로그),
입출금 탭·긴급청산 다이얼로그 동작, 분석 리포트 HTML 상세,
macOS·Linux 실행, 실거래·실알림 발송.
`buy_flow.py`·`sell_flow.py`는 수정 워크플로 Phase 1이編集中이라 인용은 하되 수정 판단은 유보한다.

## 3. Findings

### [EXT-001] Discord·이메일 알림이 GUI 스레드에서 동기 실행됨

- 위치: [notifiers.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/notifications/notifiers.py:58)
  `DiscordNotifier.send`(`requests.post(..., timeout=10)`)·146행 `EmailNotifier.send`(SMTP) /
  [buy_flow.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/execution/buy_flow.py:360) `notify_buy` /
  [lifecycle_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/lifecycle_ops.py:346) `_ops_alert` → `manager.notify`
- 심각도 및 우선순위: Medium / 높음(24시간 운용 중 UI 프리즈 유발)
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  체결 알림과 `_ops_alert`는 QTimer·Signal 콜백, 즉 GUI 스레드에서 돈다.
  여기서 `notify()`가 Discord POST(최대 10초)와 SMTP(타임아웃 없음, 기본 수십 초)를 동기 호출한다.
  텔레그램만 큐+워커로 분리돼 있다.
- 실제 영향:
  Discord·SMTP 장애 시 체결 직후·경고 발생 시점에 창이 멈춘다.
  `_ops_alert` 쿨다운이 빈도는 낮추지만 1회 차단 길이는 그대로다.
- 코드·테스트 근거:
  58~71행·158~179행의 동기 호출, 360~362행의 GUI 경로 호출을 직접 확인했다.
  알림 테스트는 전송 성공 위주라 스레드 차단은 다루지 않는다.
- 반증 검토 및 보호 장치:
  예외는 catch 후 경고 로그로 끝나 알림 실패가 주문을 망치지는 않는다.
  텔레그램 경로는 이미 비동기라 설계 선례가 있다.
- 호출 관계 및 영향 범위: 체결 알림·전역 ops 알림 → GUI 스레드.
- 권장 수정 방향: Discord·이메일을 텔레그램처럼 큐+워커로 옮기고,
  `notify()`를 논블로킹으로 바꾼다. SMTP 타임아웃을 명시한다.
- 회귀 테스트: Discord 타임아웃 주입 시 GUI 이벤트 루프 지연이 100ms를 넘지 않아야 한다.

### [EXT-002] 전략 임계값 하드코딩과 이중 레짐 게이트

- 위치: [engine.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/strategies/engine.py:52)
  단일모드 `score >= 50` / 176~191행 청산 임계 /
  [strategy_config_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/strategy_config_ops.py:262)
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  단일 전략 모드의 BUY 기준이 50으로 고정돼 UI의 `ensemble_threshold`와 무관하다.
  청산 기준(RSI 55·BB 중단·z -0.3·MA5 이탈)도 코드 고정이다.
  진입 게이트가 두 겹이다: 시장 레짐 필터(시장 점수, 기본 OFF)와
  엔진 내부 ADX+MTF 필터(`use_regime_filter`, 기본 ON)다.
  엔진이 켜진 사용자는 ADX 컷(`DEFAULT_REGIME_MIN_ADX` 18)을 모른 채 진입이 막힐 수 있다.
- 실제 영향: 설정과 다른 진입·청산. 자금 직접 손실이 아니라 기회·신호 왜곡이다.
- 코드·테스트 근거: 38~65행·174~205행을 직접 확인.
  전략 테스트는 신호 계산 위주라 설정-동작 정합은 다루지 않는다.
- 반증 검토 및 보호 장치:
  레거시 게이트 정책(`strategy_aware` 기본)이 평균회귀 전략의 하드 게이트를 풀어줘
  의도된 보수 설계일余地가 있다. 그러나 임계 50 고정은 문서화돼 있지 않다.
- 호출 관계 및 영향 범위: 자동매수 진입·청산 판단 전용.
- 권장 수정 방향:
  단일모드 임계도 UI 임계값과 공유하거나 별도 스핀으로 노출하고,
  청산 임계·ADX 컷을 고급 탭에 노출한다. 이중 게이트는 로그에 어떤 게이트가 막았는지 남긴다.
- 회귀 테스트: 단일모드 임계를 70으로 두면 60점 신호가 HOLD여야 한다.

### [EXT-003] 손실 가드가 로그인 시점 잔고를 분모로 사용

- 위치: [engine.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/strategies/engine.py:207)
  `_pass_drawdown_guard` / [auth.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/trading_parts/order_api/auth.py:58)
- 심각도 및 우선순위: Medium / 보통
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  `loss_rate = total_realized_profit / initial_balance`인데
  `initial_balance`는 로그인 시 잔고 스냅샷이고 로그인할 때마다 덮인다.
  `CLAUDE.md`는 `initial_balance`을 호환용으로 남기고 신규 리스크는 equity 기준을 쓰라고 한다.
  자정이 지나 `total_realized_profit`이 0으로 리셋돼도 분모는 로그인 시점 그대로라
  장기간 켠둘수록 가드 기준이 실제와 멀어진다.
  `strategy`가 없으면 연속손실 검사를 건너뛰고 통과한다(fail-open).
- 실제 영향: 입출금·장시간 운용에서 손실 차단 시점이 틀어진다.
- 코드·테스트 근거: 207~224행·58행을 직접 확인.
  가드 테스트는 고정 분모 기준이라 스냅샷 문제를 다루지 않는다.
- 반증 검토 및 보호 장치:
  포트폴리오 리스크 한도(`check_risk_limits`)는 equity 스냅샷 기준이라 이중망이 있다.
  엔진 기본 OFF라 영향 사용자는 엔진 사용자로 한정된다.
- 호출 관계 및 영향 범위: 전략 엔진 진입 게이트.
- 권장 수정 방향: 분모를 `daily_start_equity_krw`(자정 equity)로 바꾸고,
  `strategy` 부재 시 연속손실 검사는 스킵하되 로그를 남긴다.
- 회귀 테스트: 입금 후 손실률이 자정 equity 기준으로 계산돼야 한다.

### [EXT-004] 프리셋 키 충돌 시 조용한 덮어쓰기

- 위치: [preset.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/ui/dialogs/preset.py:193)
  `save_current_preset` (fallback 다이얼로그 동일)
- 심각도 및 우선순위: Low / 낮음
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  키가 `"custom_" + 소문자+공백→언더스코어`라 "A B"와 "a_b"가 같은 키가 돼
  나중 저장이 이전 프리셋을 덮는다. 길이 제한도 없다.
- 실제 영향: 사용자 프리셋 유실. 주문·자금과 무관하다.
- 코드·테스트 근거: 193행·201~206행을 직접 확인. 프리셋 충돌 테스트가 없다.
- 반증 검토 및 보호 장치: 기본 프리셋과의 충돌은 검사한다. 삭제는 확인창을 거친다.
- 호출 관계 및 영향 범위: 프리셋 저장 전용.
- 권장 수정 방향: 충돌 시 덮어쓰기 확인창 또는 숫자 접미사. 저장값에 API 키는 없음을 확인済
  ([preset_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/ui_parts/preset_ops.py:23) `current_values`는 지표·모드·페이퍼 설정만 포함).
- 회귀 테스트: "A B" 저장 후 "a_b" 저장 시 확인 없이 덮이지 않아야 한다.

### [EXT-005] 로그·라이프사이클 파일 무한 증가

- 위치: [bootstrap_ops.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/app/bootstrap_ops.py:105)
  `setup_logging` (단일 `FileHandler`, 로테이션 없음)
- 심각도 및 우선순위: Low / 낮음
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  일별 로그는 일자별 1파일이나 일자 내 무제한, `logs/order_lifecycle.jsonl`은 영구 append다.
  감사 시점에 이미 448KB였다. 24시간 운용 앱이라 디스크가 서서히 찬다.
- 실제 영향: 장기 운용 시 디스크 압박. 기능 장애는 아니다.
- 코드·테스트 근거: 105~122행을 직접 확인. 로테이션 테스트가 없다.
- 반증 검토 및 보호 장치: 파일 핸들·UTF-8·일자 분리는 돼 있다.
- 호출 관계 및 영향 범위: 로깅 전용.
- 권장 수정 방향: `RotatingFileHandler`(예: 5MB×5) + lifecycle jsonl 주기 정리(보존 기한 설정).
- 회귀 테스트: 크기 한도 초과 시 백업 파일이 생기고 현재 파일이 잘려야 한다.

### [EXT-006] 백테스트와 실전 모델의 괴리

- 위치: [backtesting/engine.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/backtesting/engine.py:93)
  `run_backtest` (90% 올인·단일 포지션, `commission` 기본 0.0005)
- 심각도 및 우선순위: Low / 낮음(의사결정 보조라 직접 손실 없음)
- 신뢰도: Likely(사용자 오판 가능성은 코드 정황상 강함)
- 문제 및 발생 조건:
  백테스트는 신호마다 자본 90% 전량 매수·단일 종목 보유인데,
  실전은 비중·리스크예산·켈리·드로우다운으로 나눠 산다.
  수수료도 호출부 고정 기본값이라 페이퍼·실전 수수료 설정과 다르다.
  샤프·소르티노의 연율화 252는 일봉 전제인데 호출부가 일봉 고정이라 일단은 정합하다.
- 실제 영향: 백테스트 수익률을 실전 기대치로 오독할余地.
- 코드·테스트 근거: 134~146행·401~408행(고정 자본·일봉·200개)을 직접 확인.
- 반증 검토 및 보호 장치: 리포트에 총수익·MDD·샤프가 함께 나와 단일 지표 맹신은 어렵다.
- 호출 관계 및 영향 범위: 백테스트·리포트 전용.
- 권장 수정 방향: UI의 비중·수수료·캔들을 주입하고, 리포트에 가정(올인·단일포지션)을 명시한다.
- 회귀 테스트: 수수료 2배 시 백테스트 수익률이 단조 감소해야 한다.

### [EXT-007] 페이퍼 보유 평가가 전역 pyupbit에 의존

- 위치: [batch_controller.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/controllers/batch_controller.py:36)
  `get_account_holdings` 페이퍼 분기
- 심각도 및 우선순위: Low / 낮음
- 신뢰도: Confirmed
- 문제 및 발생 조건:
  네이티브 클라이언트 전환 후에도 페이퍼 현재가는 전역 `pyupbit.get_current_price`로 조회한다.
  pyupbit 부재·실패 시 조용히 폴백가로 평가된다.
- 실제 영향: 페이퍼 평가액·긴급청산 수량 산정의 입력이 간접적이다. 실주문 없음.
- 코드·테스트 근거: 36~52행을 직접 확인.
- 반증 검토 및 보호 장치: 실패 시 universe·평단 폴백이 있어 0원 평가는 아니다.
- 호출 관계 및 영향 범위: 페이퍼 보유 조회·일괄매도.
- 권장 수정 방향: 네이티브 클라이언트 우선, 전역 pyupbit는 폴백으로 격하한다.
- 회귀 테스트: pyupbit 없이도 네이티브 목으로 현재가가 반영돼야 한다.

### [EXT-008] 레짐 details 폴백 50 표시

- 위치: [market_regime/engine.py](/C:/twbeatles-repos/upbit-autotrader/upbit_autotrader/market_regime/engine.py:109)
  `build_market_regime_output` details
- 심각도 및 우선순위: Low / 낮음
- 신뢰도: Likely
- 문제 및 발생 조건:
  실패한 소스는 점수 계산에서 제외(stale)되지만 details에는 50.0으로 채워진다.
  상태 표시·로그가 details를 그대로 보여주면 실패를 중립으로 오독할 수 있다.
- 실제 영향: 운영자 판단 착오余地. 필터 동작 자체는 stale 제외라 정확하다.
- 코드·테스트 근거: 34~57행 제외 로직과 109~117행 표시를 대조 확인.
- 반증 검토 및 보호 장치: `stale_components`가 함께 전달·표시된다.
- 호출 관계 및 영향 범위: 레짐 상태 표시.
- 권장 수정 방향: 실패 소스는 details에 `None`/표시 제외 + stale 뱃지를 우선 표시한다.
- 회귀 테스트: fear-greed 실패 출력의 details에 실패 표식이 있어야 한다.

## 4. Potential Functional Gaps — 새 범위 공백

- 확인된 공백: 엔진 `use_regime_filter`(ADX+MTF)와 시장 레짐 필터의 관계가 UI·문서에 설명되지 않았다.
  청산 임계·단일모드 임계·ADX 컷이 설정에 노출되지 않았다.
- 가능성 높은 공백: `update_consecutive_results` 호출자가 매도 확정 경로에 정확히 연결됐는지
  (호출부 미추적 — Phase 1이 매도 플로를編集中이라 확정 유보).
- 검증 필요 가설: 분석 리포트 HTML의 값 이스케이프 여부(미확인),
  `universal_transfer`·포켓 이전 UI의 blind-retry 금지 주석과 실제 호출자 정합(미추적).

## 5. Documentation Mismatches — 추가 불일치

- `README.md`는 전략을 "7대 전략 + 앙상블"로만 설명하고, ADX+MTF 2차 게이트·단일모드 50점 고정·
  청산 임계 고정에 대한 언급이 없다.
- `README.md` 백테스트 항목은 "수수료·슬리피지 반영"이라 적었으나 실제 수수료는 고정 기본값이다.
- `followups.md` N5(전략 ID 자유 텍스트)는 EXT-002와 같은 뿌리다. N5 해결 시 함께 정리할 수 있다.

## 6. Recommended Fix Plan — 새 범위 수정 순서

수정 워크플로 완료 후, 같은 체크아웃에서 이어서 진행한다(충돌 방지).

1. EXT-001 알림 비동기화 — Phase 결과와 합쳐 Suhyup 없이 진행 가능. 보통 난이도.
2. EXT-003 가드 분모 equity화 — 리스크 영역이라 테스트 동반. 작음.
3. EXT-002 임계 노출·게이트 로그 — UI 스펙(FieldSpec·툴팁) 포함. 중간.
4. EXT-004·005·007·008 — 자잘한 수정 묶음. 작음.
5. EXT-006 백테스트 정합 — UI 연동 포함. 중간.

## 7. Test Recommendations — 새 범위

- 알림 타임아웃 주입 시 GUI 루프 지연 측정(EXT-001).
- 임계·게이트 조합표 테스트(단일/앙상블 × 게이트 정책 × ADX 컷)(EXT-002).
- 자정·입금 시나리오의 손실 가드 분모 테스트(EXT-003).
- 프리셋 충돌·로그 로테이션·백테스트 수수료 단조성(EXT-004~006).

## 8. Final Assessment — 새 범위 평가

전략·백테스트·알림·클라이언트·레짐·리스크·프리셋·로깅 범위에 Critical은 없다.
High도 없다. 기능 정확성은 대체로 양호하나, 전략 임계와 손실 가드 기준이
사용자 설정·문서 규칙과 어긋난 두 곳(EXT-002·003)이 핵심이다.
안정성 측면의 실탄은 알림 동기화 하나(EXT-001)다.
나머지는 복구 가능하거나 영향이 제한적이다.
워크플로 완료 후 위 순서대로 수정하면 두 감사 보고서의 지적이 모두 닫힌다.

## 9. 수정 반영 현황 (2026-12-26, 2차)

EXT-001~008 전건을 수정하고 `tests/test_audit_extended.py`(13개)를 추가했다.
EXT-001은 Discord·이메일을 큐+워커 비동기로 바꾸고 재설정 시 기존 워커를 정리한다.
EXT-002는 단일모드 임계를 `ensemble_threshold`로 통일하고 청산 임계를
`StrategyConfig`·`Config` 상수로 노출했으며 ADX 게이트 차단 이유를 명시했다.
EXT-003은 손실 가드 분모를 자정 equity 우선·로그인 잔고 폴백으로 바꿨다.
EXT-004는 프리셋 키 충돌 시 숫자 접미사로 분리 저장한다.
EXT-005는 앱 로그를 로테이션하고 lifecycle jsonl을 10MB 기준으로 순환한다.
EXT-006은 백테스트 리포트에 가정(90% 올인·단일포지션·수수료율)을 명시했다.
EXT-007은 페이퍼 시세를 네이티브 클라이언트 우선으로 조회한다.
EXT-008은 `failed_components`를 출력에 명시했다.
최종 검증: 전체 pytest 344 passed·5 skipped(종료코드 0),
pyright 0 errors·0 warnings. 커밋 없이 uncommitted 상태로 두었다.
