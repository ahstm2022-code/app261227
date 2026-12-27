"""설정. 비밀 값(서비스 계정 키)은 코드에 쓰지 않는다.

- 배포(스트림릿 클라우드): st.secrets['gcp_service_account']에서 읽는다.
- 로컬 실행: KEY_PATH의 키 파일을 읽는다.
"""
import os
from pathlib import Path

KEY_PATH = Path(os.environ.get("APP_KEY_PATH", r"C:\dev\261227\key.json"))
SCOPES = ["https://www.googleapis.com/auth/drive"]

# 구글 드라이브 파일·폴더 ID
EXCEL_FILE_ID = "15xfqNxNyJMpXWSH2z_R_s-59CwGree80"     # 00 공유업무/투입입력.xlsx
BACKUP_FOLDER_ID = "1kG5JlsY-8Gmhgb3WAyL9IbtIqW1B3PTo"  # 세종 프로젝트/backup

BACKUP_KEEP = 5
SHEET_DAILY = "일보"
SHEET_ROSTER = "명단"