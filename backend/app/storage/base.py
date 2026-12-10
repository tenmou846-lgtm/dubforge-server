from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional


class StorageBackend(ABC):
    """Scalable object storage interface with multipart upload and local staging."""

    @abstractmethod
    def init_multipart(self, upload_id: str, key: str, content_type: str) -> Optional[str]:
        """Initialize a multipart upload; returns provider upload ID if applicable."""

    @abstractmethod
    def upload_part(
        self, upload_id: str, key: str, part_number: int, data: bytes, provider_upload_id: Optional[str] = None
    ) -> str:
        """Store a single chunk/part and return its ETag/checksum."""

    @abstractmethod
    def complete_multipart(
        self,
        upload_id: str,
        key: str,
        total_parts: int,
        provider_upload_id: Optional[str] = None,
    ) -> int:
        """Assemble all parts into the final object and return total size in bytes."""

    @abstractmethod
    def put_file(self, local_path: Path, key: str) -> int:
        """Upload a local file to object storage and return size in bytes."""

    @abstractmethod
    def materialize_to_local(self, key: str, dest_path: Path) -> Path:
        """Ensure an object is available at dest_path for FFmpeg processing."""

    @abstractmethod
    def get_local_path_if_available(self, key: str) -> Optional[Path]:
        """Return direct local Path if using local storage, else None."""

    @abstractmethod
    def delete_object(self, key: str) -> None:
        """Delete an object from storage."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Check whether an object exists."""

    @abstractmethod
    def get_size(self, key: str) -> int:
        """Return object size in bytes."""
