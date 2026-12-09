# TaskPilot v2.1

TaskPilot은 프로젝트·담당자·업무 상태·마감·우선순위를 통합 관리하는 Streamlit 기반 업무 관리 MVP입니다. 업무명과 설명을 바탕으로 중요도를 규칙 기반으로 자동 평가하고, 마감일·예상 소요시간·상태를 함께 반영하여 우선순위 추천을 제공합니다.

> 현재 버전은 단일 사용자 로컬 CSV 기반 MVP입니다. 공개 배포 환경의 영속 저장소, 로그인, 협업 기능은 아직 구현하지 않았습니다.

## 주요 기능

- 업무 등록·수정·삭제와 프로젝트·담당자·상태 관리
- 업무명·설명 검색, 프로젝트·담당자·상태 필터, 마감일순 정렬
- 규칙 기반 자동 중요도 평가(1~5점)와 한국어 판단 근거 표시
- 사용자 중요도 보정 및 자동 평가 이력 보존
- 스마트 우선순위 TOP 3 추천
- 상태별 현황, 프로젝트 진행률, 담당자별 미완료 업무량, 마감 현황 대시보드
- 기간 선택형 주간 보고서 미리보기 및 Markdown·CSV 요약 다운로드

## 자동 중요도 및 우선순위 기준

신규 업무는 외부 LLM/API 없이 업무명과 설명의 한국어 규칙을 평가해 중요도 `1~5`를 자동 산정합니다. 마감일과 예상 소요시간은 중요도 점수에는 넣지 않고, 스마트 추천 점수에서 별도로 반영합니다.

```text
스마트 추천 점수
= 중요도 × 2
+ 마감 임박 점수
+ 마감 초과 가중치
+ 실행 가능성 점수
+ 상태 점수
```

- 실제 서비스 장애·긴급 복구 등 영향이 큰 상황은 높은 중요도로 평가합니다.
- 개발·구축·배포는 일반적으로 중간 중요도로 평가하며, 고객 또는 서비스 영향 근거가 있으면 높게 반영합니다.
- 문서화·교육·정리 맥락은 실제 장애 대응과 구분합니다.
- 완료 업무는 추천 대상에서 제외하고, 동점은 마감일과 업무 ID 순으로 정렬합니다.

## 설치 및 실행

### 1. 저장소 준비

```bash
git clone https://github.com/yeondoo-star/TaskPilot.git
cd TaskPilot
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

> GitHub 저장소가 생성·업로드되기 전에는 위 URL을 사용할 수 없습니다.

### 2. 합성 샘플 데이터 초기화

실제 런타임 CSV는 Git에서 제외합니다. 최초 실행 전, 추적되는 합성 샘플을 로컬 런타임 데이터로 복사합니다.

```bash
./.venv/bin/python scripts/init_sample_data.py
```

- 생성 파일: `data/tasks.csv`, `data/projects.csv`
- 원본 샘플: `data/sample_tasks.csv`, `data/sample_projects.csv`
- 기존 런타임 CSV가 있으면 보호를 위해 초기화가 중단됩니다.
- 합성 샘플로 재설정하려는 경우에만 `--force`를 사용합니다.

```bash
./.venv/bin/python scripts/init_sample_data.py --force
```

### 3. 모드 선택 및 앱 실행

로컬 CSV 모드는 기존과 같이 실행합니다.

```bash
TASKPILOT_MODE=local TASKPILOT_ALLOW_LOCAL_STORAGE=true ./.venv/bin/streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

공개 배포는 서버 환경변수 `TASKPILOT_PUBLIC_DEPLOYMENT=true`를 반드시 설정합니다. 이 값이 있으면 `TASKPILOT_MODE=local` 또는 잘못된 모드 값이어도 세션 기반 데모 모드로 강제됩니다.

```bash
TASKPILOT_PUBLIC_DEPLOYMENT=true ./.venv/bin/streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

데모 모드는 추적되는 합성 샘플에서 KST 접속일 기준 마감일을 생성하고 `st.session_state`에만 보관합니다. 로컬 `data/tasks.csv`와 `data/projects.csv`를 읽거나 쓰지 않으며, 세션 종료·앱 재시작 시 데이터가 사라질 수 있습니다.

브라우저에서 `http://127.0.0.1:8501`로 접속합니다.

## 테스트

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
./.venv/bin/python -m py_compile app.py taskpilot/*.py scripts/init_sample_data.py
./.venv/bin/python -m pytest tests -q -p no:cacheprovider
```

v2.1 중간고사 MVP 검증 기준은 전체 pytest `22 passed`였습니다. Git 공개 준비 과정에서는 샘플 데이터 초기화 검증을 추가로 포함합니다.

## 합성 데이터 및 보안 정책

- GitHub에는 `data/sample_tasks.csv`, `data/sample_projects.csv`만 포함합니다.
- `data/tasks.csv`, `data/projects.csv`는 로컬 런타임 데이터이며 Git 추적에서 제외합니다.
- 저장소에는 실제 회사·고객 정보, 개인정보, API 키, 토큰, 비밀번호를 포함하지 않습니다.
- 현재 외부 API나 DB 환경변수는 필요하지 않습니다. 향후 환경변수가 필요해질 경우 `.env.example`에는 키 이름과 설명만 두고, 실제 값은 `.env` 또는 Streamlit Community Cloud Secrets에만 설정합니다.

## 현재 한계 및 배포 유의사항

- CSV 단일 사용자 구조이므로 동시 편집, 로그인, 권한, 사용자별 데이터 분리를 제공하지 않습니다.
- Streamlit Community Cloud에서 로컬 파일 변경은 영구 저장되지 않을 수 있고, 재배포·재시작 시 초기화될 수 있습니다.
- 공개 체험형 서비스로 전환하려면 사용자별 독립 세션, 합성 데이터 기반 데모 모드, 외부 영속 저장소를 별도로 구현해야 합니다.
- 자동 중요도 평가는 고정된 한국어 규칙 기반이므로 복잡한 업무 맥락은 사용자가 보정해야 합니다.

## 라이선스

이 프로젝트는 [MIT License](LICENSE)를 적용합니다.
