import json
from pathlib import Path
from typing import Optional

from app.config import settings
from app.storage.base import StorageBackend


class S3MultipartStorage(StorageBackend):
    """S3 / MinIO / Cloudflare R2 compatible object storage with native multipart upload."""

    def __init__(self):
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("boto3 is required when STORAGE_BACKEND=s3") from exc

        kwargs = {"region_name": settings.S3_REGION}
        if settings.S3_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
        if settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY:
            kwargs["aws_access_key_id"] = settings.S3_ACCESS_KEY_ID
            kwargs["aws_secret_access_key"] = settings.S3_SECRET_ACCESS_KEY
        self.client = boto3.client("s3", **kwargs)
        self.bucket = settings.S3_BUCKET
        if not self.bucket:
            raise ValueError("S3_BUCKET must be configured when STORAGE_BACKEND=s3")
        self._etag_dir = settings.DATA_DIR / "s3_parts"
        self._etag_dir.mkdir(parents=True, exist_ok=True)

    def init_multipart(self, upload_id: str, key: str, content_type: str) -> Optional[str]:
        resp = self.client.create_multipart_upload(
            Bucket=self.bucket, Key=key, ContentType=content_type
        )
        return resp["UploadId"]

    def upload_part(
        self, upload_id: str, key: str, part_number: int, data: bytes, provider_upload_id: Optional[str] = None
    ) -> str:
        resp = self.client.upload_part(
            Bucket=self.bucket,
            Key=key,
            PartNumber=part_number,
            UploadId=provider_upload_id,
            Body=data,
        )
        etag = resp["ETag"]
        manifest = self._etag_dir / f"{upload_id}.json"
        parts = json.loads(manifest.read_text()) if manifest.exists() else {}
        parts[str(part_number)] = etag
        manifest.write_text(json.dumps(parts))
        return etag

    def complete_multipart(
        self,
        upload_id: str,
        key: str,
        total_parts: int,
        provider_upload_id: Optional[str] = None,
    ) -> int:
        manifest = self._etag_dir / f"{upload_id}.json"
        parts_map = json.loads(manifest.read_text()) if manifest.exists() else {}
        parts = [
            {"PartNumber": i, "ETag": parts_map[str(i)]}
            for i in range(1, total_parts + 1)
        ]
        self.client.complete_multipart_upload(
            Bucket=self.bucket,
            Key=key,
            UploadId=provider_upload_id,
            MultipartUpload={"Parts": parts},
        )
        if manifest.exists():
            manifest.unlink()
        return self.get_size(key)

    def put_file(self, local_path: Path, key: str) -> int:
        self.client.upload_file(str(local_path), self.bucket, key)
        return Path(local_path).stat().st_size

    def materialize_to_local(self, key: str, dest_path: Path) -> Path:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, key, str(dest_path))
        return dest_path

    def get_local_path_if_available(self, key: str) -> Optional[Path]:
        return None

    def delete_object(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def get_size(self, key: str) -> int:
        resp = self.client.head_object(Bucket=self.bucket, Key=key)
        return int(resp["ContentLength"])
