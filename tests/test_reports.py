"""Report content and job lifecycle.

The PDF engine needs Pango, which a CI container has and a laptop may not, so
the tests that matter most — what the document says, and that a job cannot be
lost — run against the HTML and the table, not the renderer.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import Engine

from climate_resilience.reports import content, jobs
from climate_resilience.store import repository

MART = Path("data/mart.db")
pytestmark = pytest.mark.skipif(
    not MART.exists(), reason="run `climate-resilience mart` to build data/mart.db"
)


@pytest.fixture(scope="module")
def engine() -> Engine:
    return repository.make_engine(f"sqlite:///{MART}")


def test_a_ward_report_names_the_scope_and_carries_the_flood_caveat(engine) -> None:
    data = content.collect(engine, "ward 75")
    html = content.render_html(data, run_id="abc123")

    assert "Ward 75" in html
    # The caveat is in the page frame, so it appears on every page.
    assert "@top-center" in html
    assert "Pluvial" in html


def test_every_figure_in_the_report_appears_in_the_appendix(engine) -> None:
    data = content.collect(engine, "ward 75")
    html = content.render_html(data, run_id="abc123")

    for _, envelope in data.rows:
        assert envelope.indicator_id in html
        for dataset in envelope.datasets:
            assert dataset.id in html
            assert dataset.licence in html


def test_ward_level_heat_is_reported_as_unavailable_not_as_zero(engine) -> None:
    data = content.collect(engine, "ward 75")
    html = content.render_html(data, run_id="abc123")

    headline = dict((label, value) for label, value, _ in data.headline)
    assert "not published" in headline["Hot days (Tmax ≥ 35 °C)"].lower()
    assert "5-cell climate grid" in html
    assert data.heat_rows == []


def test_municipal_heat_has_a_series_and_a_headline(engine) -> None:
    data = content.collect(engine, "ethekwini")

    assert data.heat_rows
    assert dict((label, value) for label, value, _ in data.headline)[
        "Hot days (Tmax ≥ 35 °C)"
    ].endswith("days")


def test_identical_return_periods_are_explained_rather_than_left_to_look_wrong(
    engine,
) -> None:
    data = content.collect(engine, "ward 75")

    assert any("identical at 10, 50 and 100 years" in text for text in data.limitations)


def test_the_coastal_zero_is_stated_once_and_with_a_reason(engine) -> None:
    data = content.collect(engine, "ward 75")

    mentions = [
        text
        for text in data.limitations
        if "Coastal exposure is published as zero" in text
    ]
    assert len(mentions) == 1


def test_an_unknown_scope_raises_rather_than_rendering_an_empty_report(engine) -> None:
    with pytest.raises(LookupError):
        content.collect(engine, "Atlantis")


def test_a_job_runs_once_and_records_its_artifact(tmp_path, engine) -> None:
    jobs.ensure_schema(engine)
    job_id = jobs.enqueue(engine, "ethekwini")

    claimed = jobs.claim(engine)
    assert claimed is not None
    assert claimed.job_id == job_id
    assert claimed.status == "running"
    # The job is no longer claimable while it is running.
    assert jobs.claim(engine) is None or jobs.claim(engine).job_id != job_id

    jobs.finish(engine, job_id, tmp_path / "report.pdf")
    assert jobs.claim(engine) is None


def test_a_failed_job_records_why(engine) -> None:
    job_id = jobs.enqueue(engine, "ethekwini")
    claimed = jobs.claim(engine)

    jobs.fail(engine, job_id, "renderer exploded")

    from sqlalchemy import text

    with engine.connect() as connection:
        row = connection.execute(
            text("select status, error from report_job where job_id = :id"),
            {"id": job_id},
        ).first()
    assert claimed is not None
    assert row[0] == "failed"
    assert "renderer exploded" in row[1]


def test_renderer_failure_is_reported_with_an_action(engine, tmp_path) -> None:
    """If Pango is missing, the message must name the fix, not a dlopen trace."""
    try:
        jobs.render_pdf("<h1>x</h1>", tmp_path / "x.pdf")
    except jobs.RendererUnavailable as exc:
        assert "pango" in str(exc).lower()
    else:  # the library is present, so the renderer is exercised end to end
        assert (tmp_path / "x.pdf").read_bytes().startswith(b"%PDF")


def test_the_job_queue_works_on_postgres_not_only_sqlite() -> None:
    """The first report in AWS failed here: `datetime('now')` is SQLite-only.

    The test is skipped when Postgres is unreachable, which is why the bug
    survived the suite until a container ran it against the real database.
    """
    import os

    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import OperationalError

    dsn = os.environ.get(
        "CRP_TEST_POSTGRES", "postgresql+psycopg://crp:crp@localhost:5433/crp"
    )
    try:
        pg = create_engine(dsn)
        with pg.begin() as connection:
            connection.execute(text("create schema if not exists reports_test"))
            connection.execute(text("set search_path to reports_test"))
    except Exception as error:  # noqa: BLE001 - absent database is a skip
        pytest.skip(f"Postgres unavailable: {error}")

    try:
        with pg.begin() as connection:
            connection.execute(text("drop table if exists report_job"))

        job_id = jobs.enqueue(pg, "ethekwini")
        claimed = jobs.claim(pg)

        assert claimed is not None
        assert claimed.job_id == job_id
        jobs.finish(pg, job_id, Path("/tmp/ignored.pdf"))
        with pg.connect() as connection:
            row = connection.execute(
                text("select status, finished_at from report_job where job_id = :id"),
                {"id": job_id},
            ).first()
        assert row[0] == "done"
        assert row[1] is not None
    except OperationalError as error:
        pytest.skip(f"Postgres unavailable: {error}")
    finally:
        try:
            with pg.begin() as connection:
                connection.execute(text("drop table if exists report_job"))
        finally:
            pg.dispose()


def test_the_report_states_rainfall_and_trends_with_significance(engine) -> None:
    data = content.collect(engine, "ethekwini")

    labels = {label: reading for label, _, _, reading in data.trends}
    assert "Rainfall" in labels
    assert labels["Rainfall"] == "not significant"
    assert labels["Hot days"] == "significant"
    assert data.rainfall is not None


def test_a_ward_report_does_not_invent_climate_trends(engine) -> None:
    data = content.collect(engine, "ward 75")
    html = content.render_html(data, run_id="abc123")

    assert data.trends == []
    assert data.climate_unavailable is not None
    assert "not per ward" in html


def test_the_rendered_pdf_contains_the_trends_reading(engine, tmp_path) -> None:
    """The HTML is checked above; this checks the document a planner receives."""
    pypdfium2 = pytest.importorskip("pypdfium2")
    data = content.collect(engine, "ethekwini")
    html = content.render_html(data, run_id="abc123")

    try:
        target = jobs.render_pdf(html, tmp_path / "report.pdf")
    except jobs.RendererUnavailable as exc:
        pytest.skip(str(exc))

    document = pypdfium2.PdfDocument(str(target))
    text = "".join(page.get_textpage().get_text_range() for page in document)
    assert "Climate trends" in text
    assert "not significant" in text
    assert "Pluvial" in text


class FakeSqs:
    def __init__(self, body: str) -> None:
        self.body = body
        self.sent: list[str] = []
        self.deleted: list[str] = []

    def send_message(self, *, QueueUrl: str, MessageBody: str) -> None:  # noqa: N803
        self.sent.append(MessageBody)

    def receive_message(self, *, QueueUrl: str, MaxNumberOfMessages: int, WaitTimeSeconds: int):  # noqa: N803
        return {"Messages": [{"Body": self.body, "ReceiptHandle": "receipt-1"}]}

    def delete_message(self, *, QueueUrl: str, ReceiptHandle: str) -> None:  # noqa: N803
        self.deleted.append(ReceiptHandle)


def test_the_sqs_transport_publishes_receives_and_acknowledges() -> None:
    from climate_resilience.reports.queue import SqsQueue

    fake = FakeSqs("job-123")
    queue = SqsQueue("https://sqs.example/queue", client=fake)

    queue.publish("job-123")
    message = queue.receive(wait_seconds=1)
    assert message == ("job-123", "receipt-1")
    queue.acknowledge("receipt-1")

    assert fake.sent == ["job-123"]
    assert fake.deleted == ["receipt-1"]


def test_a_sqs_message_is_claimed_by_id_and_cannot_be_claimed_twice(engine) -> None:
    job_id = jobs.enqueue(engine, "ethekwini")

    first = jobs.claim_one(engine, job_id)
    second = jobs.claim_one(engine, job_id)

    assert first is not None and first.job_id == job_id
    assert second is None


def test_the_local_transport_sends_nothing(engine) -> None:
    from climate_resilience.reports.queue import TableQueue

    transport = TableQueue()
    transport.publish("job-1")
    assert transport.receive() is None


class FakeS3Client:
    def __init__(self) -> None:
        self.uploads: list[tuple[str, str, str]] = []
        self.presigned: list[str] = []

    def upload_file(self, filename: str, bucket: str, key: str) -> None:
        self.uploads.append((filename, bucket, key))

    def generate_presigned_url(self, operation: str, *, Params, ExpiresIn):  # noqa: N803
        self.presigned.append(Params["Key"])
        return f"https://s3.example/{Params['Key']}?ttl={ExpiresIn}"


def test_s3_storage_uploads_the_pdf_and_its_sidecar(tmp_path) -> None:
    from climate_resilience.reports.storage import S3Reports

    pdf = tmp_path / "job.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    pdf.with_suffix(".json").write_text("{}", encoding="utf-8")
    client = FakeS3Client()
    storage = S3Reports("bucket", prefix="reports", client=client)

    location = storage.save("job", pdf)

    assert location == "reports/job.pdf"
    assert [key for _, _, key in client.uploads] == [
        "reports/job.pdf",
        "reports/job.json",
    ]
    assert storage.path(location) is None
    assert "reports/job.pdf" in (storage.url(location) or "")


def test_local_storage_returns_a_path_and_no_url(tmp_path) -> None:
    from climate_resilience.reports.storage import LocalReports

    pdf = tmp_path / "job.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    storage = LocalReports()

    location = storage.save("job", pdf)

    assert storage.path(location) == pdf
    assert storage.url(location) is None
