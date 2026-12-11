# TaskPilot v3.0

TaskPilot은 마감·선행 업무·예상 소요 시간의 불확실성을 함께 고려해 개인 업무의 실행 순서와 오늘의 계획을 돕는 Streamlit 기반 업무 관리 도구입니다. 업무를 자연어로 입력하면 업무명·마감일·예상 시간을 추출하고, 규칙 기반 중요도와 일정 위험을 근거와 함께 제시합니다.

- 공개 서비스: <https://taskpilot-v3.streamlit.app>
- GitHub 저장소: <https://github.com/yeondoo-star/TaskPilot>

> 공개 서비스는 **합성 데이터만 사용하는 체험형 데모**입니다. 실제 개인정보, 회사 기밀, 고객 정보를 입력하지 마세요.

## 해결하려는 문제와 대상 사용자

마감일, 업무 중요도, 선행 업무, 예상 시간이 여러 메모·문서에 흩어져 있으면 무엇을 먼저 실행할지 판단하기 어렵습니다. 특히 예상 시간이 단일 값이 아니라 범위일 때, 오늘 계획에는 무리가 없더라도 마감 전 완료 위험을 놓칠 수 있습니다.

TaskPilot은 마감 업무가 있는 개인 실무자와 프로젝트 단위로 업무를 관리하는 사용자를 대상으로 다음 판단을 지원합니다.

- 자연어로 기록한 업무에서 등록에 필요한 정보를 빠르게 추출
- 최소·평균·최대 예상 시간으로 실행 가능성, 오늘 계획, 마감 위험을 분리해 판단
- 중요도·마감·상태·선행 업무를 함께 반영한 스마트 우선순위 제안
- 근거를 확인한 뒤 사용자가 업무를 등록·수정·삭제

## 주요 기능

### 업무와 프로젝트 관리

- 프로젝트·담당자·업무 상태·마감일·선행 업무를 포함한 업무 등록·수정·삭제
- 업무명·설명 검색, 프로젝트·담당자·상태 필터, 마감일순 정렬
- 상태별 현황, 프로젝트 진행률, 담당자별 미완료 업무량, 마감 현황 대시보드
- 기간 선택형 주간 보고서 미리보기 및 Markdown·CSV 요약 다운로드

### 자연어 업무 등록과 시간 범위

- 한국어 자연어에서 업무명, 마감일, 최소·최대 예상 시간을 추출
- `3~6시간`, `3시간에서 6시간`, `빠르면 3시간 늦으면 6시간`, `한/두/세 시간`, `반나절`, `하루` 등 시간 표현 처리
- 등록·수정 화면에서 최소·최대 시간을 입력하면 평균 시간을 자동 계산
- 시간 역할을 다음과 같이 구분
  - **최소 시간**: 기본 등록과 실행 가능성 판단
  - **평균 시간**: 오늘 업무 계획 배정
  - **최대 시간**: 마감 전 일정 위험 판단
- 평균 시간은 별도 입력·저장하지 않으며 `(최소 + 최대) / 2`로 계산

### 규칙 기반 중요도·일정 위험·스마트 우선순위

- 외부 LLM/API 없이 업무명과 설명의 한국어 규칙으로 중요도 `1~5` 자동 산정 및 판단 근거 표시
- 사용자 중요도 보정과 자동 평가 이력 보존
- 완료 업무와 미완료 선행 업무가 있는 업무는 추천 대상에서 제외
- KST 기준 가용 시간을 사용해 일정 위험 반영
  - 기본 가정: 평일 8시간, 주말 0시간
  - 미래 마감은 마감일을 포함해 계산
  - 최소 시간이 가용 시간을 넘으면 `+3`, 평균 시간이 넘으면 `+2`, 최대 시간이 가용 시간 이상이면 `+1`
  - 이미 마감된 업무에는 마감 초과 점수와 중복되지 않도록 시간 위험 보정을 추가하지 않음
- 스마트 우선순위와 한국어 판단 근거 표시

### 오늘 계획

