"""인원/장비: 표에서 여러 명을 한 번에 입력하고, 저장 시 일보 탭에 누적한다."""
import math
from datetime import date

import pandas as pd
import streamlit as st

from common.config import SHEET_DAILY
from common.drive_client import ConflictError
from common.excel_io import load_options, append_daily_rows, existing_pairs
from common.nav import back_to_main

EDIT_COLS = [
    "날짜", "이름", "공수",
    "배치위치", "내역서 항목", "일위대가 세부명칭",
]
ALL_COLS = [
    "날짜", "이름", "구분", "직종", "공수",
    "배치위치", "내역서 항목", "일위대가 세부명칭",
]
BLANK_ROWS = 5
EDITOR_KEY = "daily_editor"
DIRECT_ONLY_NAME = "직원"   # 집계용 이름: 중복 검사·필수 검사에서 제외
STAFF_DEFAULT_WORK = 2.0    # 직원 2명 기본 공수
PERSON_DEFAULT_WORK = 1.0   # 일반 인원 기본 공수

back_to_main("back_input")
st.title("📝 인원/장비")

# 표 오른쪽 상단 툴바: 앞의 2개(+, 숨기기)만 남기고 나머지 숨김
# 선택 목록 팝업: 화면 폭의 비율로 정하고, 긴 후보값은 줄바꿈해서 보이게 한다
st.markdown(
    """
    <style>
    div[data-testid="stElementToolbar"] button:nth-child(n+3) {
        display: none !important;
    }
    div[data-testid="stElementToolbar"] button[aria-label*="ownload" i],
    div[data-testid="stElementToolbar"] button[aria-label*="earch" i],
    div[data-testid="stElementToolbar"] button[aria-label*="ullscreen" i] {
        display: none !important;
    }
    div[data-baseweb="popover"] ul[role="listbox"] {
        width: min(70vw, 420px) !important;
        min-width: 160px !important;
        max-width: 70vw !important;
    }
    div[data-baseweb="popover"] li[role="option"] {
        white-space: normal !important;
        word-break: keep-all;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=30)
def get_options():
    return load_options()


def label_of(name: str, persons: dict) -> str:
    """드롭다운 표시 문자열: '이름 (직종)'. 직원은 그대로 '직원'."""
    if name == DIRECT_ONLY_NAME:
        return DIRECT_ONLY_NAME
    p = persons.get(name)
    job = p["직종"] if p and p["직종"] else ""
    return f"{name} ({job})" if job else name


def name_of(label) -> str:
    """'이름 (직종)' 표시 문자열에서 이름만 꺼낸다."""
    if label is None:
        return ""
    text = str(label).strip()
    if not text or text.lower() == "none" or text == "nan":
        return ""
    if text == DIRECT_ONLY_NAME:
        return DIRECT_ONLY_NAME
    return text.split(" (", 1)[0].strip()


def blank_row() -> dict:
    return {
        "날짜": date.today(), "이름": "", "공수": PERSON_DEFAULT_WORK,
        "배치위치": "", "내역서 항목": "", "일위대가 세부명칭": "",
    }


def first_row() -> dict:
    r = blank_row()
    r["이름"] = DIRECT_ONLY_NAME
    r["공수"] = STAFF_DEFAULT_WORK
    return r


def default_rows() -> list[dict]:
    return [first_row()] + [blank_row() for _ in range(BLANK_ROWS)]


def clean(v):
    """NaN·NaT·None을 빈 값으로, Timestamp를 date로 바꾼다."""
    if v is None or v is pd.NaT:
        return ""
    if isinstance(v, float) and math.isnan(v):
        return ""
    if isinstance(v, pd.Timestamp):
        return v.date()
    return v


def to_rows(df: pd.DataFrame, persons: dict) -> list[dict]:
    """표에 보이는 값을 그대로 읽어 저장용 행으로 만든다.
    이름은 '이름 (직종)'에서 이름만 꺼내고, 구분·직종은 명단에서 채운다."""
    out = []
    for rec in df.to_dict("records"):
        r = {k: clean(rec.get(k, "")) for k in EDIT_COLS}
        r["이름"] = name_of(r["이름"])
        p = persons.get(r["이름"]) if r["이름"] else None
        if r["이름"] == DIRECT_ONLY_NAME:
            r["구분"] = DIRECT_ONLY_NAME
        else:
            r["구분"] = p["구분"] if p else ""
        r["직종"] = p["직종"] if p else ""
        if r["공수"] == "":
            r["공수"] = STAFF_DEFAULT_WORK if r["이름"] == DIRECT_ONLY_NAME else PERSON_DEFAULT_WORK
        for k in ("배치위치", "내역서 항목", "일위대가 세부명칭"):
            if r[k] is None:
                r[k] = ""
        out.append({k: r[k] for k in ALL_COLS})
    return out


def check_duplicates(named: list[dict]) -> list[str]:
    """같은 날짜·같은 이름의 중복을 찾는다 (직원 제외)."""
    errors = []
    targets = [r for r in named if r["이름"] != DIRECT_ONLY_NAME]
    if not targets:
        return errors
    days = {r["날짜"] for r in targets}
    existing = existing_pairs(days)
    seen = set()
    for i, r in enumerate(named, 1):
        if r["이름"] == DIRECT_ONLY_NAME:
            continue
        key = (r["날짜"], r["이름"])
        if key in seen:
            errors.append(f"{i}번 행: {r['날짜']} {r['이름']} 이 표에 두 번 입력되어 있습니다.")
        elif key in existing:
            errors.append(f"{i}번 행: {r['날짜']} {r['이름']} 은(는) 이미 일보에 입력되어 있습니다.")
        seen.add(key)
    return errors


# ---- 초기화 ----
try:
    opts = get_options()
except Exception as ex:
    st.error(f"엑셀 파일을 불러오지 못했습니다. 공유 설정과 키를 확인하세요.\n\n{ex}")
    st.stop()

persons = opts["persons"]
name_labels = [label_of(n, persons) for n in opts["names"]]

if "data_rows" not in st.session_state:
    st.session_state.data_rows = default_rows()
    st.session_state.ver = 0

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

config = {
    "날짜": st.column_config.DateColumn("날짜", required=True),
    "이름": st.column_config.SelectboxColumn(
        "이름",
        options=name_labels,
        required=False,
        width=170,
    ),
    "공수": st.column_config.NumberColumn(
        "공수", min_value=0.0, max_value=3.0, step=0.5, default=PERSON_DEFAULT_WORK,
    ),
    "배치위치": st.column_config.SelectboxColumn(
        "배치위치", options=opts["place"],
    ),
    "내역서 항목": st.column_config.TextColumn("내역서 항목"),
    "일위대가 세부명칭": st.column_config.TextColumn("일위대가 세부명칭"),
}

st.caption("이름을 고르면 구분·직종이 저장 시 자동으로 채워집니다. 같은 날짜에 같은 사람은 한 번만 입력할 수 있습니다.")

table = st.data_editor(
    pd.DataFrame(st.session_state.data_rows, columns=EDIT_COLS),
    key=f"daily_editor_{st.session_state.ver}",
    column_config=config,
    num_rows="dynamic",
    hide_index=True,
)

if st.button("저장", type="primary", width="stretch"):
    named = [r for r in to_rows(table, persons) if r["이름"]]

    if not named:
        st.error("입력된 인원이 없습니다. 이름을 선택하세요.")
    elif any(not r["날짜"] for r in named):
        st.error("날짜가 비어 있는 행이 있습니다.")
    else:
        dup_errors = check_duplicates(named)
        if dup_errors:
            st.error("\n\n".join(dup_errors))
        else:
            saved = None
            try:
                with st.spinner("드라이브에 저장하는 중입니다..."):
                    saved = append_daily_rows(named)
            except ConflictError as ex:
                st.error(str(ex))
            except Exception as ex:
                st.error(f"저장에 실패했습니다: {ex}")
            if saved:
                st.cache_data.clear()
                st.session_state.data_rows = default_rows()
                st.session_state.ver += 1
                st.session_state.flash = (
                    f"{len(named)}명을 일보 {saved[0]}~{saved[1]}행에 저장했습니다."
                )
                st.rerun()