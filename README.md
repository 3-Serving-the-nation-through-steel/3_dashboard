# ROLL WATCH | 냉간압연 공정 학습 대시보드

냉간압연을 처음 배우는 신입사원이 코일 한 건을 따라가며 공정 수치를 읽고, 이상 사례를 판단하는 근거를 연습하는 Streamlit 교육 앱입니다.

- 냉간압연 미리보기 후 사전 문항 10개를 풀고 정상 공정 이해로 넘어갑니다. 학습 평가에서 사후 문항 10개를 제출하면 두 평가의 답안과 해설을 확인할 수 있습니다.
- 정상 공정 학습에서 코일을 선택하고 다섯 스탠드의 관측값을 정상 참고값과 비교합니다.
- 공정 용어 사전에서 설비와 공정 용어를 그림과 함께 찾아봅니다.
- 이상 사례 분석에서 관측값을 보고 근거를 작성한 뒤 AI 분류 결과와 원본 라벨을 비교합니다.
- 대응 훈련과 학습 평가에서 관측 내용을 정리하고 학습 결과를 확인합니다.

## 로컬 실행

1. Python과 pip가 설치된 PC에서 이 저장소 폴더를 VS Code로 열고 터미널을 엽니다. 터미널의 현재 폴더에 `app.py`와 `requirements.txt`가 있어야 합니다.
2. 아래 두 명령을 한 줄씩 실행합니다.

   ```shell
   python -m pip install -r requirements.txt
   python -m streamlit run app.py --server.address=localhost
   ```

3. 터미널에 표시되는 `Local URL`을 브라우저에서 엽니다.

**로컬에서 빠르게, 팀 기록 DB를 건드리지 않고 실행하기.** `.streamlit/secrets.toml`에 `[connections.records]`(팀 외부 DB)가 있으면 로컬 실행도 외부 DB를 씁니다. 그러면 화면을 바꿀 때마다 DB를 오가느라 느리고, 시험으로 만든 학습자가 팀 DB에 남습니다. 내 PC의 `.streamlit/secrets.toml` **맨 위**(어떤 `[...]` 줄보다 위)에 아래 한 줄을 넣으면 로컬 `data/learning_records.db`를 씁니다. 배포 앱의 Secrets에는 넣지 않습니다.

```toml
local_records = true
```

한 번만 로컬 DB로 켜려면 PowerShell에서 `$env:ROLL_WATCH_LOCAL_RECORDS="1"; python -m streamlit run app.py --server.address=localhost`처럼 실행해도 됩니다.

`data/service.db`가 있으면 해당 기준 DB를 사용합니다. 이 브랜치의 v0.2.3으로 로컬 시험을 하려면 **팀 시험 배포** 절의 `[service_preview]` 설정을 `.streamlit/secrets.toml`에 추가합니다. 기준 DB 없이 실행할 때는 `data/cases.json`을, 이 파일도 없으면 저장소의 `sample_data/cases.json` 예제를 사용합니다.

화면 오른쪽 위 **테마 선택**에서 밝게 또는 어둡게를 고를 수 있습니다. 처음 열면 어두운 테마가 적용됩니다.

| 오류 | 확인할 항목 |
| --- | --- |
| `No module named streamlit` | 앱을 실행할 때와 같은 Python 환경에서 `python -m pip install -r requirements.txt`를 실행했는지 확인합니다. |
| `데이터 파일을 확인하세요` | 기본 예제를 쓰는 경우 `sample_data/cases.json`이 있는지 확인합니다. 별도 사례 파일을 넣었다면 `data/cases.json`의 경로와 파일 형식을 확인합니다. |

## 주요 파일

| 경로 | 역할 |
| --- | --- |
| `app.py` | 앱 시작, 사이드바 메뉴와 화면 연결 |
| `course.py` | 메뉴 이름, 메뉴별 완료(잠금) 조건, 화면 이동 |
| `screens_learning.py`, `screens_cases.py`, `screens_assessment.py` | 화면별 코드: 미리보기~용어 사전·A~E / 이상 사례·대응 훈련 / 학습 평가·결과 |
| `coil_views.py` | 코일 수치, 스탠드 표, 편차 그래프 |
| `data_utils.py` | 사례 데이터 로딩과 비교 계산 |
| `sample_data/cases.json` | 기준 DB 없이 실행할 때 쓰는 교육용 예제 사례 |
| `dashboard.html`, `preview.py` | 기존 HTML 대시보드 (보관용) |
| `process_faq.py`, `process_faq.csv` | 공정 질문 도우미의 예상 질문 답변. 예상 질문에 맞는 질문은 이 답변으로 바로 답하고, 그 밖의 질문은 AI(키가 있을 때)로 넘깁니다. 답변은 CSV에서 고칩니다 |
| `app_logging.py` | 로그 설정과 DB 오류 요약 |
| `tests/` | 자동 테스트 (`python -m pytest`) |
| `glossary.py`, `mill_diagram.py` | 공정 용어와 압연기 시각화 |
| `learning.py`, `process_lab.py`, `study_tools.py` | 학습 활동, 공정 탐색과 질문 도우미 |
| `theme.css`, `.streamlit/config.toml` | 화면 스타일과 Streamlit 설정 |
| `theme_picker.html` | 밝게·어둡게 테마 전환 메뉴 |
| `case_journey.py`, `db_bridge.py` | A~E 코일 학습과 SQLite 연동 |
| `requirements.txt` | 설치에 필요한 Python 패키지 목록 |