- 사용자가 선택한 오늘 가용 시간 안에서 미완료·실행 가능한 업무를 배정
- 평균 예상 시간을 기준으로 계획 시간을 합산
- 최소·평균·최대 합계와 최대 시간 기준 초과 가능 시간을 함께 표시
- 선택한 가용 시간은 오늘 계획과 스마트 우선순위의 일정 위험 판단에 공통 반영

## 공개 데모와 로컬 CSV 모드

| 구분 | 공개 데모 모드 | 로컬 CSV 모드 |
| --- | --- | --- |
| 활성화 | `TASKPILOT_PUBLIC_DEPLOYMENT=true` | `TASKPILOT_MODE=local` 및 `TASKPILOT_ALLOW_LOCAL_STORAGE=true` |
| 데이터 | 추적되는 합성 샘플로 생성한 세션 데이터 | 로컬 `data/tasks.csv`, `data/projects.csv` |
| 서버 CSV 접근 | 읽기·쓰기 차단 | 로컬 런타임 CSV 읽기·쓰기 |
| 지속성 | 동의한 현재 브라우저의 Local Storage | 로컬 CSV |
| 용도 | 공개 기능 체험 | 단일 사용자 로컬 사용 |

`TASKPILOT_PUBLIC_DEPLOYMENT=true`가 설정되면 다른 모드 값과 무관하게 공개 데모 모드가 강제됩니다. 따라서 공개 배포 환경은 서버의 로컬 CSV를 읽거나 저장하지 않습니다.

### 공개 데모의 브라우저 저장 정책

공개 데모는 저장 동의 없이도 임시 체험할 수 있습니다. 동의한 경우에만 현재 브라우저의 Local Storage에 TaskPilot 전용 데이터가 저장됩니다.

- 저장 동의 전에는 업무 데이터를 브라우저에 영속 저장하지 않음
- 저장 데이터는 브라우저별로 격리되며 다른 사용자와 공유되지 않음
- 마지막 **업무 변경 시점**부터 7일 후 만료; 단순 접속·조회·새로고침은 만료 시점을 연장하지 않음
- 만료 또는 유효성 검증 실패 데이터는 다음 접속·복원 시 삭제하고 합성 데모 데이터로 전환
- 사용자는 사이드바에서 데이터 초기화 또는 저장 동의 철회·데이터 삭제 가능
- 브라우저 payload는 신뢰할 수 없는 입력으로 처리해 스키마·자료형·범위를 검증
- 동의마다 새 generation token을 발급하고, Web Locks API로 `read`·`grant`·`write`·`remove`를 직렬화
- Web Locks API를 사용할 수 없으면 영속 저장을 하지 않고 임시 체험으로 처리

동일한 유효 동의 토큰을 가진 여러 탭이 동시에 서로 다른 업무를 수정하면 브라우저 Local Storage 특성상 마지막 저장이 남을 수 있습니다. 협업·로그인·사용자별 서버 데이터 분리는 현재 제공하지 않습니다.

## 설치 및 실행

다음 절차는 새로운 Python 3.11 환경을 기준으로 합니다. Windows에서는 WSL 또는 PowerShell 환경에 맞게 가상환경 실행 경로를 조정하세요.

### 1. 저장소 준비 및 의존성 설치

```bash
git clone https://github.com/yeondoo-star/TaskPilot.git
cd TaskPilot
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
```

테스트까지 실행하려면 개발 의존성을 설치합니다.

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
```

### 2. 로컬 CSV 모드용 합성 샘플 초기화

실제 런타임 CSV는 Git 추적에서 제외됩니다. 로컬 CSV 모드 최초 실행 전에만 추적되는 합성 샘플을 런타임 파일로 복사합니다.

```bash
./.venv/bin/python scripts/init_sample_data.py
```

- 생성 파일: `data/tasks.csv`, `data/projects.csv`
- 원본 샘플: `data/sample_tasks.csv`, `data/sample_projects.csv`
- 기존 런타임 CSV가 있으면 보호를 위해 초기화가 중단됩니다.
- 합성 샘플로 명시적으로 재설정할 때만 `--force`를 사용합니다.

```bash
./.venv/bin/python scripts/init_sample_data.py --force
```

### 3-A. 공개 데모 모드로 실행

이 모드는 공개 배포와 같은 정책을 검증할 때 사용합니다. CSV 초기화는 필요하지 않습니다.

```bash
TASKPILOT_PUBLIC_DEPLOYMENT=true \
  ./.venv/bin/streamlit run app.py \
  --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

