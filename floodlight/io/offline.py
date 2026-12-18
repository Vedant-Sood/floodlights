"""Deny outbound Python network operations in the standalone offline CLI."""

import sys


def protect_offline_process() -> None:
    """Block Python DNS and outbound sockets while allowing local piped IO."""

    def reject(event: str, args: tuple[object, ...]) -> None:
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