## 테스트

```shell
python -m pip install -r requirements-dev.txt
python -m pytest
```

테스트는 임시 SQLite 기록 DB를 쓰고 `.streamlit/secrets.toml`을 읽지 않으므로 외부 DB에 기록을 남기지 않습니다. 3D 설비와 공정 그림 컴포넌트는 테스트에서 빈 화면으로 바뀝니다. 화면을 고친 뒤에는 테스트와 함께 실제 앱에서도 확인합니다.

## 로그

앱은 기록 DB 오류를 로그로 남깁니다. 로컬에서는 앱을 실행한 터미널에, Streamlit Community Cloud에서는 **Manage app**의 로그에 표시됩니다. 학습자에게 "저장하지 못했습니다" 같은 안내가 보이면 같은 시각의 로그에서 원인(오류 종류, DB 오류 코드, 연결 오류 메시지)을 확인합니다.

```text
2026-12-10 16:40:01 ERROR [roll_watch.records_db] 기록 DB 처리 실패 (외부 PostgreSQL) · OperationalError · OperationalError · connection to server ... failed
2026-12-10 16:40:01 ERROR [roll_watch.study_session] 학습 위치 저장 실패 · 화면=학습 평가
```

로그에는 학습 코드, 세션 키, 닉네임, 답안과 SQL 값을 남기지 않습니다. 연결 주소의 비밀번호는 `***`로 가립니다. 자세한 로그가 필요하면 `ROLL_WATCH_LOG_LEVEL=DEBUG`로 실행합니다.

## 기준 데이터와 학습 기록

배포 브랜치에는 읽기 전용 기준 DB `data/service.db`를 포함합니다. 팀에서 전달한 시험 빌드는 첫 화면에 **RFbaseline v0.2**로 표시됩니다. 정식 빌드로 교체할 때도 앱 시작 화면의 모델 버전을 확인합니다.

예측 결과가 있는 확정 사례가 등록되면 **A~E 코일 학습**이 표시됩니다. 팀 시험 앱에서는 설정을 켜서 v0.2.3의 후보 사례도 열 수 있습니다. 교육 자료와 문항은 검토를 통과한 항목을 표시합니다. 사례 문항을 마치면 화면 E에서 해당 학습 세션의 기록을 CSV로 내려받을 수 있습니다. 기준 DB가 없거나 `ROLL_WATCH_USE_SQLITE=0`으로 실행하면 내장 예제 모드가 열립니다.

첫 화면의 **학습자** 탭에서 닉네임을 입력하고 **학습 코드 발급**을 누릅니다. 받은 7자리 코드를 보관한 뒤 **학습 시작**을 누릅니다. 코드는 영문 대문자 1개와 숫자 6자리로 구성됩니다. 다시 들어오면 같은 코드로 **이어서 학습** 또는 **내 학습 기록**을 선택합니다. 이전에 발급된 코드도 사용할 수 있습니다. 마지막으로 연 학습 화면, 진행 단계와 제출한 답안을 저장합니다. 보고 연습에서 입력 중인 문장은 **임시 저장**으로 보관할 수 있습니다. 왼쪽의 **저장하고 나가기**로 코드 입력 화면에 돌아갑니다.

학습 기록 저장 위치는 왼쪽 메뉴에 표시됩니다. Secrets에 `[connections.records]`가 있으면 PostgreSQL에 기록합니다. 로컬에서는 Git에서 제외되는 `data/learning_records.db`에 기록합니다. 기존에 `data/local.db`를 보관한 PC에서는 첫 실행 시 해당 파일의 기록을 복사합니다. 기존 버전에서 저장 위치가 기록되지 않은 코드는 첫 화면부터 시작합니다. `.streamlit/secrets.toml`은 Git에서 제외합니다.

## 교육 담당자

로컬 `.streamlit/secrets.toml` 또는 Community Cloud Secrets에 담당자별 설정을 추가합니다. 코드에는 영문·숫자를 합쳐 12자 이상인 무작위 값을 지정합니다. `all_learners = true`는 담당자에게 전체 학습 기록을 열어 줍니다. 기존 `groups` 설정으로 범위를 지정한 계정은 지정된 기록을 조회합니다.

