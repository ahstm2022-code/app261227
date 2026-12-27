"""메인 화면: 오늘 날짜 + 인삿말 + 메뉴 버튼"""
import random
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from common.menu import MENU

now = datetime.now(ZoneInfo("Asia/Seoul"))
weekday = "월화수목금토일"[now.weekday()]
greetings = [
    "좋은 아침입니다. 오늘도 안전하게 시작하세요.",
    "오늘도 수고 많으십니다.",
    "컨디션 관리 잘 하시고, 좋은 하루 되세요.",
    "차분하게 한 걸음씩 가겠습니다.",
    "오늘 하루도 좋은 기운으로 시작합니다.",
]
greeting = random.Random(now.date().isoformat()).choice(greetings)

# 날짜 제목이 화면 폭을 넘지 않도록 글자 크기를 화면에 맞춰 줄인다
st.markdown(
    """
    <style>
    .today-title {
        font-size: clamp(1.25rem, 6.5vw, 2.25rem);
        font-weight: 700;
        line-height: 1.3;
        margin: 0.5rem 0;
        word-break: keep-all;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.markdown(
    f'<div class="today-title">{now.year}년 {now.month}월 {now.day}일 ({weekday})</div>',
    unsafe_allow_html=True,
)
st.subheader(greeting)

st.divider()

for m in MENU:
    if st.button(m["title"], key=f"menu_{m['key']}", type="primary", width="stretch"):
        st.switch_page(m["page"])