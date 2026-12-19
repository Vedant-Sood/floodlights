"""Deny outbound Python network operations in the standalone offline CLI."""

import socket
import sys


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
        if event in {
            "socket.connect",
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.gethostbyaddr",
            "socket.sendto",
            "socket.sendmsg",
        }:
            raise PermissionError("Outbound networking is disabled in this command.")

    sys.addaudithook(reject)
