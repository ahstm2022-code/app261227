"""구글 드라이브 API: 엑셀 내려받기·올리기, 백업 만들기·정리."""
import io
from datetime import datetime

import streamlit as st
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from common.config import (
    KEY_PATH, SCOPES, EXCEL_FILE_ID, BACKUP_FOLDER_ID, BACKUP_KEEP,
)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class ConflictError(Exception):
    """저장 직전에 다른 사람이 파일을 먼저 바꾼 경우."""


def _credentials():
    """1순위: 로컬 키 파일. 2순위: 스트림릿 클라우드 시크릿."""
    if KEY_PATH.exists():
        return Credentials.from_service_account_file(str(KEY_PATH), scopes=SCOPES)
    try:
        info = dict(st.secrets["gcp_service_account"])
    except Exception:
        raise FileNotFoundError(
            "서비스 계정 키를 찾을 수 없습니다.\n"
            f"- 로컬: {KEY_PATH} 에 key.json을 두세요.\n"
            "- 배포: 스트림릿 Secrets에 [gcp_service_account]를 등록하세요."
        )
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
    """백업 폴더에 '투입입력_YYMMDD_HHMMSS.xlsx'로 저장한다."""
    stamp = datetime.now().strftime("%y%m%d_%H%M%S")
    name = f"투입입력_{stamp}.xlsx"
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=XLSX_MIME, resumable=False)
    _service().files().create(
        body={"name": name, "parents": [BACKUP_FOLDER_ID]},
        media_body=media,
        fields="id",
    ).execute()
    return name


def prune_backups() -> list[str]:
    """백업 폴더에서 최근 BACKUP_KEEP개만 남기고 나머지는 휴지통으로 보낸다."""
    svc = _service()
    query = (
        f"'{BACKUP_FOLDER_ID}' in parents "
        "and name contains '투입입력_' and trashed = false"
    )
    res = svc.files().list(
        q=query,
        fields="files(id,name,createdTime)",
        orderBy="createdTime desc",
        pageSize=200,
    ).execute()
    removed = []
    for f in res.get("files", [])[BACKUP_KEEP:]:
        svc.files().update(
            fileId=f["id"],
            body={"trashed": True},
            fields="id",
        ).execute()