# 기존 HTML 디자인 그대로 확인하기 (신뢰하는 로컬 파일만 사용)
from pathlib import Path
import streamlit as st

st.set_page_config(page_title="ROLL WATCH | HTML 미리보기", layout="wide")
path = Path(__file__).resolve().parent / "dashboard.html"

try:
    html = path.read_text(encoding="utf-8")
except (OSError, UnicodeError) as exc:
    st.error(f"HTML 파일을 읽을 수 없습니다. 파일명과 UTF-8 인코딩을 확인하세요: {exc}")
    st.stop()

if hasattr(st, "iframe"):
    st.iframe(html, height=1100, alt="ROLL WATCH v5 HTML 미리보기")
else:
    # 기존 Streamlit 버전 지원
    import streamlit.components.v1 as components
    components.html(html, height=1100, scrolling=True)
