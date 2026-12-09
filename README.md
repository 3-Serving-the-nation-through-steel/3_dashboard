# ROLL WATCH | 냉간압연 공정 학습 대시보드

냉간압연을 처음 배우는 신입사원이 코일 한 건을 따라가며 공정 수치를 읽고, 이상 사례를 판단하는 근거를 연습하는 Streamlit 교육 앱입니다.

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

앱은 저장소에 포함된 `dashboard.html`의 교육용 사례로 바로 실행됩니다. 팀에서 별도 사례 파일을 전달받았다면 저장소의 `data/cases.json` 경로에 넣으세요. 앱은 그 파일을 우선 사용합니다.

화면 오른쪽 위 **테마 선택**에서 밝게 또는 어둡게를 고를 수 있습니다. 처음 열면 어두운 테마가 적용됩니다.

| 오류 | 확인할 항목 |
| --- | --- |
| `No module named streamlit` | 앱을 실행할 때와 같은 Python 환경에서 `python -m pip install -r requirements.txt`를 실행했는지 확인합니다. |
| `데이터 파일을 확인하세요` | 기본 예제를 쓰는 경우 `dashboard.html`이 `app.py` 옆에 있는지 확인합니다. 별도 사례 파일을 넣었다면 `data/cases.json`의 경로와 파일 형식을 확인합니다. |

## 주요 파일

| 경로 | 역할 |
| --- | --- |
| `app.py` | Streamlit 실행과 화면 이동 |
| `data_utils.py` | 사례 데이터 로딩과 비교 계산 |
| `dashboard.html` | 기본 실행에 사용하는 교육용 사례와 기존 HTML 대시보드 |
| `glossary.py`, `mill_diagram.py` | 공정 용어와 압연기 시각화 |
| `learning.py`, `process_lab.py`, `study_tools.py` | 학습 활동, 공정 탐색과 질문 도우미 |
| `theme.css`, `.streamlit/config.toml` | 화면 스타일과 Streamlit 설정 |
| `theme_picker.html` | 밝게·어둡게 테마 전환 메뉴 |
| `case_journey.py`, `db_bridge.py` | A~E 코일 학습과 SQLite 연동 |
| `requirements.txt` | 설치에 필요한 Python 패키지 목록 |

## 기준 데이터와 학습 기록

배포 브랜치에는 읽기 전용 기준 DB `data/service.db`를 포함합니다. 팀에서 전달한 시험 빌드는 첫 화면에 **RFbaseline v0.2**로 표시됩니다. 정식 빌드로 교체할 때도 앱 시작 화면의 모델 버전을 확인합니다.

평가 A에서 예측 결과가 있는 확정 사례가 등록되면 **A~E 코일 학습**이 표시됩니다. 교육 자료와 문항은 검토를 통과한 항목을 표시합니다. 사례 문항을 마치면 화면 E에서 해당 학습 세션의 기록을 CSV로 내려받을 수 있습니다. 기준 DB가 없거나 `ROLL_WATCH_USE_SQLITE=0`으로 실행하면 내장 예제 모드가 열립니다.

첫 화면의 **학습자** 탭에서 닉네임을 입력하고 **학습 코드 발급**을 누릅니다. 받은 7자리 코드를 보관한 뒤 **학습 시작**을 누릅니다. 코드는 영문 대문자 1개와 숫자 6자리로 구성됩니다. 다시 들어오면 같은 코드로 **이어서 학습** 또는 **내 학습 기록**을 선택합니다. 이전에 발급된 코드도 사용할 수 있습니다. 마지막으로 연 학습 화면, 진행 단계와 제출한 답안을 저장합니다. 보고 연습에서 입력 중인 문장은 **임시 저장**으로 보관할 수 있습니다. 왼쪽의 **저장하고 나가기**로 코드 입력 화면에 돌아갑니다.

학습 기록 저장 위치는 왼쪽 메뉴에 표시됩니다. Secrets에 `[connections.records]`가 있으면 PostgreSQL에 기록합니다. 로컬에서는 Git에서 제외되는 `data/learning_records.db`에 기록합니다. 첫 실행 시 기존 `data/local.db`를 읽어 기록을 복사하며, 기존 코드로 해당 기록을 열 수 있습니다. 기존 버전에서 저장 위치가 기록되지 않은 코드는 첫 화면부터 시작합니다. `.streamlit/secrets.toml`은 Git에서 제외합니다.

## 교육 담당자

로컬 `.streamlit/secrets.toml` 또는 Community Cloud Secrets에 담당자별 설정을 추가합니다. 코드에는 영문·숫자를 합쳐 12자 이상인 무작위 값을 지정합니다. `all_learners = true`는 담당자에게 전체 학습 기록을 열어 줍니다. 기존 `groups` 설정으로 범위를 지정한 계정은 지정된 기록을 조회합니다.

```toml
[training_staff.trainer_1]
name = "교육 담당자"
code = "" # 여기에 발급한 무작위 코드 입력
all_learners = true
```

첫 화면의 **교육 담당자** 탭에서 발급받은 코드를 입력하면 **교육 현황**, **학습자 기록**, **제출물 검토**가 열립니다. 담당자가 저장한 인계 보고 피드백과 A·B형 평가 채점 결과는 학습자가 자기 코드로 **내 학습 기록**을 열어 확인합니다.

발표용 로컬 계정에 `show_code_on_login = true`를 추가하면 담당자 코드 입력칸 아래에 코드를 표시합니다.

## Streamlit Community Cloud 배포

1. PM 승인 후 팀 PostgreSQL의 SQL Editor에서 최신 `schema_local_postgres.sql`을 실행합니다. 기존 DB에도 세션 복원, 최근 활동, 인계 보고 피드백에 필요한 테이블이 추가됩니다.
2. Cloud 앱의 **Settings → Secrets**에 `[connections.records]`를 만들고, `url`에 SSL을 사용하는 풀링 연결 문자열을 설정합니다. URL 형식은 `postgresql+psycopg2://…?sslmode=require`입니다. 로컬 연결 시험에서는 같은 설정을 `.streamlit/secrets.toml`에 입력합니다.
3. 로컬에서 `python check_records_db.py`를 실행하면 PostgreSQL의 기록 저장, 중복 처리, 다시 읽기, CSV 내보내기와 시험 기록 정리를 확인합니다. 로컬 예비 모드는 `python check_records_db.py --sqlite data/local_test.db`로 확인할 수 있습니다.
4. 팀 브랜치 PR을 검토한 후 `main`의 `app.py`를 배포합니다. 배포 주소에서 코일 학습과 답안 제출을 완료하고, 앱을 재시작한 후 같은 학습 코드로 기록을 다시 열어 확인합니다.

[Streamlit Community Cloud Secrets 설정](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)

코드를 수정할 때는 작업 브랜치에서 커밋한 뒤 `main`을 대상으로 PR을 엽니다. 팀 협업 절차는 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.
