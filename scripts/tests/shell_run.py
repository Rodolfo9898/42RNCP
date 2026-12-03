"""What you do by hand: `make docker-shell`, then `bash tests/mandatory.sh` typed in the shell it opens, then exit (used by `run-tests.sh --compare`).

    python3 -I shell_run.py tests/mandatory.sh        (in the project's folder)

The project's own docker-shell rule is used (its image, its display for the windows, the ~/.bashrc of the image), on a real terminal (a pty): `docker run -it`
needs one, and the tests that depend on a terminal (a pty, raw mode, stty) behave differently without it. The command is typed when the shell shows its
prompt, like a person would, and echoed like it. The exit status is the one of the tests (the typed line is `bash tests/x.sh; exit $?`).
"""

import fcntl
import os
import pty
import re
import select
import struct
import sys
import termios

PROMPT = re.compile(rb"[#$%>] $")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: shell_run.py tests/<script>.sh", file=sys.stderr)
        return 2
    typed = f"bash {sys.argv[1]}; exit $?\r".encode()
    pid, fd = pty.fork()
    if pid == 0:
        os.execvp("make", ["make", "docker-shell"])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 220, 0, 0))             # wide: the lines of the tests are not wrapped
    sent, tail = False, b""
    while True:
        ready, _, _ = select.select([fd], [], [], 1.0)
        if not ready:
            continue
        try:
            data = os.read(fd, 65536)
        except OSError:
            break
        if not data:
            break
        sys.stdout.buffer.write(data.replace(b"\r\n", b"\n"))
        sys.stdout.flush()
        tail = (tail + data)[-300:]
        if not sent and PROMPT.search(tail):                                          # the shell is waiting for a command: type it
            os.write(fd, typed)
            sent, tail = True, b""
    _, status = os.waitpid(pid, 0)
    if not sent:
        print("shell_run: the docker shell never showed a prompt, nothing was typed", file=sys.stderr)
        return 1
    return os.waitstatus_to_exitcode(status)


if __name__ == "__main__":
    sys.exit(main())
