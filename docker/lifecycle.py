"""Run inside the official Music Assistant image via the SDK's Compose configuration."""

import errno
import fcntl
import json
import os
import re
import signal
import socket
import sys
import tarfile
import tempfile
from contextlib import ExitStack
from pathlib import Path
from urllib.request import urlopen


DATA = Path("/data")
MEDIA = Path("/media")
STATE_DIR = ".ma-ugos"
BACKUP_DIR = "UGOS Backups"
PORTS = (8095, 8097)
BUILD_ID = re.compile(r"[a-zA-Z0-9._-]{1,150}")


def private_dir(directory, owner=None):
    try:
        directory.mkdir(mode=0o700)
        if owner and os.geteuid() == 0:
            os.chown(directory, owner.st_uid, owner.st_gid)
    except FileExistsError:
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"Expected a directory at {directory}")


def reserve_ports(stack):
    for port in PORTS:
        for family, address, loopback in (
            (socket.AF_INET, "0.0.0.0", "127.0.0.1"),
            (socket.AF_INET6, "::", "::1"),
        ):
            try:
                with socket.socket(family, socket.SOCK_STREAM) as connection:
                    connection.settimeout(0.2)
                    if connection.connect_ex((loopback, port)) == 0:
                        raise RuntimeError(f"TCP port {port} is unavailable (already listening)")
                probe = stack.enter_context(socket.socket(family, socket.SOCK_STREAM))
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if family == socket.AF_INET6:
                    probe.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                probe.bind((address, port))
                probe.listen()
            except OSError as error:
                if family == socket.AF_INET6 and error.errno in (
                    errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT, errno.EADDRNOTAVAIL
                ):
                    continue
                raise RuntimeError(f"TCP port {port} is unavailable ({error.strerror})") from error


def snapshot(data, previous):
    if not BUILD_ID.fullmatch(previous) or previous in (".", ".."):
        raise ValueError("Invalid previous package identifier")
    members = sorted(path for path in data.iterdir() if path.name not in (STATE_DIR, BACKUP_DIR))
    if not members:
        return
    owner = data.stat()
    backup_dir = data / BACKUP_DIR
    private_dir(backup_dir, owner)
    destination = backup_dir / f"before-upgrade-from-{previous}.tar.gz"
    if destination.is_file() and not destination.is_symlink():
        return

    # Rename only after the complete archive is flushed. A retry after migration must
    # never replace the original snapshot with data already opened by a newer server.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=backup_dir, prefix=".partial-", delete=False) as file:
            temporary = Path(file.name)
            if os.geteuid() == 0:
                os.fchown(file.fileno(), owner.st_uid, owner.st_gid)
            with tarfile.open(fileobj=file, mode="w:gz", compresslevel=1) as archive:
                for path in members:
                    archive.add(path, arcname=path.name)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(destination)
        directory_fd = os.open(backup_dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        print(f"Music Assistant data backed up to {destination}", flush=True)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def health(data, package, version):
    with urlopen("http://127.0.0.1:8095/info", timeout=3) as response:
        info = json.load(response)
    reported = str(info.get("server_version", "")).removeprefix("v")
    if (
        reported != version
        or not info.get("server_id")
        or info.get("status", "running") != "running"
    ):
        raise RuntimeError("Music Assistant is not ready")
    marker = data / STATE_DIR / "last-healthy"
    if not marker.exists() or marker.read_text().strip() != package:
        with tempfile.NamedTemporaryFile(mode="w", dir=marker.parent, delete=False) as file:
            file.write(package + "\n")
            temporary = Path(file.name)
        try:
            temporary.replace(marker)
        finally:
            temporary.unlink(missing_ok=True)


def start(data, media, package, command):
    if not data.is_dir() or not media.is_dir() or data.samefile(media):
        raise ValueError("Select two distinct directories for Music Assistant data and music")
    state = data / STATE_DIR
    private_dir(state)
    lock = os.open(state / "running.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.set_inheritable(lock, True)
        with ExitStack() as stack:
            reserve_ports(stack)
            marker = state / "last-healthy"
            previous = marker.read_text().strip() if marker.is_file() else "untracked"
            if previous != package:
                snapshot(data, previous)
        os.execvp(command[0], command)
    finally:
        os.close(lock)


def stop(signum, _frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    mode, package, version, *command = sys.argv[1:]
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        if mode == "health":
            health(DATA, package, version)
        else:
            start(DATA, MEDIA, package, command)
    except (OSError, RuntimeError, ValueError, tarfile.TarError) as error:
        sys.exit(f"Music Assistant {mode}: {error}")
