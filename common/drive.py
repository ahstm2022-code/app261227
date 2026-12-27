"""구글 드라이브 연결 (서비스 계정). 키 파일은 config.KEY_PATH에서 읽는다."""
from functools import lru_cache

from common.config import KEY_PATH

SCOPES = ["https://www.googleapis.com/auth/drive"]


@lru_cache(maxsize=1)
def get_drive_service():
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build

    creds = Credentials.from_service_account_file(str(KEY_PATH), scopes=SCOPES)
    return build("drive", "v3", credentials=creds, cache_discovery=False)
