"""Self-contained verification. Run in a separate Python process."""

import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path


def main():
    attempts = []

    def offline(event, args):
        if event.startswith("socket.get") or (
            event in {"socket.connect", "socket.bind", "socket.sendto"}
            and args[0].family in {socket.AF_INET, socket.AF_INET6}
        ):
            attempts.append(event)
            raise PermissionError("network disabled")

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory() as home:
        os.environ.clear()
        os.environ.update(
            HOME=home,
            PATH=os.defpath,
            GRADIO_ANALYTICS_ENABLED="False",
            HF_HUB_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            FASTMCP_ENV_FILE=os.devnull,
            FASTMCP_CHECK_FOR_UPDATES="off",
        )
        import test_routing

        suite = unittest.defaultTestLoader.loadTestsFromModule(test_routing)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if (
            attempts
            or not result.wasSuccessful()
            or ("--sdk" in sys.argv and result.skipped)
        ):
            raise SystemExit(1)
        print("No Python socket network attempts observed.")


if __name__ == "__main__":
    main()
