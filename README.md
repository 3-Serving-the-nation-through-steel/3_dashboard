# 3_dashboard
3조 dashboard

ROLL WATCH | 냉간압연 공정 학습 대시보드
ROLL WATCH는 냉간압연을 처음 배우는 신입사원이 코일 한 건을 따라가며 공정 수치를 읽고, 이상 사례를 판단하는 근거를 연습하는 Streamlit 교육 앱입니다.
무엇을 할 수 있나요?
- 정상 공정 학습에서 코일을 선택하고 다섯 스탠드의 관측값을 정상 참고값과 비교합니다.
- 공정 용어 사전에서 설비와 공정 용어를 그림과 함께 찾아봅니다.
- 이상 사례 분석에서 관측값을 보고 판단 근거를 작성한 뒤 AI 분류 결과와 원본 라벨을 비교합니다.
- 대응 훈련과 학습 평가에서 관측 내용을 정리하고 학습 결과를 확인합니다.

로컬 실행
1. 이 저장소 폴더를 VS Code에서 열고 터미널을 엽니다. Python 환경에 pip가 있어야 합니다.
2. 팀에서 공유한 cases.json을 저장소의 data/ 폴더에 넣습니다. 폴더가 없으면 만들고, 최종 경로가 data/cases.json인지 확인합니다. 케이스 데이터는 .gitignore 규칙에 따라 팀에서 별도로 관리합니다.
3. 저장소 폴더에서 아래 명령을 한 줄씩 실행합니다.
   python -m pip install -r requirements.txt
   python -m streamlit run app.py
4. 터미널에 표시되는 Local URL을 브라우저에서 엽니다.
오류	확인할 항목
No module named streamlit	앱을 실행할 Python 환경에서 python -m pip install -r requirements.txt를 실행했는지 확인합니다.
데이터 파일을 확인하세요	파일 이름이 cases.json이고 app.py와 같은 폴더 아래의 data/에 있는지 확인합니다.


주요 파일
경로	역할
app.py	Streamlit 실행 파일과 화면 이동
data_utils.py	사례 데이터 로딩과 비교에 사용하는 계산
glossary.py, mill_diagram.py	공정 용어와 압연기 시각화
learning.py, process_lab.py, study_tools.py	학습 활동과 공정 탐색에 사용하는 모듈
theme.css, .streamlit/config.toml	화면 스타일과 Streamlit 설정
requirements.txt	설치에 필요한 Python 패키지 목록


코드를 수정할 때는 작업 브랜치에서 커밋한 뒤 main을 대상으로 PR을 엽니다. 팀 협업 절차는 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.