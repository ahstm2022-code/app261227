"""투입입력 엑셀 읽기·쓰기 (구글 드라이브 API 사용).

- 목록: 명단 탭 B열(이름), D열(직종 또는 장비종류)을 읽는다.
- 저장: 파일을 내려받아 빈 행부터 여러 행을 쓰고, 같은 파일 ID로 다시 올린다.
- 백업: 저장 전 원본을 백업 폴더에 남기고, 최근 N개만 보관한다.
"""
import datetime as dt
import io
import re
from copy import copy

import openpyxl
from openpyxl.formula.translate import Translator

from common.config import EXCEL_FILE_ID, SHEET_DAILY, SHEET_ROSTER
from common import drive_client as drive

INPUT_HEADERS = [
    "날짜", "이름", "구분", "직종", "공수",
    "배치위치", "내역서 항목", "일위대가 세부명칭",
]

ROSTER_NAME_COL = 2   # 명단 탭 B열: 이름
ROSTER_JOB_COL = 4    # 명단 탭 D열: 직종 (장비 블록은 장비종류)


def _load(data: bytes, data_only: bool):
    return openpyxl.load_workbook(io.BytesIO(data), data_only=data_only)


def _norm(s) -> str:
    return re.sub(r"\s+", "", str(s))


def _header_map(ws, row: int = 1) -> dict:
    return {_norm(c.value): c.column for c in ws[row] if c.value is not None}


def _col(hmap: dict, name: str, sheet: str) -> int:
    key = _norm(name)
    if key not in hmap:
        raise KeyError(
            f"[{sheet}] '{name}' 머리글을 찾을 수 없습니다. "
            f"현재 1행 머리글: {list(hmap.keys())}"
        )
    return hmap[key]


def _is_blank(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def _is_used_row(ws, r: int, cols: list[int]) -> bool:
    return any(not _is_blank(ws.cell(r, c).value) for c in cols)


def _to_dt(v):
    if isinstance(v, dt.datetime):
        return v
    if isinstance(v, dt.date):
        return dt.datetime(v.year, v.month, v.day)
    if hasattr(v, "to_pydatetime"):
        return v.to_pydatetime()
    return v


def _people(ws) -> dict:
    """명단 탭에서 인원을 읽는다.
    '■ 일용직' 블록은 노무비, '■ 장비' 블록은 장비비로 본다."""
    result = {}
    kind = None
    for r in range(1, ws.max_row + 1):
        a = ws.cell(r, 1).value
        b = ws.cell(r, ROSTER_NAME_COL).value

        marker = next(
            (str(x) for x in (a, b) if isinstance(x, str) and "■" in x), None
        )
        if marker is not None:
            if "일용직" in marker:
                kind = "노무비"
            elif "장비" in marker:
                kind = "장비비"
            else:
                kind = None
            continue

        if kind is None or _is_blank(b):
            continue

        name = str(b).strip()
        if name in ("이름", "이름(운전자)"):
            continue

        job = ws.cell(r, ROSTER_JOB_COL).value
        result.setdefault(
            name,
            {"구분": kind, "직종": "" if job is None else str(job).strip()},
        )
    return result


def load_options() -> dict:
    """입력폼에 쓸 목록을 드라이브의 현재 엑셀 값에서 만든다."""
    data, _ = drive.download()
    wb = _load(data, True)
    persons = _people(wb[SHEET_ROSTER])
    persons["직원"] = {"구분": "직원", "직종": ""}

    ws = wb[SHEET_DAILY]
    hmap = _header_map(ws)
    c_date = _col(hmap, "날짜", SHEET_DAILY)
    c_name = _col(hmap, "이름", SHEET_DAILY)

    def uniq(header: str) -> list[str]:
        col = _col(hmap, header, SHEET_DAILY)
        vals = set()
        for r in range(2, ws.max_row + 1):
            if not _is_used_row(ws, r, [c_date, c_name]):
                continue
            v = ws.cell(r, col).value
            if not _is_blank(v):
                vals.add(str(v).strip())
        return sorted(vals)

    options = {
        "persons": persons,
        "names": sorted(k for k in persons if k != "직원") + ["직원"],
        "place": uniq("배치위치"),
    }
    wb.close()
    return options


def to_date(v):
    """일보 날짜 셀 값(날짜 또는 '26/11/09 (Mon)' 문자)을 date로 바꾼다."""
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str):
        try:
            return dt.datetime.strptime(v.strip()[:8], "%y/%m/%d").date()
        except ValueError:
            return None
    return None


def existing_pairs(days: set) -> set:
    """일보 탭에 이미 있는 (날짜, 이름) 쌍 중 입력 날짜에 해당하는 것만 가져온다."""
    data, _ = drive.download()
    wb = _load(data, True)
    try:
        ws = wb[SHEET_DAILY]
        hmap = _header_map(ws)
        c_date = _col(hmap, "날짜", SHEET_DAILY)
        c_name = _col(hmap, "이름", SHEET_DAILY)
        found = set()
        for r in range(2, ws.max_row + 1):
            d = to_date(ws.cell(r, c_date).value)
            name = ws.cell(r, c_name).value
            if d in days and name:
                found.add((d, str(name).strip()))
        return found
    finally:
        wb.close()


def _find_empty_row(ws, cols: list[int]) -> int:
    last = ws.max_row + 1
    for r in range(2, last + 1):
        if not _is_used_row(ws, r, cols):
            return r
    return last


def append_daily_rows(rows: list[dict]) -> tuple[int, int]:
    """일보 탭 첫 빈 행부터 여러 행을 쓰고 드라이브에 올린다. 반환: (첫 행, 마지막 행)."""
    data, mod = drive.download()

    wb_v = _load(data, True)
    ws_v = wb_v[SHEET_DAILY]
    hmap_v = _header_map(ws_v)
    cols = [
        _col(hmap_v, "날짜", SHEET_DAILY),
        _col(hmap_v, "이름", SHEET_DAILY),
    ]
    start = _find_empty_row(ws_v, cols)
    wb_v.close()

    # 쓰기 전에 충돌부터 확인 (충돌이면 백업도 만들지 않는다)
    drive.check_unchanged(mod)
    drive.backup(data)

    wb = _load(data, False)
    ws = wb[SHEET_DAILY]
    hmap = _header_map(ws)
    max_col = ws.max_column

    for i, vals in enumerate(rows):
        r = start + i

        # 1) 서식·수식 계승: 바로 위 행 기준 (수식은 행 번호만 옮긴다)
        for col in range(1, max_col + 1):
            above = ws.cell(r - 1, col)
            target = ws.cell(r, col)
            target._style = copy(above._style)
            if isinstance(above.value, str) and above.value.startswith("="):
                target.value = Translator(
                    above.value, origin=above.coordinate
                ).translate_formula(target.coordinate)

        # 2) 입력값 기록
        for header in INPUT_HEADERS:
            if header not in vals:
                continue
            c = _col(hmap, header, SHEET_DAILY)
            cell = ws.cell(r, c)
            v = vals[header]
            if header == "날짜":
                v = _to_dt(v)
                if ws.cell(r - 1, c).number_format == "@":
                    cell.number_format = "yy/mm/dd (ddd)"
            cell.value = v

    wb.calculation.fullCalcOnLoad = True
    out = io.BytesIO()
    wb.save(out)
    wb.close()

    drive.upload_bytes(out.getvalue(), mod, EXCEL_FILE_ID)
    drive.prune_backups()
    return start, start + len(rows) - 1