import hashlib
import shutil
from pathlib import Path
from typing import Optional

from app.storage.base import StorageBackend


class LocalObjectStorage(StorageBackend):
    """Filesystem-backed object storage with chunked multipart assembly."""

    def __init__(self, root_dir: Path):
        self.root_dir = Path(root_dir).resolve()
        self.objects_dir = self.root_dir / "store"
        self.parts_dir = self.root_dir / "parts"
        self.objects_dir.mkdir(parents=True, exist_ok=True)
        self.parts_dir.mkdir(parents=True, exist_ok=True)

    def _object_path(self, key: str) -> Path:
        safe = key.lstrip("/").replace("..", "")
        p = (self.objects_dir / safe).resolve()
        if not str(p).startswith(str(self.objects_dir)):
            raise ValueError("Invalid storage key")
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def _part_path(self, upload_id: str, part_number: int) -> Path:
        d = self.parts_dir / upload_id
        d.mkdir(parents=True, exist_ok=True)
        return d / f"part_{part_number:06d}"

    def init_multipart(self, upload_id: str, key: str, content_type: str) -> Optional[str]:
        (self.parts_dir / upload_id).mkdir(parents=True, exist_ok=True)
        return upload_id

    def upload_part(
        self, upload_id: str, key: str, part_number: int, data: bytes, provider_upload_id: Optional[str] = None
    ) -> str:
        part_path = self._part_path(upload_id, part_number)
        part_path.write_bytes(data)
        return hashlib.md5(data).hexdigest()

    def complete_multipart(
        self,
        upload_id: str,
        key: str,
        total_parts: int,
        provider_upload_id: Optional[str] = None,
    ) -> int:
        dest = self._object_path(key)
        tmp = dest.with_suffix(dest.suffix + ".assembling")
        total_bytes = 0
        with open(tmp, "wb") as out:
            for idx in range(1, total_parts + 1):
                p = self._part_path(upload_id, idx)
                if not p.exists():
                    raise FileNotFoundError(f"Missing upload chunk {idx} of {total_parts}")
                with open(p, "rb") as src:
                    while True:
                        buf = src.read(4 * 1024 * 1024)
                        if not buf:
                            break
                        out.write(buf)
                        total_bytes += len(buf)
        tmp.replace(dest)
        shutil.rmtree(self.parts_dir / upload_id, ignore_errors=True)
        return total_bytes

    def put_file(self, local_path: Path, key: str) -> int:
        dest = self._object_path(key)
        if Path(local_path).resolve() != dest:
            shutil.copy2(local_path, dest)
        return dest.stat().st_size

    def materialize_to_local(self, key: str, dest_path: Path) -> Path:
        src = self._object_path(key)
        if not src.exists():
            raise FileNotFoundError(f"Object not found: {key}")
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if src != dest_path.resolve():
            shutil.copy2(src, dest_path)
        return dest_path

    def get_local_path_if_available(self, key: str) -> Optional[Path]:
        p = self._object_path(key)
        return p if p.exists() else None

    def delete_object(self, key: str) -> None:
        p = self._object_path(key)
        if p.exists():
            p.unlink()

    def exists(self, key: str) -> bool:
        return self._object_path(key).exists()

    def get_size(self, key: str) -> int:
        p = self._object_path(key)
        if not p.exists():
            raise FileNotFoundError(f"Object not found: {key}")
        return p.stat().st_size
