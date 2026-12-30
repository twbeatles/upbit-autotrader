# Upbit Pro Algo-Trader 작업 메모

이 문서는 자동화 작업자가 프로젝트를 이해하기 위한 보조 가이드입니다. 상세 개발 기준은 `CLAUDE.md`를 우선합니다.

## 핵심 원칙

- 실행 진입점은 `upbit_trader.py`입니다.
- 새 코드는 `upbit_autotrader.*`에 둡니다.
- 이전 import 호환은 `legacy_wrappers/`에서 유지합니다.
- 주문, 리스크, 설정 schema 변경은 테스트를 함께 추가합니다.
- 업비트 공식 API 규격 변경 반영이 다른 작업보다 우선합니다(규격과 코드가 다르면 문서를 정본으로).

## 주요 검증

```bash
python -m pytest -q
python -m pyright
pre-commit run --all-files
```

문서와 텍스트 파일은 UTF-8을 사용하며 `tests/test_text_integrity.py`로 확인합니다.

## 참고 문서

- `IMPLEMENTATION_GAP_REVIEW_2026-04-27.md`
- `PYUPBIT_DEPENDENCY_REVIEW.md`
- `legacy_wrappers/README.md`
- `specs/001-ui-ux-overhaul/followups.md` (UI/UX 남은 과제)

<!-- SPECKIT-AGENT-GUIDE:START -->

## Spec Kit / Spec-Driven Development (AI 에이전트 필독)

> 이 블록은 GitHub Spec Kit 활성화 및 기능 명세 작업 결과를 AI 에이전트가 바로 쓰도록 정리한 안내입니다.
> 수정 시 마커 주석을 유지하세요. 스크립트/후속 세션이 이 구간을 갱신합니다.

### 이 저장소 상태

- **프로젝트**: `upbit-autotrader`
- **Spec Kit 초기화**: `.specify/ 있음`
- **에이전트 스킬**: Grok=True, Claude=True, Codex/Agy(.agents)=True
- **기능 명세**: `specs/001-ui-ux-overhaul/` (UI/UX 개선, 작업 완료). 남은 과제는 같은 폴더의 `followups.md`

### 에이전트가 먼저 읽을 파일

1. `.specify/` 및 `.grok/skills` / `.claude/skills` / `.agents/skills` 의 `speckit-*`
2. 기능 작업 시작 시 `/speckit-specify` 로 `specs/00N-...` 생성

### 권장 워크플로 (스킬 / 슬래시 커맨드)

| 단계 | 커맨드 (Grok/Claude 등) | 산출 |
|------|-------------------------|------|
| 원칙 | `/speckit-constitution` | `.specify/memory/constitution.md` |
| 명세 | `/speckit-specify` | `specs/<id>/spec.md` |
| 계획 | `/speckit-plan` | `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md` |
| 작업 | `/speckit-tasks` | `tasks.md` |
| 구현 | `/speckit-implement` | 코드 (tasks 순서) |
| 갭점검 | `/speckit-converge` | `tasks.md` 에 Phase Convergence **append-only** |

- Codex skills 모드: `$speckit-specify` 형태일 수 있음
- 스킬 파일: `.grok/skills/speckit-*/SKILL.md`, `.claude/skills/speckit-*/SKILL.md`

### 작업 규칙 (에이전트)

1. **새 기능/큰 변경 전** 활성 `spec.md`·`tasks.md` 를 읽고, 없으면 specify→plan→tasks 순으로 만든다.
2. **구현은 tasks.md 체크리스트**를 따른다. 완료 시 `- [ ]` → `- [x]`.
3. **`/speckit-converge` 는 tasks.md 를 rewrite 하지 않는다** — 잔여 갭만 하단 Phase 로 append.
4. brownfield 프로젝트는 상당 기능이 이미 있을 수 있다. 중복 구현 전에 코드·`[x]` 태스크를 확인한다.
5. 웹/데스크톱 패리티 등 **out-of-scope Assumptions** 는 새 feature 로 분리하는 것을 선호한다.
6. 기본 integration 은 **grok** 이며, 동일 레포에 claude / codex / agy 스킬도 multi-install 되어 있을 수 있다.

### 관련 링크

- Spec Kit: https://github.com/github/spec-kit
- 로컬 CLI: `specify` (uv tool, 버전은 `specify version`)

<!-- SPECKIT-AGENT-GUIDE:END -->
