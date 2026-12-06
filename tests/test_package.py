import logging

from hera_local_runner import hello
from hera_local_runner.logging import logger
from hera_local_runner.logging.config import configure_logging


def test_hello_returns_project_greeting():
    assert hello() == "Hello from Hera Local Runner!"


def test_project_logger_emits_with_project_name(caplog):
    configure_logging()
    with caplog.at_level(logging.INFO):
        logger.info("project logger is ready")

    assert (
        "hera_local_runner",
        logging.INFO,
        "project logger is ready",
    ) in caplog.record_tuples
