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
   python -m streamlit run app.py
   ```

3. 터미널에 표시되는 `Local URL`을 브라우저에서 엽니다.

앱은 저장소에 포함된 `dashboard.html`의 교육용 사례로 바로 실행됩니다. 팀에서 별도 사례 파일을 전달받았다면 저장소의 `data/cases.json` 경로에 넣으세요. 앱은 그 파일을 우선 사용합니다.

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
| `requirements.txt` | 설치에 필요한 Python 패키지 목록 |

코드를 수정할 때는 작업 브랜치에서 커밋한 뒤 `main`을 대상으로 PR을 엽니다. 팀 협업 절차는 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.
