"""Report queue: one interface, two transports.

Locally the job table *is* the queue, so the worker polls it. In AWS the table
remains the source of truth for status and SQS does the waking: a message says
which job to pick up, and a job can only be claimed once. Two transports, one
worker.

The client is injectable so the SQS path can be tested without an account.
"""

from __future__ import annotations

from typing import Any, Protocol

DEFAULT_REGION = "af-south-1"


class ReportQueue(Protocol):
    def publish(self, job_id: str) -> None: ...

    def receive(self, *, wait_seconds: int = 0) -> tuple[str, str] | None:
        """Return (job_id, receipt) or None."""
        ...

    def acknowledge(self, receipt: str) -> None: ...


class TableQueue:
    """Local transport: the table is polled directly, so there is nothing to send."""

    def publish(self, job_id: str) -> None:
        return None

    def receive(self, *, wait_seconds: int = 0) -> tuple[str, str] | None:
        return None

    def acknowledge(self, receipt: str) -> None:
        return None


class SqsQueue:
    """SQS transport. Messages carry only the job id; the table carries state."""

    def __init__(
        self,
        queue_url: str,
        *,
        region: str = DEFAULT_REGION,
        client: Any | None = None,
    ) -> None:
        self.queue_url = queue_url
        self.region = region
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            import boto3  # imported lazily: local deployments never need it

            self._client = boto3.client("sqs", region_name=self.region)
        return self._client

    def publish(self, job_id: str) -> None:
        self.client.send_message(QueueUrl=self.queue_url, MessageBody=job_id)

    def receive(self, *, wait_seconds: int = 0) -> tuple[str, str] | None:
        response = self.client.receive_message(
            QueueUrl=self.queue_url,
            MaxNumberOfMessages=1,
            WaitTimeSeconds=wait_seconds,
        )
        messages = response.get("Messages") or []
        if not messages:
            return None
        message = messages[0]
        return str(message["Body"]), str(message["ReceiptHandle"])

    def acknowledge(self, receipt: str) -> None:
        self.client.delete_message(QueueUrl=self.queue_url, ReceiptHandle=receipt)
