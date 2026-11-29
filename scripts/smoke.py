#!/usr/bin/env python3
"""Verify a bundle and exercise the shipped Compose with the image in Docker."""

import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from build import DOCKER, sha256, run


SMOKE_CODE = """
import av
import io
import json
import subprocess
from pathlib import Path
from urllib.request import urlopen

with urlopen("http://127.0.0.1:8095/", timeout=5) as response:
    assert response.status == 200 and "text/html" in response.headers["content-type"]
with urlopen("http://127.0.0.1:8095/info", timeout=5) as response:
    info = json.load(response)
    assert info["server_version"].removeprefix("v") == __import__("sys").argv[1]
    assert info.get("status", "running") == "running"

for codec, fmt in (("flac", "flac"), ("libmp3lame", "mp3"), ("aac", "adts"), ("libopus", "ogg")):
    stream = subprocess.check_output([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
        "-i", "sine=frequency=440:sample_rate=48000", "-t", "0.2",
        "-c:a", codec, "-f", fmt, "pipe:1",
    ])
    with av.open(io.BytesIO(stream), mode="r", format="aac" if fmt == "adts" else fmt) as audio:
        assert sum(frame.samples for frame in audio.decode(audio=0)) >= 9000, codec
assert Path("/media/fixture.txt").read_text() == "read-only media"
try:
    Path("/media/write-probe").write_text("x")
except OSError as error:
    assert error.errno == 30, error
else:
    raise AssertionError("The library must not be writable")
"""


def wait_healthy(compose, env):
    service = "music-assistant"
    container = run(*compose, "ps", "-q", service, capture=True, env=env).strip()
    if not container:
        raise RuntimeError("Compose did not create the Music Assistant container")
    stop = time.monotonic() + 180
    while time.monotonic() < stop:
        state = run(DOCKER, "inspect", "--format", "{{.State.Status}} {{.State.Health.Status}}",
                    container, capture=True).strip()
        if state == "running healthy":
            return
        if state.startswith("exited") or state.endswith("unhealthy"):
            break
        time.sleep(3)
    raise RuntimeError(f"Music Assistant did not become healthy ({state})")


def smoke(bundle):
    meta = json.loads((bundle / "build-info.json").read_text())
    package = bundle / meta["package"]
    expected = f'{sha256(package)}  {package.name}'
    if (bundle / "SHA256SUMS").read_text().strip() != expected:
        raise ValueError("Package checksum mismatch")
    with package.open("rb") as file:
        if not file.readline(64).startswith(b"UGREEN-PKG-V2-FORMAT"):
            raise ValueError("The package is missing its UPK v2 header")

    smoke_runtime(bundle / "docker-compose.yaml", meta)


def smoke_runtime(compose_file, meta):
    with tempfile.TemporaryDirectory(prefix="ma-ugos-smoke-") as directory:
        work = Path(directory)
        data, media = work / "data", work / "media"
        data.mkdir()
        media.mkdir()
        (media / "fixture.txt").write_text("read-only media")
        (data / "fixture.txt").write_text("previous package data")
        (data / ".ma-ugos").mkdir()
        (data / ".ma-ugos/last-healthy").write_text("1.0.0.0001\n")
        env = dict(os.environ, DATA_PATH=str(data), MUSIC_PATH=str(media), TZ="UTC")
        compose = [DOCKER, "compose", "-p", work.name, "-f", str(compose_file)]
        config = json.loads(run(*compose, "config", "--format", "json", capture=True, env=env))
        service = config["services"]["music-assistant"]
        assert service["network_mode"] == "host" and service["restart"] == "unless-stopped"
        assert service["image"] == meta["image_tag"] and service["pull_policy"] == "never"
        assert not service.get("privileged") and not service.get("cap_add")

        # Keep this test isolated from any server on the host. UGOS boot and LAN
        # discovery still require a physical device running the real configuration.
        override = work / "override.yaml"
        override.write_text("services:\n  music-assistant:\n    network_mode: bridge\n")
        compose += ["-f", str(override)]
        try:
            run(*compose, "up", "-d", env=env)
            wait_healthy(compose, env)
            run(*compose, "exec", "-T", "music-assistant", "python3", "-c",
                SMOKE_CODE, meta["upstream_version"], env=env)
            backup = data / "UGOS Backups/before-upgrade-from-1.0.0.0001.tar.gz"
            with tarfile.open(backup, "r:gz") as archive:
                assert archive.extractfile("fixture.txt").read() == b"previous package data"
            backup_hash = sha256(backup)
            run(*compose, "restart", env=env)
            wait_healthy(compose, env)
            assert (data / "fixture.txt").read_text() == "previous package data"
            assert sha256(backup) == backup_hash
            assert (data / ".ma-ugos/last-healthy").read_text().strip() == meta["package_version"]
        except Exception:
            subprocess.run([*compose, "logs", "--tail", "60"], env=env, check=False)
            raise
        finally:
            subprocess.run([*compose, "down"], env=env, check=False)
    print("UPK checksum, Music Assistant startup, restart, backup and audio codec checks passed.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 scripts/smoke.py /path/to/dist/upk-version")
    smoke(Path(sys.argv[1]).resolve())
