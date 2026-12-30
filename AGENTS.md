# Upbit Pro Algo-Trader 작업 안내

이 저장소에서 작업하는 에이전트는 `CLAUDE.md`를 개발 기준으로 따른다.
보조 메모는 `GEMINI.md`, 남은 과제는 `specs/001-ui-ux-overhaul/followups.md`를 본다.

## 핵심 규칙

- 실행 진입점은 `python upbit_trader.py`만 유지한다. 새 구현은 `upbit_autotrader.*`에 둔다.
- `ui_controller.py`·`trading_controller.py`는 facade를 유지한다.
- 설정 키를 추가하면 `controllers/settings_field_specs.py`에 FieldSpec을, 툴팁은 `Config.TOOLTIPS`에 추가한다.
- JSON 영속화는 원자 저장(tmp + `os.replace`)을 공유 헬퍼로 통일한다.
- 명시적 요청 없이 커밋·푸시하지 않고 작업물을 uncommitted 상태로 둔다.
- 로그·주석은 한국어 스타일을 유지한다.
- 업비트 공식 API 규격 변경 반영을 최우선으로 한다. 규격과 코드가 다르면 공식 문서(공지·개발자 문서)를 정본으로 보고 코드를 먼저 고치고, 다른 개선은 그 다음에 다룬다.

## 검증

```bash
python -m pytest -q
python -m pyright
pre-commit run --all-files
```

## 참고 문서

- `IMPLEMENTATION_GAP_REVIEW_2026-04-27.md`
- `PYUPBIT_DEPENDENCY_REVIEW.md`
- `legacy_wrappers/README.md`
