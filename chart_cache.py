"""Altair 그래프의 Vega-Lite 명세 캐시.

st.altair_chart는 그릴 때마다 그래프 명세 전체를 Vega-Lite 스키마로 검사해서 그래프 하나에 0.1~0.2초가 걸린다.
같은 그래프는 명세를 한 번만 만들고 저장해 두었다가 st.vega_lite_chart로 그린다.
"""
import streamlit as st


def frame_key(frame):
    """DataFrame의 열 이름과 값 전체. 캐시 키로 쓴다."""
    return tuple(frame.columns), tuple(frame.itertuples(index=False, name=None))


# Altair가 기본으로 넣는 크기 설정. st.altair_chart도 이 값을 빼고 보낸다.
_ALTAIR_DEFAULT_CONFIG = {"view": {"continuousHeight": 300, "continuousWidth": 300}}


@st.cache_data(max_entries=2000, show_spinner=False)
def _spec(key, _build):
    spec = _build().to_dict()
    if spec.get("config") == _ALTAIR_DEFAULT_CONFIG:
        del spec["config"]
    return spec


def show_chart(key, build, **kwargs):
    """key는 그래프 모양을 정하는 값을 모두 담은 튜플. 같은 key면 build()를 다시 부르지 않는다."""
    st.vega_lite_chart(spec=_spec(key, build), **kwargs)
