"""Build Music Assistant from its public release commit using Debian's FFmpeg."""

import re
import shutil
from pathlib import Path

from build import DOCKER, PLATFORM, ROOT, run


IMAGE = "ghcr.io/maxkonoplin/music-assistant-ugos-runtime"
UPSTREAM = "https://github.com/music-assistant/server.git"
COMMIT = re.compile(r"[0-9a-f]{40}")
PYTHON_VERSION = re.compile(r"3\.[0-9]+(?:\.[0-9]+)?")


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Upstream Docker build changed near {old[:90]!r}")
    return text.replace(old, new, 1)


def compatible_dockerfile(base, server):
    # Use the same distro and FFmpeg ABI for PyAV and the runtime. No upstream
    # base image is referenced, so its proprietary files cannot survive in a layer.
    base, count = re.subn(r"(?ms)^FROM [^\n]+ AS ffmpeg-builder\n.*?(?=^FROM [^\n]+ AS pyav-builder)", "", base)
    if count != 1:
        raise ValueError("Expected the upstream FFmpeg and PyAV build stages")
    base, count = re.subn(r"(?m)^COPY --from=ffmpeg-builder .*\n", "", base)
    if count != 10:
        raise ValueError("Upstream FFmpeg copies changed")
    base = replace_once(base, "gcc g++ python3-dev pkg-config &&",
                        "gcc g++ python3-dev pkg-config libavcodec-dev libavdevice-dev "
                        "libavfilter-dev libavformat-dev libavutil-dev libswresample-dev "
                        "libswscale-dev &&")
    base = replace_once(base, "ENV PKG_CONFIG_PATH=/usr/local/lib/pkgconfig\n", "")
    base = replace_once(base, "FROM python:${PYTHON_VERSION}-slim-trixie\n",
                        "FROM python:${PYTHON_VERSION}-slim-trixie AS ugos-base\n")
    base = replace_once(
        base,
        "RUN sed -i 's/^Components: .*/Components: main contrib non-free non-free-firmware/' "
        "/etc/apt/sources.list.d/debian.sources\n",
        "",
    )
    base = replace_once(base, "        libfdk-aac2 \\\n", "        ffmpeg \\\n")
    base = replace_once(base, "RUN mkdir -p /usr/local/bin/widevine_cdm\n"
                        "COPY widevine_cdm/* /usr/local/bin/widevine_cdm/\n", "")
    if any(term in base for term in ("--enable-nonfree", "libfdk-aac", "COPY widevine")):
        raise ValueError("A restricted FFmpeg or Widevine step remains in the recipe")

    server = replace_once(server, "ARG BASE_IMAGE_VERSION=latest\n", "")
    server = replace_once(server, "FROM --platform=$BUILDPLATFORM ghcr.io/music-assistant/base:$BASE_IMAGE_VERSION",
                          "FROM ugos-base")
    if server.count("FROM ghcr.io/music-assistant/base:$BASE_IMAGE_VERSION") != 2:
        raise ValueError("Upstream server base image references changed")
    server = server.replace("FROM ghcr.io/music-assistant/base:$BASE_IMAGE_VERSION", "FROM ugos-base")
    server = replace_once(server, "ADD dist dist", "COPY --from=ugos-wheel /dist/ dist/")
    server = replace_once(server, '"$MASS_VERSION" "$MASS_REVISION" "$MASS_WHEEL_SHA256"',
                          '"$MASS_VERSION" "$MASS_REVISION" '
                          '"$(sha256sum dist/*.whl | cut -d\' \' -f1)"')
    server = replace_once(server, 'org.opencontainers.image.title="Music Assistant Server"',
                          'org.opencontainers.image.title="Music Assistant Server for UGOS (community build)"')

    wheel = """FROM python:${PYTHON_VERSION}-slim-trixie AS ugos-wheel
COPY . /source/
RUN python -m pip wheel --no-deps --wheel-dir /dist /source \\
    && test -n "$(ls /dist/music_assistant-*.whl)"
"""
    server = re.sub(r"(?m)^# syntax=.*\n", "", server, count=1)
    return base.rstrip() + "\n\n" + wheel + "\n" + server


def build_image(work, tag, version, revision_hint):
    source = work / "source"
    source.mkdir()
    run("git", "init", "-q", str(source))
    run("git", "-C", str(source), "fetch", "--quiet", "--depth", "1", UPSTREAM, f"refs/tags/{tag}")
    run("git", "-C", str(source), "checkout", "--quiet", "--detach", "FETCH_HEAD")
    revision = run("git", "-C", str(source), "rev-parse", "HEAD", capture=True).strip()
    if not COMMIT.fullmatch(revision) or (revision_hint and revision_hint != revision):
        raise ValueError("Upstream release commit does not match the official image revision")
    python_version = (source / ".python-version").read_text().strip()
    if not PYTHON_VERSION.fullmatch(python_version):
        raise ValueError("Unsupported upstream Python version")
    if (source / "music_assistant/helpers/app_secrets.json").exists():
        raise ValueError("Public upstream source contains a credentials file")

    recipe = compatible_dockerfile(
        (source / "Dockerfile.base").read_text(), (source / "Dockerfile").read_text()
    )
    project = source / "pyproject.toml"
    original = project.read_text()
    original_version = re.search(r'(?m)^version\s*=\s*"[0-9][^"]*"', original)
    if not original_version:
        raise ValueError("Could not find the upstream Python package version")
    # The upstream release action also sets this packaging metadata before building.
    project.write_text(replace_once(original, original_version[0], f'version = "{version}"'))
    shutil.rmtree(source / ".git")
    (source / "Dockerfile.ugos").write_text(recipe)
    (source / "Dockerfile.ugos.dockerignore").write_text(
        "*\n!pyproject.toml\n!setup.cfg\n!setup.py\n!MANIFEST.in\n!README*\n"
        "!LICENSE*\n!NOTICE*\n!requirements_all.txt\n!music_assistant/**\n"
    )
    image = f"{IMAGE}:{version}"
    run(DOCKER, "buildx", "build", "--platform", PLATFORM, "--load",
        "--file", str(source / "Dockerfile.ugos"), "--tag", image,
        "--build-arg", f"PYTHON_VERSION={python_version}", "--build-arg", f"MASS_VERSION={version}",
        "--build-arg", f"MASS_REVISION={revision}", str(source))
    return image, revision, recipe
