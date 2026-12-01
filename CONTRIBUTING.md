# 팀 협업 규칙 (GitHub Flow)

## 핵심 규칙 딱 하나
**main에는 직접 올리지 않아요.**
main은 "항상 잘 돌아가는 완성본"이에요. 작업은 브랜치(가지)를 따로 만들어서 해요.

## 작업 순서 (VS Code 기준)

1. **최신 내용 받기**
   왼쪽 아래 브랜치 이름이 `main`인지 확인 → 🔄 동기화 버튼 클릭
2. **브랜치 만들기**
   왼쪽 아래 `main` 클릭 → `Create new branch` → 이름 입력 (아래 규칙 참고)
3. **작업하고 저장(Commit)**
   Source Control(갈림길 아이콘) → 메시지 입력 → `Commit`
4. **GitHub에 올리기**
   `Publish Branch` 클릭
5. **검토 요청(PR) 만들기**
   GitHub 저장소 화면 → 노란 띠의 `Compare & pull request` → 양식 채우기 → `Create pull request`
6. **팀원 1명 승인 → 합치기**
   승인되면 `Merge pull request` 클릭
7. **정리**
   VS Code에서 `main`으로 돌아가기 → 🔄 동기화

## 브랜치 이름
`종류/할일` 형식, **영어 소문자 + 하이픈(-)**

| 종류 | 언제 | 예시 |
|---|---|---|
| `feature/` | 새 기능 | `feature/eda`, `feature/streamlit-main` |
| `fix/` | 오류 수정 | `fix/csv-encoding` |
| `docs/` | 문서 | `docs/readme` |

## 커밋 메시지
`종류: 한 일` 형식으로 짧게 써요.
- `추가: EDA 그래프 3종`
- `수정: 결측치 처리 오류`
- `문서: README 실행 방법`

## 올리는 파일
- ✅ `.py`, `.md`, `requirements.txt`
- ❌ 데이터(csv, pkl, xlsx), 문서 원본(docx, pptx, pdf), 노트북(ipynb), API 키

## 지켜 주세요
- **같은 파일을 두 명이 동시에 고치지 않기** (담당자 정하기)
- **작게, 자주 합치기** (하루 1번 정도)
- 충돌이 나거나 막히면 혼자 해결하려 하지 말고 **PM에게 바로 공유**
