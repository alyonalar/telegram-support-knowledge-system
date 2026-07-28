import hashlib
from pathlib import Path

import pytest

from app.core.config import settings
from app.services.backup_storage import BackupReplicationError, replicate_backup


class FakeS3Client:
    def __init__(self, *, size_delta: int = 0) -> None:
        self.size_delta = size_delta
        self.upload: tuple[str, str, str, dict] | None = None

    def upload_file(self, path: str, bucket: str, key: str, ExtraArgs: dict) -> None:
        self.upload = (path, bucket, key, ExtraArgs)

    def head_object(self, *, Bucket: str, Key: str) -> dict:
        assert self.upload is not None
        path, bucket, key, extra_args = self.upload
        assert (Bucket, Key) == (bucket, key)
        return {
            "ContentLength": Path(path).stat().st_size + self.size_delta,
            "Metadata": extra_args["Metadata"],
        }


def test_replicate_backup_uses_encryption_and_verifies_upload(tmp_path, monkeypatch) -> None:
    backup = tmp_path / "support-manual.dump"
    backup.write_bytes(b"database backup")
    checksum = hashlib.sha256(backup.read_bytes()).hexdigest()
    client = FakeS3Client()
    monkeypatch.setattr(settings, "backup_s3_bucket", "private-backups")
    monkeypatch.setattr(settings, "backup_s3_prefix", "/student-support/")
    monkeypatch.setattr(settings, "backup_s3_sse", "AES256")

    key = replicate_backup(backup, checksum, client=client)

    assert key == "student-support/support-manual.dump"
    assert client.upload is not None
    assert client.upload[3] == {
        "ServerSideEncryption": "AES256",
        "Metadata": {"sha256": checksum},
    }


def test_replicate_backup_rejects_failed_remote_verification(tmp_path, monkeypatch) -> None:
    backup = tmp_path / "support-manual.dump"
    backup.write_bytes(b"database backup")
    checksum = hashlib.sha256(backup.read_bytes()).hexdigest()
    monkeypatch.setattr(settings, "backup_s3_bucket", "private-backups")
    monkeypatch.setattr(settings, "backup_s3_sse", "AES256")

    with pytest.raises(BackupReplicationError, match="verification failed"):
        replicate_backup(backup, checksum, client=FakeS3Client(size_delta=1))


def test_replicate_backup_requires_kms_key(tmp_path, monkeypatch) -> None:
    backup = tmp_path / "support-manual.dump"
    backup.write_bytes(b"database backup")
    monkeypatch.setattr(settings, "backup_s3_bucket", "private-backups")
    monkeypatch.setattr(settings, "backup_s3_sse", "aws:kms")
    monkeypatch.setattr(settings, "backup_s3_kms_key_id", "")

    with pytest.raises(BackupReplicationError, match="KMS_KEY_ID"):
        replicate_backup(backup, "checksum", client=FakeS3Client())
