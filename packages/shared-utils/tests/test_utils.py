import json
import pytest
from io import StringIO
from shared_utils.logging import configure_logging, get_logger, set_correlation_id, get_correlation_id

def test_json_log_output():
    stream = StringIO()
    configure_logging(stream=stream)
    logger = get_logger("test")
    logger.info("hello world")
    output = stream.getvalue().strip()
    record = json.loads(output)
    assert record["message"] == "hello world"
    assert "timestamp" in record
    assert record["level"] == "INFO"
    assert "logger" in record

def test_correlation_id_in_log():
    stream = StringIO()
    configure_logging(stream=stream)
    set_correlation_id("req-abc-123")
    logger = get_logger("test2")
    logger.warning("with corr")
    output = stream.getvalue().strip()
    record = json.loads(output)
    assert record["correlation_id"] == "req-abc-123"

def test_correlation_id_get_set():
    set_correlation_id("xyz-789")
    assert get_correlation_id() == "xyz-789"

def test_null_correlation_id_when_not_set():
    set_correlation_id("")  # reset
    stream = StringIO()
    configure_logging(stream=stream)
    logger = get_logger("test3")
    logger.info("no corr")
    output = stream.getvalue().strip()
    record = json.loads(output)
    assert record["correlation_id"] is None

from pydantic import ValidationError
from shared_utils.config import BaseServiceSettings

def test_settings_defaults():
    s = BaseServiceSettings(service_name="svc", environment="local")
    assert s.log_level == "INFO"
    assert s.service_name == "svc"

def test_settings_rejects_bad_environment():
    with pytest.raises(ValidationError):
        BaseServiceSettings(service_name="svc", environment="prod_invalid")

def test_settings_accepts_all_valid_environments():
    for env in ("local", "dev", "staging", "production"):
        s = BaseServiceSettings(service_name="svc", environment=env)
        assert s.environment == env

def test_settings_rejects_bad_log_level():
    with pytest.raises(ValidationError):
        BaseServiceSettings(service_name="svc", environment="local", log_level="VERBOSE")
