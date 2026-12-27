"""입구(라우터): 설정과 메뉴 등록만 담당한다. 화면은 home.py, modules/*/ 에 있다."""
import streamlit as st

from common.menu import MENU, SUBPAGES

st.set_page_config(page_title="오늘의 인사", page_icon="🌿", layout="centered")

home_page = st.Page("home.py", title="메인", icon="🏠", default=True)
menu_pages = [
    st.Page(m["page"], title=m["title"], icon=m["icon"], url_path=m["key"])
    for m in MENU
]
sub_pages = [
    st.Page(m["page"], title=m["title"], icon=m["icon"], url_path=m["key"])
    for m in SUBPAGES
]

# 사이드바 메뉴는 숨기고, 화면 안의 버튼으로만 이동한다.
pg = st.navigation([home_page, *menu_pages, *sub_pages], position="hidden")
pg.run()