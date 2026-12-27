"""구글 드라이브 API: 엑셀 내려받기·올리기, 백업 저장."""
import io
import json

import streamlit as st
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from common.config import KEY_PATH, SCOPES, EXCEL_FILE_ID, BACKUP_FOLDER_ID

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
BACKUP_PREFIX = "투입입력_백업_"


class ConflictError(Exception):
    """저장 직전에 다른 사람이 파일을 먼저 바꾼 경우."""


def _credentials():
    """1순위: 로컬 키 파일. 2순위: 스트림릿 클라우드 시크릿(gcp_json)."""
    if KEY_PATH.exists():
        return Credentials.from_service_account_file(str(KEY_PATH), scopes=SCOPES)
    info = json.loads(st.secrets["gcp_json"])
    return Credentials.from_service_account_info(info, scopes=SCOPES)


@st.cache_resource
def _service():
    return build("drive", "v3", credentials=_credentials(), cache_discovery=False)


def _modified_time(file_id: str) -> str:
    meta = _service().files().get(fileId=file_id, fields="modifiedTime").execute()
    return meta["modifiedTime"]


def download(file_id: str = EXCEL_FILE_ID) -> tuple[bytes, str]:
    """파일 내용과 수정 시각을 돌려준다."""
    svc = _service()
    mod = _modified_time(file_id)
    request = svc.files().get_media(fileId=file_id)
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buf.getvalue(), mod


def check_unchanged(expected_modified: str, file_id: str = EXCEL_FILE_ID) -> None:
    """읽은 뒤 다른 사람이 수정했는지 확인한다. 바뀌었으면 ConflictError."""
    if _modified_time(file_id) != expected_modified:
        raise ConflictError(
            "다른 사용자가 먼저 파일을 수정했습니다. 화면을 새로고침한 뒤 다시 저장해 주세요."
        )


def upload_bytes(data: bytes, expected_modified: str, file_id: str = EXCEL_FILE_ID) -> None:
    """같은 파일 ID로 덮어쓴다. 읽은 뒤 바뀌었으면 저장하지 않는다."""
    check_unchanged(expected_modified, file_id)
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=XLSX_MIME, resumable=False)
    _service().files().update(
        fileId=file_id,
        media_body=media,
        fields="id",
    ).execute()


def backup(data: bytes) -> str:
    """백업 슬롯(투입입력_백업_1~3) 중 가장 오래 전에 저장된 파일의 내용을 덮어쓴다.
    새 파일을 만들지 않으므로 서비스 계정의 저장 공간 제한을 피한다."""
    svc = _service()
    res = svc.files().list(
        q=(
            f"'{BACKUP_FOLDER_ID}' in parents "
            f"and name contains '{BACKUP_PREFIX}' and trashed = false"
        ),
        fields="files(id,name,modifiedTime)",
        pageSize=50,
    ).execute()
    slots = res.get("files", [])
    if not slots:
        raise RuntimeError(
            "백업 파일이 없습니다. backup 폴더에 "
            "'투입입력_백업_1.xlsx' ~ '투입입력_백업_3.xlsx'를 만들어 두세요."
        )
    target = min(slots, key=lambda f: f["modifiedTime"])
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=XLSX_MIME, resumable=False)
    _service().files().update(
        fileId=target["id"],
        media_body=media,
        fields="id",
    ).execute()
    return target["name"]


def prune_backups() -> list[str]:
    """슬롯 방식에서는 정리할 것이 없다. 기존 호출 코드와 맞추기 위해 빈 목록을 돌려준다."""
    return []