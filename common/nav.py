import streamlit as st


def back_to_main(key: str):
    """'메인으로' 버튼을 그리고, 누르면 메인 화면(home.py)으로 이동한다."""
    if st.button("← 메인으로", key=key):
        st.switch_page("home.py")
