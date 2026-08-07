"""Pytest configuration for the try-it-on backend test suite."""

import pytest


@pytest.fixture(autouse=True)
def celery_tasks_eager():
    """Run Celery tasks synchronously in-process during tests (no worker required).

    Without this, tests that call POST /visualize would enqueue to RabbitMQ and
    hang waiting for a worker that does not exist in the test environment.
    task_always_eager=True makes delay() execute the task inline before returning,
    preserving the same observable behaviour the prior ThreadPoolExecutor had.
    """
    from app.tasks import celery_app

    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)
    yield
    celery_app.conf.update(task_always_eager=False, task_eager_propagates=False)
