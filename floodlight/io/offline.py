"""Deny outbound Python network operations in the standalone offline CLI."""

import socket
import sys
import threading
from typing import Any

_pairing = threading.local()


def _allow_local_socketpair() -> None:
    """Permit the loopback connect inside socketpair, which Windows event loops need."""
    original: Any = socket.socketpair

    def socketpair(*args: Any, **kwargs: Any) -> Any:
        previous = getattr(_pairing, "active", False)
        _pairing.active = True
        try:
            return original(*args, **kwargs)
        finally:
            _pairing.active = previous

    vars(socket)["socketpair"] = socketpair


def protect_offline_process() -> None:
    """Block Python DNS and outbound sockets while allowing local piped IO."""

    def reject(event: str, args: tuple[object, ...]) -> None:
        # Local Secret Service keyrings communicate over Unix domain sockets.
        if (
            event == "socket.connect"
            and hasattr(socket, "AF_UNIX")
            and getattr(args[0], "family", None) == socket.AF_UNIX
        ):
            return
        if (
            event == "socket.connect"
            and getattr(_pairing, "active", False)
            and isinstance(args[1], tuple)
            and args[1][0] in {"127.0.0.1", "::1"}
        ):
            return
        if event in {
            "socket.connect",
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.gethostbyaddr",
            "socket.sendto",
            "socket.sendmsg",
        }:
            raise PermissionError("Outbound networking is disabled in this command.")

    _allow_local_socketpair()
    sys.addaudithook(reject)
