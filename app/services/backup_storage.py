from pathlib import Path
from typing import Any

import boto3

from app.core.config import settings


class BackupReplicationError(RuntimeError):
    pass


def _client() -> Any:
    kwargs: dict[str, str] = {}
    if settings.backup_s3_region:
        kwargs["region_name"] = settings.backup_s3_region
    if settings.backup_s3_endpoint_url:
        kwargs["endpoint_url"] = settings.backup_s3_endpoint_url
    if settings.backup_s3_access_key_id:
        kwargs["aws_access_key_id"] = settings.backup_s3_access_key_id
    if settings.backup_s3_secret_access_key:
        kwargs["aws_secret_access_key"] = settings.backup_s3_secret_access_key
    return boto3.client("s3", **kwargs)


def replicate_backup(
    path: Path,
    checksum: str,
    *,
    client: Any | None = None,
) -> str | None:
    bucket = settings.backup_s3_bucket.strip()
    if not bucket:
        return None

    encryption = settings.backup_s3_sse.strip()
    if encryption not in {"AES256", "aws:kms"}:
        raise BackupReplicationError("BACKUP_S3_SSE must be AES256 or aws:kms")
    if encryption == "aws:kms" and not settings.backup_s3_kms_key_id:
        raise BackupReplicationError("BACKUP_S3_KMS_KEY_ID is required for aws:kms")

    prefix = settings.backup_s3_prefix.strip("/")
    key = f"{prefix}/{path.name}" if prefix else path.name
    extra_args = {
        "ServerSideEncryption": encryption,
        "Metadata": {"sha256": checksum},
    }
    if encryption == "aws:kms":
        extra_args["SSEKMSKeyId"] = settings.backup_s3_kms_key_id

    s3 = client or _client()
    s3.upload_file(str(path), bucket, key, ExtraArgs=extra_args)
    remote = s3.head_object(Bucket=bucket, Key=key)
    remote_checksum = remote.get("Metadata", {}).get("sha256")
    if remote.get("ContentLength") != path.stat().st_size or remote_checksum != checksum:
        raise BackupReplicationError("off-site backup verification failed")
    return key
