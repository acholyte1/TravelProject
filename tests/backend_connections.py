"""Test-only guard for service mocks and mixed integration routes."""
from contextlib import contextmanager
from unittest.mock import patch

import pymysql


@contextmanager
def mock_connection(**kwargs):
    """No real connection, including via a previously imported driver alias."""
    def denied(*args, **options):
        raise AssertionError("Unexpected connection outside service mock")

    with patch("pymysql.connect", side_effect=denied) as driver, \
            patch.object(pymysql.connections.Connection, "connect", side_effect=denied) as socket, \
            patch("db.get_connection", **kwargs) as connect:
        try:
            yield connect
        finally:
            driver.assert_not_called()
            socket.assert_not_called()


@contextmanager
def mixed_connections(side_effect):
    """Redirects and form requests consume the original queue exactly once."""
    with mock_connection(side_effect=side_effect) as connect:
        yield
        assert connect.call_count == len(side_effect)
