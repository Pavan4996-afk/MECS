import logging

from mecs.logging_setup import configure_logging, get_logger


def test_get_logger_is_namespaced():
    assert get_logger("ui").name == "mecs.ui"


def test_configure_logging_is_idempotent():
    configure_logging("INFO")
    configure_logging("INFO")
    root = logging.getLogger("mecs")
    assert len(root.handlers) == 1
    assert root.level == logging.INFO
    assert root.propagate is False
