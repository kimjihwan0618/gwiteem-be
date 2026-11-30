"""비공개 S3 코스 사진 저장·조회·삭제."""
import asyncio
import base64
import logging
from functools import lru_cache
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings
from app.core.exceptions import AppException

logger = logging.getLogger(__name__)


@lru_cache
def client():
    return boto3.client(
        "s3", region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID or None,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY or None,
        config=Config(connect_timeout=5, read_timeout=10, retries={"max_attempts": 2}),
    )


def require_bucket() -> str:
    if not settings.AWS_S3_BUCKET:
        raise AppException("PHOTO_STORAGE_UNAVAILABLE", "사진 저장소 설정을 확인해 주세요.", 503)
    return settings.AWS_S3_BUCKET


async def upload(data_url: str, user_id: int) -> str:
    bucket = require_bucket()
    key = f"courses/{user_id}/{uuid4().hex}.jpg"
    data = base64.b64decode(data_url.split(",", 1)[1], validate=True)
    try:
        await asyncio.to_thread(client().put_object, Bucket=bucket, Key=key,
            Body=data, ContentType="image/jpeg", CacheControl="private, no-store")
    except (BotoCoreError, ClientError) as exc:
        raise AppException("PHOTO_UPLOAD_FAILED", "사진을 저장하지 못했습니다. 잠시 후 다시 시도해 주세요.", 503) from exc
    return f"s3:{key}"


async def read(reference: str) -> bytes:
    bucket = require_bucket()
    def download() -> bytes:
        response = client().get_object(Bucket=bucket, Key=reference.removeprefix("s3:"))
        stream = response["Body"]
        try:
            return stream.read()
        finally:
            stream.close()
    try:
        return await asyncio.to_thread(download)
    except (BotoCoreError, ClientError) as exc:
        raise AppException("PHOTO_READ_FAILED", "사진을 불러오지 못했습니다.", 503) from exc


async def discard(reference: str | None) -> None:
    """DB 변경 완료 후 사진 삭제 실패는 기록하고 저장 결과를 유지한다."""
    if not reference or not reference.startswith("s3:courses/"):
        return
    try:
        await asyncio.to_thread(client().delete_object,
            Bucket=require_bucket(), Key=reference.removeprefix("s3:"))
    except (BotoCoreError, ClientError, AppException):
        logger.warning("코스 사진 S3 정리에 실패했습니다.")
