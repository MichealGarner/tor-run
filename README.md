# tor-run

Run one command through a private, temporary Tor client. No `sudo`, no permanent service.

Each run starts its own `tor` as your user, on a free port, waits until it has bootstrapped, runs your command and then removes it.

## Read this first

- **`-e` can fail open.** It only sets proxy environment variables. A program that ignores them connects directly, without Tor.
- **Every run is a new Tor client.** No guard (entry relay) state is kept between runs, and `-c` does not change that. Use it for occasional commands, not in a loop.
- **`torsocks` carries TCP only.** `ping` and other non-TCP traffic will not work, and it cannot wrap statically linked programs.
- **Tor hides where you come from, not what you send.** Use HTTPS or SSH.
- **`sh`, `show`, `on` and `off` are `torsocks` subcommands.** The script passes their full path so that `tor-run sh -c '...'` runs your shell.

## Install (Debian)

```bash
sudo apt-get update && sudo apt-get install -y tor torsocks curl
sudo systemctl disable --now tor && sudo systemctl stop tor@default   # optional: no background service
mkdir -p ~/.local/bin && install -m 755 tor-run ~/.local/bin/tor-run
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

Debian 13 with Tor 0.4.9.15 and torsocks 2.5.0: `curl` and `wget` in the default mode, `curl` with `-e`, three runs at once with `-c`, and `TERM` and `kill -9` against the script.

- With `-e`, `wget` rejects the `socks5h` address and Python's `urllib` fails; neither connected directly in testing. Python's `http.client` ignored the variables and did connect directly.
- Ctrl+C reaches your command, not Tor, so a command that handles it keeps its connection.
- `TERM` takes effect once the running command returns.
- After `kill -9`, `tor` exits by itself but the temporary directory is left behind.

## Licence

MIT
