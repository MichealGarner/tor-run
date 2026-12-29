# tor-run

Run one command through a private, temporary Tor client. No `sudo`, no permanent service.

Each run starts its own `tor` as your user, on a free port, waits until it has bootstrapped, runs your command and then removes it.

There are two versions with the same options and exit statuses:

- `tor-run`, written in Bash. **This is the one I recommend.**
- `tor-run.py`, the same tool in Python using `stem`.

## Bash or Python?

For a job this small, use the Bash version.

| | `tor-run` (Bash) | `tor-run.py` (Python) |
| --- | --- | --- |
| Lines, without comments | 138 | 137 |
| Extra dependency | none | `python3-stem` |
| Start-up with `-c`, median of 5 runs | 3.1 s | 2.4 s |
| Start-up without `-c`, median of 5 runs | 4.1 s | 4.0 s |
| Memory used by the wrapper itself | about 3 MB | about 32 MB |
| `TERM` while a command runs | waits for the command to finish | passes it on to the command |

Python handles `TERM` better and reads Tor's port from the control port instead of the log. Neither changes whether your command goes through Tor. The price is a dependency that the [Tor Project describes](https://stem.torproject.org/) as mostly unmaintained, and about ten times the memory.

I would choose Python if the tool had to reuse one Tor client for several commands, keep guard state between runs, work with the control port or run as a service.

## Read this first

- **`-e` can fail open.** It only sets proxy environment variables. A program that ignores them connects directly, without Tor.
- **Every run is a new Tor client.** No guard (entry relay) state is kept between runs, and `-c` does not change that. Use it for occasional commands, not in a loop.
- **`torsocks` carries TCP only.** `ping` and other non-TCP traffic will not work.
- **Statically linked programs bypass Tor silently.** `torsocks` cannot hook them, so they connect from your real address and send DNS lookups in cleartext, with no warning. I confirmed this with a static `busybox wget`. `-e` helps only if the program honours proxy variables. Check with `file "$(command -v yourprogram)"` and look for `statically linked` or `static-pie linked`.
- **Tor hides where you come from, not what you send.** Use HTTPS or SSH.
- **`sh`, `show`, `on` and `off` are `torsocks` subcommands.** The script passes their full path so that `tor-run sh -c '...'` runs your shell.

## Install (Debian)

```bash
sudo apt-get update && sudo apt-get install -y tor torsocks curl
sudo systemctl disable --now tor && sudo systemctl stop tor@default   # optional: no background service
mkdir -p ~/.local/bin && install -m 755 tor-run ~/.local/bin/tor-run
```

For the Python version, also install `stem`:

```bash
sudo apt-get install -y python3-stem
install -m 755 tor-run.py ~/.local/bin/tor-run-py
```

## Use

```bash
tor-run -c curl -s https://check.torproject.org/api/ip
```

`"IsTor":true` means the request went through Tor.

| Option | Meaning |
| --- | --- |
| `-t seconds` | Bootstrap timeout, default 90 |
| `-c` | Cache directory information in `~/.cache/tor-run` for a faster start |
| `-e` | Set SOCKS5 proxy variables instead of using `torsocks` (see the warning above) |
| `-h` | Help |

## Exit status

The command's own exit status is passed through. The script's own failures use:

| Status | Meaning |
| --- | --- |
| 64 | Wrong usage |
| 69 | `tor` or `torsocks` not installed |
| 70 | `tor` exited early, or its port could not be found |
| 73 | Could not create a temporary or cache directory |
| 75 | Tor did not bootstrap in time |

A command can return the same numbers, so read the message on stderr too.

## Tested on

Debian 13 with Tor 0.4.9.15, torsocks 2.5.0 and stem 1.8.2. Both versions were tested with `curl` and `wget` in the default mode, `curl` with `-e`, three runs at once with `-c`, and `TERM` and `kill -9` against the script.

- With `-e`, `wget` rejects the `socks5h` address and Python's `urllib` fails; neither connected directly in testing. Python's `http.client` ignored the variables and did connect directly.
- Ctrl+C reaches your command, not Tor, so a command that handles it keeps its connection.
- In the Bash version, `TERM` takes effect once the running command returns. The Python version passes it to the command.
- After `kill -9`, `tor` exits by itself but the temporary directory is left behind.

## Licence

MIT
