"""Presentation staff credentials and access scope from Streamlit Secrets."""
from collections.abc import Mapping
from hashlib import sha256
from hmac import compare_digest

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


def _code_digest(code):
    normalized = "".join(code.upper().split()).replace("-", "")
    if normalized.isascii() and normalized.isalnum() and len(normalized) >= 12:
        return sha256(normalized.encode()).hexdigest()
    return ""


def trainer_accounts():
    try:
        settings = st.secrets.get("training_staff", {})
    except StreamlitSecretNotFoundError:
        return {}
    accounts = {}
    if isinstance(settings, Mapping):
        for key, config in settings.items():
            if not isinstance(config, Mapping):
                continue
            code, groups = config.get("code"), config.get("groups", ())
            if not isinstance(code, str) or not isinstance(groups, (list, tuple)):
                continue
            digest = _code_digest(code)
            groups = tuple(dict.fromkeys(group.strip() for group in groups if isinstance(group, str) and group.strip()))
            all_learners = config.get("all_learners") is True
            if digest and (all_learners or groups):
                accounts[key] = {
                    "name": str(config.get("name", key)), "groups": None if all_learners else groups, "digest": digest,
                }
                if config.get("show_code_on_login") is True:
                    accounts[key]["demo_code"] = code
    return accounts


def active_trainer(accounts):
    key, digest = st.session_state.get("training_login", ("", ""))
    account = accounts.get(key)
    if account and compare_digest(account["digest"], digest):
        return account
    st.session_state.pop("training_login", None)
    return None


def show_trainer_login(accounts):
    if not accounts:
        st.info("이 앱에 등록된 교육 담당자 코드가 없습니다.")
        return
    with st.form("training_staff_entry"):
        code = st.text_input("교육 담당자 코드", type="password", max_chars=80)
        for account in accounts.values():
            if demo_code := account.get("demo_code"):
                st.caption("시연용 교육 담당자 코드")
                st.code(demo_code, language=None)
        submitted = st.form_submit_button("교육 담당자로 들어가기", type="primary")
    if submitted:
        digest = _code_digest(code)
        for key, account in accounts.items():
            if compare_digest(digest, account["digest"]):
                st.session_state.clear()
                st.session_state.training_login = (key, digest)
                st.rerun()
        st.warning("등록된 교육 담당자 코드를 확인해 주세요.")
