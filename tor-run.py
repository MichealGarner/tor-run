#!/usr/bin/env python3
"""Run one command through a temporary, unprivileged Tor client.

The Python counterpart of the tor-run Bash script, built on stem (python3-stem).
Exit status is the command's own, or one of the EX_* values below.
"""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import stem.control
import stem.process

# Standard <sysexits.h> exit codes, the same ones the Bash version uses
EX_USAGE = 64
EX_UNAVAILABLE = 69
EX_SOFTWARE = 70
EX_CANTCREAT = 73
EX_TEMPFAIL = 75

PROXY_VARS = ("ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")

# torsocks treats these as its own subcommands instead of programs to run
TORSOCKS_WORDS = {"on", "off", "show", "sh"}


class Parser(argparse.ArgumentParser):
    """argparse exits with 2 on a usage error; use EX_USAGE instead."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EX_USAGE, f"tor-run: {message}\n")


def positive_int(text):
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return int(text)


def parse_args(argv):
    parser = Parser(prog="tor-run", description="Run one command through Tor.")
    parser.add_argument("-t", dest="timeout", type=positive_int, default=90,
                        metavar="seconds", help="bootstrap timeout (default: 90)")
    parser.add_argument("-c", dest="cache", action="store_true",
                        help="cache directory information in ~/.cache/tor-run")
    parser.add_argument("-e", dest="env_only", action="store_true",
                        help="use proxy env vars, not torsocks (programs ignoring them go DIRECT)")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="command to run")
    args = parser.parse_args(argv)
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not args.command:
        parser.error("no command given")
    return args


def stop(signum, _frame):
    """Turn a signal into an exception, so that cleanup code runs."""
    raise SystemExit(128 + signum)


def start_tor(work, args):
    """Start tor; return (process, controller, socks_port) once bootstrapped."""
    torrc = work / "torrc"
    torrc.touch()  # empty, so that /etc/tor/torrc is ignored
    port_file = work / "control-port"

    tor_args = [
        "--defaults-torrc", str(torrc),
        "--SocksPort", "auto",
        "--ControlPort", "auto",
        "--ControlPortWriteToFile", str(port_file),
        "--CookieAuthentication", "1",
        "--DataDirectory", str(work / "data"),
    ]
    if args.cache:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        cache = base / "tor-run"
        cache.mkdir(parents=True, exist_ok=True)
        cache.chmod(0o700)
        tor_args += ["--CacheDirectory", str(cache)]

    # stem blocks until 100% and kills tor if it times out or is interrupted
    # setsid puts tor in its own session, so Ctrl+C reaches the command only
    tor = stem.process.launch_tor(tor_cmd="setsid", args=["tor", *tor_args],
                                  torrc_path=str(torrc),
                                  timeout=args.timeout, take_ownership=True)
    # Authenticating makes stem take ownership of this tor, so it exits as soon
    # as the control connection closes. Keep the controller open until the end.
    try:
        control_port = int(port_file.read_text().strip().rsplit(":", 1)[1])
        controller = stem.control.Controller.from_port(port=control_port)
        controller.authenticate()
        socks_port = controller.get_listeners(stem.control.Listener.SOCKS)[0][1]
    except BaseException:
        tor.kill()
        tor.wait()
        raise
    return tor, controller, socks_port


def run_command(args, socks_port):
    """Run the target command and return its exit status, shell style."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in PROXY_VARS}
    command = args.command
    if args.env_only:
        url = f"socks5h://127.0.0.1:{socks_port}"
        for name in ("ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY"):
            env[name] = env[name.lower()] = url
    else:
        if command[0] in TORSOCKS_WORDS:
            path = shutil.which(command[0])
            if path is None:
                print(f"tor-run: {command[0]}: command not found", file=sys.stderr)
                return 127
            command = [path, *command[1:]]
        command = ["torsocks", "-P", str(socks_port), *command]

    try:
        child = subprocess.Popen(command, env=env)
    except FileNotFoundError:
        print(f"tor-run: {command[0]}: command not found", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"tor-run: {command[0]}: permission denied", file=sys.stderr)
        return 126

    # Ctrl+C already reaches the command through the terminal, so only wait for
    # it. TERM and HUP are sent to this script alone, so pass them on.
    signal.signal(signal.SIGINT, lambda *_: None)
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, lambda number, _frame: child.send_signal(number))

    status = child.wait()
    return status if status >= 0 else 128 - status


def main(argv=None):
    args = parse_args(argv)

    for name in ["tor", "setsid"] + ([] if args.env_only else ["torsocks"]):
        if shutil.which(name) is None:
            print(f"tor-run: required dependency '{name}' is not installed", file=sys.stderr)
            return EX_UNAVAILABLE

    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, stop)

    try:
        with tempfile.TemporaryDirectory() as work:
            try:
                tor, controller, socks_port = start_tor(Path(work), args)
            except OSError as error:
                print(f"tor-run: {error}", file=sys.stderr)
                return EX_TEMPFAIL if "timeout" in str(error) else EX_SOFTWARE
            try:
                return run_command(args, socks_port)
            finally:
                controller.close()
                tor.terminate()
                tor.wait()
    except KeyboardInterrupt:
        return 130
    except OSError as error:
        print(f"tor-run: {error}", file=sys.stderr)
        return EX_CANTCREAT


if __name__ == "__main__":
    sys.exit(main())
