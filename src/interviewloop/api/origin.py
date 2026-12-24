"""Only pages served by this server may use it (api.md, "Who may call").

The server has no sign-in and listens on loopback only, but a page on another site can still make
the browser send it requests. With DNS rebinding the page's own name starts to resolve to
127.0.0.1, so the browser sends the page's requests here with that name in the `Host` header and
treats the answers as same-origin. So every request must name this machine in `Host`, and a
request that carries an `Origin` must come from this server's own origin.
"""

import ipaddress
import logging

from starlette.types import ASGIApp, Receive, Scope, Send

from interviewloop.api.models import ErrorBody, ErrorDetail

logger = logging.getLogger(__name__)

# Closed before the socket opens: the browser sees an HTTP 403.
REFUSED = 1008


def host_name(host: str) -> str:
    """The name in a `Host` header, without its port. IPv6 addresses keep no brackets."""
    if host.startswith("["):
        return host[1:].split("]", 1)[0]
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def is_local_host(host: str) -> bool:
    """True when a `Host` header names this machine: `localhost` or a loopback address.

    Any other name could be one that an attacker points at 127.0.0.1, so it is refused. That
    includes names under `localhost`, which this server never serves.
    """
    name = host_name(host)
    if name.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def own_origin(scheme: str, host: str) -> str | None:
    """This server's origin as the browser sees it, or None when `host` is not this machine."""
    if not is_local_host(host):
        return None
    web_scheme = "https" if scheme in ("https", "wss") else "http"
    return f"{web_scheme}://{host}"


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope["headers"]:
        if key == name:
            return bytes(value).decode("latin-1")
    return None


class LocalOnlyMiddleware:
    """Refuses requests whose `Host` is not this machine, and writes from other origins.

    HTTP: a foreign `Host` gets 400 `bad_host`, and an `Origin` that is not this server's own
    gets 403 `bad_origin`. Browsers send `Origin` on every cross-origin request and on writes, so
    that covers a form or `fetch` from another site. A same-origin GET carries none and passes.
    WebSocket: a foreign `Host` is refused before the socket opens. The voice route checks the
    `Origin` itself, because a socket must always carry one.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        host = _header(scope, b"host") or ""
        own = own_origin(scope.get("scheme", "http"), host)
        if own is None:
            logger.info("request refused reason=host type=%s", scope["type"])
            await self._refuse(
                scope, receive, send, 400, "bad_host", "This server only answers on 127.0.0.1."
            )
            return
        origin = _header(scope, b"origin")
        if scope["type"] == "http" and origin is not None and origin != own:
            logger.info("request refused reason=origin type=http")
            await self._refuse(
                scope, receive, send, 403, "bad_origin", "Requests from other sites are refused."
            )
            return
        await self.app(scope, receive, send)

    async def _refuse(
        self, scope: Scope, receive: Receive, send: Send, status: int, code: str, message: str
    ) -> None:
        if scope["type"] == "websocket":
            # The server's connect message comes first, then the close refuses the handshake.
            await receive()
            await send({"type": "websocket.close", "code": REFUSED, "reason": ""})
            return
        body = ErrorBody(error=ErrorDetail(code=code, message=message)).model_dump_json().encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
