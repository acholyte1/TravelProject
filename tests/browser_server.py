"""Keep the OS-assigned socket bound until the browser test releases it."""
from werkzeug import serving


# Exclude privileged ports and restricted browser destinations above 1023.
RESTRICTED = {
    1719, 1720, 1723, 2049, 3659, 4045, 4190, 5060, 5061, 6000,
    6566, 6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080,
}


def browser_server(app, *, threaded=False):
    for _ in range(16):
        server = serving.make_server("127.0.0.1", 0, app, threaded=threaded)
        if server.server_port > 1023 and server.server_port not in RESTRICTED:
            return server
        # No serving thread has started yet. shutdown() here would block.
        server.server_close()
    raise RuntimeError("No browser-compatible loopback port allocated")
