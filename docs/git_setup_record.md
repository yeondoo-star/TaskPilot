# GitHub 공개 준비 작업 기록

- 기록 시각: 2026-12-09T14:06:07+09:00
- 작업 범위: 기말 프로젝트 2단계의 Git 초기화 및 공개 준비 파일 구성
- 상태: **MIT License 적용 승인 후, 최초 커밋·원격 저장소 생성·업로드 실행 전**

## 보존 검증

- 중간고사 스냅샷: `/home/yeondoo/TaskPilot-midterm-backup-20261209-105042/TaskPilot_midterm_snapshot.tar.gz`
- 아카이브 무결성 검사: 통과
- 아카이브 SHA-256: `7252ccc108a41ea1bece4d78d20eb6c39ecbdd500aa96c5745ba5cf7c522302`
- 아카이브에 `TaskPilot/data/tasks.csv`, `TaskPilot/data/projects.csv` 포함 확인

## Git 구성 현황

- 로컬 Git 저장소 초기화 완료
- 기본 브랜치: `main`
- 원격 저장소: 아직 없음
- GitHub `yeondoo-star/TaskPilot`: 생성 전 확인
- Git 작성자 이름·이메일: 미설정으로 확인되어, 임의 설정하지 않음

## 데이터 공개 정책

- 로컬 런타임 데이터 `data/tasks.csv`, `data/projects.csv`는 Git 추적에서 제외
- 공개 가능한 합성 샘플 `data/sample_tasks.csv`, `data/sample_projects.csv`를 별도 추가
- `scripts/init_sample_data.py`가 합성 샘플을 로컬 런타임 CSV로 복사
- 기존 런타임 CSV가 있으면 기본 동작에서 덮어쓰지 않음

## 공개 준비 파일

- `.gitignore`: 가상환경·캐시·백업·비밀정보·런타임 CSV 제외
- `.env.example`: 현재 외부 API/DB 환경변수 미사용 안내
- `requirements.txt`: 런타임 패키지(Streamlit, pandas)
- `requirements-dev.txt`: 테스트 패키지(pytest) 분리
- `README.md`: 설치·실행·테스트·합성 데이터·제약사항 문서화
- `LICENSE`: 프로젝트 소유자 승인 후 MIT License 적용

## 검증 기록

- 기존 자동 테스트: `22 passed in 0.82s`
- 신규 합성 데이터 초기화 테스트 포함 전체: `23 passed in 1.08s`
- Python 문법 검사: `app.py`, `taskpilot/*.py`, `scripts/init_sample_data.py` 통과
- 커밋 후보 21개 파일 보안 검사: API 키·토큰·비밀번호·개인키·이메일·전화번호 패턴 미발견

## 승인된 실행 항목

- Git 작성자: `yeondoo-star` (로컬 TaskPilot 저장소에만 적용)
- MIT License 적용
- 최초 커밋 생성
- 비공개 GitHub 저장소 `yeondoo-star/TaskPilot` 생성 및 업로드
- 중간고사 보존 태그 `v2.1` 생성
- `final-development` 브랜치 생성
