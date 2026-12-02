"""Where a rendered report lives.

Locally the report is a file and the API serves it. On Fargate it cannot be: two
tasks have two filesystems, and a task that restarts takes its reports with it.
So the same job writes through an interface — filesystem locally, S3 in AWS —
and the API redirects to a presigned URL instead of streaming a local file.

Nothing above this module knows which one is in use.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from ..config import Settings


class ReportStorage(Protocol):
    def save(self, job_id: str, pdf: Path) -> str: ...

    def url(self, location: str) -> str | None: ...

    def path(self, location: str) -> Path | None: ...


class LocalReports:
    """Filesystem storage: the location is the path, and the API serves it."""

    def save(self, job_id: str, pdf: Path) -> str:
        return str(pdf)

    def url(self, location: str) -> str | None:
        return None

    def path(self, location: str) -> Path | None:
        return Path(location)


class S3Reports:
    """S3 storage: the location is the object key, and the URL is presigned."""

    def __init__(
        self,
        bucket: str,
        *,
        prefix: str = "reports",
        region: str = "af-south-1",
        ttl_seconds: int = 900,
        client: Any | None = None,
    ) -> None:
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.region = region
        self.ttl_seconds = ttl_seconds
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            import boto3  # imported lazily: local deployments never need it

            self._client = boto3.client("s3", region_name=self.region)
        return self._client

    def _key(self, job_id: str, suffix: str) -> str:
        return f"{self.prefix}/{job_id}{suffix}"

    def save(self, job_id: str, pdf: Path) -> str:
        key = self._key(job_id, ".pdf")
        self.client.upload_file(str(pdf), self.bucket, key)
        sidecar = pdf.with_suffix(".json")
        if sidecar.exists():
            # The envelopes travel with the PDF: a report that cannot be
            # re-derived is a picture, not evidence.
            self.client.upload_file(
                str(sidecar), self.bucket, self._key(job_id, ".json")
            )
        return key

    def url(self, location: str) -> str | None:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": location},
            ExpiresIn=self.ttl_seconds,
        )

    def path(self, location: str) -> Path | None:
        return None


def from_settings(settings: Settings) -> ReportStorage:
    if settings.report_bucket:
        return S3Reports(
            settings.report_bucket,
            region=settings.aws_region,
            ttl_seconds=settings.report_url_ttl_seconds,
        )
    return LocalReports()