```toml
[training_staff.trainer_1]
name = "교육 담당자"
code = "" # 여기에 발급한 무작위 코드 입력
all_learners = true
```

첫 화면의 **교육 담당자** 탭에서 발급받은 코드를 입력하면 **교육 현황**, **학습자 기록**, **제출물 검토**가 열립니다. 담당자가 저장한 인계 보고 피드백과 A·B형 평가 채점 결과는 학습자가 자기 코드로 **내 학습 기록**을 열어 확인합니다.

발표용 로컬 계정에 `show_code_on_login = true`를 추가하면 담당자 코드 입력칸 아래에 코드를 표시합니다. 이 설정은 로컬 시연에서만 쓰고 Cloud Secrets에는 넣지 않습니다.

### 시연용 신입사원 로그인

`ROLL_WATCH_REQUIRE_LOGIN=1`로 실행하면 학습 화면 앞에 로그인 화면을 표시합니다. 계정은 Secrets에 지정합니다. 계정이 없으면 로그인 화면에 설정 안내가 표시됩니다.

```toml
[demo_login]
username = "trainee"
password = "" # 시연용 비밀번호
show_on_login = true # 로그인 화면에 계정을 표시할 때만
```

## 팀 시험 배포

1. 최신 코드와 사전·사후 검토 결과가 반영된 `data/service.db`를 담은 PR을 검토한 뒤 `main`에 병합합니다. 이번 기준 DB는 DB v0.2.10 r2(콘텐츠 승인 시각 10:49 · 본문 끝 문구 정정)이고 SHA-256 앞 8자리는 `4b14ad6e`입니다. PR에 검증에 사용한 Python 버전을 기록합니다.
2. 개발용 `appa-service`와 운영용 `appa-edu`에 병합된 `main`의 `schema_local_postgres.sql`이 적용돼 있는지 확인합니다. 시험 앱은 개발용 `appa-service`의 `production` 브랜치, `neondb` 데이터베이스를 사용합니다.
3. Streamlit Community Cloud에서 저장소 `3-Serving-the-nation-through-steel/3_dashboard`, 브랜치 `main`, 실행 파일 `app.py`를 선택합니다. **Advanced settings → Secrets**에 개발용 풀링 연결 주소를 입력합니다.

   ```toml
   [connections.records]
   url = "" # 실제 개발용 주소를 Cloud Secrets에 입력합니다.
   ```

   주소 형식은 `postgresql+psycopg2://…?sslmode=require`입니다. v0.2.3의 후보 사례를 확인하는 팀 전용 시험 앱에는 다음 설정도 추가합니다.

   ```toml
   [service_preview]
   preview_candidates = true
   ```

   교육 자료와 사전·사후 문항은 교육 검토를 통과한 항목을 표시합니다.

### 시험 앱에서 기록 확인

사이드바의 **학습 기록 저장 · 외부 PostgreSQL**을 확인하고 시험 별칭은 `[시험]` 또는 `TEST_`로 시작합니다(교육 담당자 화면의 "시험 학습자 빼고 보기"가 둘 다 뺍니다).

| 항목 | 확인 방법 |
| --- | --- |
| A 저장 | 사례를 열고 예비 판단을 제출합니다. Neon에서 해당 시험 세션과 학습 진도, 판단을 확인합니다. 사전·사후 문항을 각 10개 푼 뒤 저장된 답안과 제출 시각을 확인합니다. |
| B 재조회 | 시크릿 창에서 같은 코드로 판단과 제출 답안을 확인합니다. |
| C 이어하기 | 사례 중간에서 창을 닫은 뒤 같은 코드로 열어 저장 위치와 AI 결과 공개 상태를 확인합니다. |
| D 재시작 | 학습자가 없는 시간에 Cloud 앱을 재시작하고 B와 C를 다시 확인합니다. |
| E 사용자 구분 | 시험 코드 두 개를 동시에 사용하고 틀린 코드로도 접속해 기록의 접근 범위를 확인합니다. |
| F 다른 기기 | 두 PC와 휴대폰의 와이파이·LTE에서 접속과 A~E 흐름을 확인합니다. |

시험 결과에는 앱 URL, 배포 커밋, `service.db` 지문, Neon 프로젝트와 브랜치, A~F 결과를 기록합니다. 기준 DB를 교체할 때는 시험 앱에서 문항과 기록 저장을 다시 확인합니다. 운영 전환 시 `appa-edu` 연결을 설정하고 후보 사례 시험 옵션을 끈 뒤 같은 검증을 반복합니다.

로컬에서는 `python check_records_db.py`로 구성된 PostgreSQL 연결을, `python check_records_db.py --sqlite data/local_test.db`로 예비 SQLite 모드를 확인할 수 있습니다.

[Streamlit Community Cloud Secrets 설정](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)

코드를 수정할 때는 작업 브랜치에서 커밋한 뒤 `main`을 대상으로 PR을 엽니다. 팀 협업 절차는 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.
