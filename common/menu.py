"""메뉴 등록부. 새 업무는 이 파일에 항목만 추가하면 메인 버튼이나 하위 페이지로 나타난다.

- MENU: 메인 화면(home.py)에 버튼으로 노출되는 업무
- SUBPAGES: 화면 안의 버튼으로만 이동하는 하위 페이지 (사이드바 숨김)
- page: app.py 기준 상대 경로
"""

MENU = [
    {"key": "daily-input", "title": "인원/장비", "icon": "📝", "page": "modules/daily_input/input.py"},
]

SUBPAGES = [
    {"key": "daily-add-new", "title": "신규등록", "icon": "➕", "page": "modules/daily_input/add_new.py"},
]