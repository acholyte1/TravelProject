"""Standalone allocation and cleanup probes, without a database."""
from contextlib import closing
from http.client import HTTPConnection
from threading import Thread
from unittest.mock import patch

from werkzeug import serving
from werkzeug.wrappers import Response

from browser_server import browser_server


def main():
    original = serving.make_server
    app = Response("ready")
    allocated = []

    def allocate(host, port, application, **kwargs):
        assert (host, port) == ("127.0.0.1", 0)
        if not allocated:
            server = original(host, 5060, application, **kwargs)
        else:
            assert allocated[-1].socket.fileno() == -1
            server = original(host, port, application, **kwargs)
        allocated.append(server)
        return server

    with patch.object(serving, "make_server", allocate):
        server = browser_server(app, threaded=True)
    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as client:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert allocated[0].server_port == 5060 and server.server_port != 5060
            client.request("GET", "/")
            assert client.getresponse().read() == b"ready"
        finally:
            server.shutdown()
            thread.join(5)
            server.server_close()
        assert not thread.is_alive() and server.socket.fileno() == -1
    print("PASS 5060 closed before reallocation, HTTP, cleanup", server.server_port)

    allocated.clear()
    def blocked(host, port, application, **kwargs):
        if allocated:
            assert allocated[-1].socket.fileno() == -1
        server = original(host, 5060, application, **kwargs)
        allocated.append(server)
        return server

    with patch.object(serving, "make_server", blocked):
        try:
            browser_server(app)
        except RuntimeError as error:
            assert "No browser-compatible" in str(error)
        else:
            raise AssertionError("Restricted port accepted")
    assert len(allocated) == 16 and all(s.socket.fileno() == -1 for s in allocated)
    print("PASS bounded exhaustion, 16 closed sockets")


if __name__ == "__main__":
    main()
