import pytest


@pytest.fixture(autouse=True)
def _fast_job_settings(settings):  # type: ignore[no-untyped-def]
    settings.JOB_BACKOFF_BASE_SECONDS = 0
    settings.JOB_POLL_INTERVAL_SECONDS = 0.01