브라우저에서 <http://127.0.0.1:8501>을 엽니다.

### 3-B. 로컬 CSV 모드로 실행

로컬 단일 사용자 데이터를 사용하려면 먼저 2단계의 합성 샘플 초기화를 수행합니다.

```bash
TASKPILOT_MODE=local TASKPILOT_ALLOW_LOCAL_STORAGE=true \
  ./.venv/bin/streamlit run app.py \
  --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

## 테스트와 운영 분석·검증

전체 자동 회귀 테스트와 정적 확인은 다음과 같이 실행합니다.

```bash
./.venv/bin/python -m pytest tests -q -p no:cacheprovider
./.venv/bin/python -m py_compile app.py taskpilot/*.py scripts/init_sample_data.py
./.venv/bin/python -m pip check
```

v3.0 최종 병합 후 기준선은 전체 pytest **108 passed**입니다. 테스트 수와 결과는 의존성 업데이트 또는 테스트 추가에 따라 달라질 수 있으므로, 제출·배포 전에는 위 명령을 다시 실행해 실제 결과를 확인해야 합니다.

Hermes 에이전트는 개발 단계에서 다음의 읽기 전용 운영 분석·검증 역할을 수행했습니다.

- `scripts/analyze_demo_data.py`: 합성 데모 데이터의 상태·마감 초과·선행 관계 분석
- `scripts/verify_v3_results.py`: 추천 정렬, 계획 가용 시간, 완료·미완료 선행 업무 제외 정책 검증
- [Hermes 운영 분석·검증 증빙](docs/hermes_operations_validation.md): 역할, 실제 실행 결과, 안전성 범위
- [개발 기록](docs/development_log.md): 구현, 테스트, 수동 검증, 배포 확인 기록

두 스크립트는 `DemoSessionStore` 기반의 합성 데이터만 읽으며, 로컬 CSV를 읽거나 쓰지 않고 외부 API·DB를 호출하지 않습니다.

## 보안과 공개 저장소 정책

- GitHub에는 합성 샘플 `data/sample_tasks.csv`, `data/sample_projects.csv`만 포함
- `data/tasks.csv`, `data/projects.csv`는 로컬 런타임 데이터로 Git 추적 제외
- `.env`, `.streamlit/secrets.toml`, 가상환경, 로컬 백업, 로그는 Git 추적 제외
- 공개 저장소와 공개 데모에 실제 회사·고객 정보, 개인정보, API 키, 토큰, 비밀번호를 포함하지 않음
- 외부 API나 DB 환경변수는 현재 필요하지 않음. 향후 필요해지면 `.env.example`에는 이름·설명만 두고 실제 값은 `.env` 또는 Streamlit Community Cloud Secrets에만 설정
- `eval()`, `new Function()` 등 동적 코드 실행이나 임의 JavaScript 실행 기능을 제공하지 않음

## 현재 구현 범위와 향후 개선 사항

### 현재 구현됨

- 자연어 업무 등록, 최소·평균·최대 시간 기반 일정 판단, 스마트 우선순위, 오늘 계획
- 선행 업무·상태·마감·중요도를 반영한 업무 관리와 보고서
- 공개 데모의 합성 데이터 격리, 명시적 저장 동의, 브라우저 저장 검증, 7일 TTL, 철회·삭제
- 로컬 CSV 기반 단일 사용자 모드
- 자동 테스트, 사용자 수동 검증 기록, Hermes 합성 데이터 분석·정책 검증

### 향후 개선 대상

- 로그인, 권한 관리, 협업, 사용자별 서버 데이터 분리
- 다중 탭 동시 편집의 충돌 해결 정책
- 공휴일·회의·휴가·개인별 근무 시간까지 반영하는 가용 시간 모델
- 외부 캘린더·업무 시스템 연동과 알림·반복 실행 운영
- 복잡한 업무 맥락에 대한 중요도 규칙 검토 및 사용자 피드백 기반 개선

## 라이선스

이 프로젝트는 [MIT License](LICENSE)를 적용합니다.
