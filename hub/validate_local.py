"""Run the SDK's static CLI only, with a guard against TCP, UDP, DNS and binds."""
import runpy
import socket
import sys

attempts = []
ipv6_probes = []


def deny_network(event, args):
    if event in ("socket.connect", "socket.bind", "socket.sendto"):
        if args[0].family not in (socket.AF_INET, socket.AF_INET6):
            return
    elif not event.startswith("socket.get"):
        return
    if (event == "socket.bind" and args[0].family == socket.AF_INET6
            and args[1][:2] == ("::1", 0) and sys._getframe(1).f_code.co_name == "_has_ipv6"):
        ipv6_probes.append(event)
        raise PermissionError("Offline validation blocked the IPv6 loopback feature check")
    attempts.append(event)
    raise PermissionError("Offline validation blocked " + event)


if __name__ == "__main__":
    sys.addaudithook(deny_network)
    sys.argv = ["openenv", "validate", ".", "--level", "static", "--skip-build", "--json"]
    try:
        runpy.run_module("openenv.cli", run_name="__main__")
    finally:
        print("blocked IPv6 feature probes", len(ipv6_probes), file=sys.stderr)
        assert not attempts, attempts
