#!/usr/bin/env python3
"""Build an AMD64 NASync UPK with the pinned official UGREEN SDK."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from textwrap import indent
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
IMAGE = "ghcr.io/music-assistant/server"
PLATFORM = "linux/amd64"
UGCLI_VERSION = "1.1.0.31"
UGCLI_HASHES = {
    "amd64": "1156e7d5a980cfad4bd6f3bc08f09fd14918f2ae8a7e6632e8e052d24a87b3b6",
    "arm64": "fecbbc0c78c121900061b1075d3558ea098162688a567db27fc572cc59734274",
}
DEBIAN_IMAGE = "debian:12-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e"
VERSION = re.compile(
    r"(?:v)?(?P<core>(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))"
    r"(?P<prerelease>[-.]?[a-zA-Z][a-zA-Z0-9.-]*)?"
)
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
UPK_LIMIT = 2 * 1024**3
DOCKER = os.environ.get("DOCKER") or shutil.which("docker") or (
    "/Applications/Docker.app/Contents/Resources/bin/docker" if sys.platform == "darwin" else "docker"
)


def package_filename(app_id, version):
    return f"amd64_nasync_{app_id}_{version}.upk"


def catalog_metadata(config):
    display = next(item for item in config["i18n"] if item["langName"] == "en-US")
    parameters = []
    for parameter in config["installParameters"]["list"]:
        label = next(item for item in parameter["i18ns"] if item["langName"] == "en-US")
        parameters.append({
            "key": parameter["key"], "name": label["name"], "description": label["description"],
        })
    return {
        "appname": config["appId"],
        "display_name": display["name"],
        "description": display["description"],
        "homepage_url": display["official"],
        "category": config["tagTypes"][0],
        "platforms": [config["arch"]],
        "service_port": int(config["baseAccessInfo"]["portInfo"]["port"]),
        "install_params": parameters,
    }


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def run(*args, capture=False, **kwargs):
    return subprocess.run(
        args, check=True, text=True, stdout=subprocess.PIPE if capture else None, **kwargs
    ).stdout


def parse_version(version):
    match = VERSION.fullmatch(version)
    if not match or len(version) > 100:
        raise ValueError(f"Unsupported upstream version {version!r}")
    return version.removeprefix("v"), match["core"], bool(match["prerelease"])


def image_descriptor(image):
    return json.loads(run(DOCKER, "buildx", "imagetools", "inspect", image,
                          "--format", "{{json .Manifest}}", capture=True))


def resolve_image(tag):
    descriptor = image_descriptor(tag)
    if "manifests" in descriptor:
        matches = [
            manifest for manifest in descriptor["manifests"]
            if manifest.get("platform", {}).get("architecture") == "amd64"
            and manifest.get("platform", {}).get("os") == "linux"
        ]
        if len(matches) != 1:
            raise ValueError("Expected exactly one Linux AMD64 manifest in the official image")
        descriptor = matches[0]
    digest = descriptor["digest"]
    if not DIGEST.fullmatch(digest):
        raise ValueError("Invalid official image digest")
    return digest


def render_compose(tag, package, upstream, entrypoint):
    lifecycle = (ROOT / "docker/lifecycle.py").read_text().rstrip()
    template = (ROOT / "docker/compose.yaml.in").read_text()
    values = {
        "LIFECYCLE": indent(lifecycle, "  "),
        "IMAGE": json.dumps(tag),
        "PACKAGE": json.dumps(package),
        "VERSION": json.dumps(upstream),
        "COMMAND": json.dumps(["start", package, upstream, *entrypoint]),
    }
    return re.sub(r"@@([A-Z_]+)@@", lambda match: values[match[1]], template)


def verify_image_tar(path, tag, expected_config, inspect_layers=False):
    with tarfile.open(path, "r:") as tar:
        with tar.extractfile("manifest.json") as file:
            images = json.load(file)
        if len(images) != 1 or images[0]["RepoTags"] != [tag]:
            raise ValueError("The image tar must contain exactly the Compose image tag")
        with tar.extractfile(images[0]["Config"]) as file:
            saved_id = "sha256:" + hashlib.file_digest(file, "sha256").hexdigest()
        if expected_config and saved_id != expected_config:
            raise ValueError("The image tar does not match the pinned image configuration")
        if inspect_layers:
            for name in images[0]["Layers"]:
                with tar.extractfile(name) as file, tarfile.open(fileobj=file, mode="r|*") as layer:
                    for member in layer:
                        path = member.name.lower()
                        if (
                            "libfdk-aac" in path
                            or "widevine_cdm/" in path
                            or path.endswith(("/app_secrets.json", ".wvd", "/libwidevinecdm.so"))
                        ):
                            raise ValueError("A restricted file was found in a distributable image layer")
        return saved_id


def sdk_runner(stage):
    arch = "arm64" if platform.machine() in ("aarch64", "arm64") else "amd64"
    configured = os.environ.get("UGCLI")
    sdk = Path(configured).expanduser().resolve() if configured else stage / "ugcli"
    digest = UGCLI_HASHES[arch]
    if not configured:
        url = f"https://osswaf.ugnas.com/pro/ugcli/download/ugcli-v{UGCLI_VERSION}-linux-{arch}"
        with urlopen(url, timeout=90) as response, sdk.open("wb") as file:
            shutil.copyfileobj(response, file)
        sdk.chmod(0o755)
    if sha256(sdk) != digest:
        raise ValueError(f"ugcli does not match the pinned Linux {arch} v{UGCLI_VERSION} binary")
    if platform.system() == "Linux":
        return [str(sdk)], digest
    return [
        DOCKER, "run", "--rm", "--platform", f"linux/{arch}", "--network", "none",
        "--mount", f"type=bind,src={sdk},dst=/usr/local/bin/ugcli,readonly",
        "--mount", f"type=bind,src={stage},dst=/build",
        "--workdir", "/build/project", DEBIAN_IMAGE, "ugcli",
    ], digest


def pack_upk(ugcli, project, build_number, image_size):
    command = [*ugcli, "pack", "--arch", "amd64", "--product-series", "nasync",
               "--build", str(build_number)]
    print(f"Packing a {image_size / 1024**2:.0f} MiB image with ugcli.", flush=True)
    started = time.monotonic()
    with subprocess.Popen(command, cwd=project) as process:
        while True:
            try:
                status = process.wait(timeout=60)
                break
            except subprocess.TimeoutExpired:
                sizes = []
                for suffix in ("ugb", "upk"):
                    for path in (project / "build_dir").rglob(f"*.{suffix}"):
                        try:
                            sizes.append(path.stat().st_size)
                        except FileNotFoundError:
                            continue
                minutes = int((time.monotonic() - started) // 60)
                written = max(sizes, default=0) / 1024**2
                print(f"ugcli is still packing after {minutes} min. "
                      f"Largest package file written so far: {written:.0f} MiB.", flush=True)
    if status:
        raise subprocess.CalledProcessError(status, command)


def image_licensing(image_ref):
    output = run(
        DOCKER, "run", "--rm", "--platform", PLATFORM, "--network", "none",
        "--entrypoint", "/bin/sh", image_ref, "-ec",
        'ffmpeg -L 2>&1; if [ -d /usr/local/bin/widevine_cdm ]; then '
        'find /usr/local/bin/widevine_cdm -type f -print; fi; '
        'if [ -d /app ]; then find /app -name app_secrets.json -print; fi',
        capture=True,
    )
    issues = []
    if re.search(r"nonfree|unredistributable", output, re.IGNORECASE):
        issues.append("The embedded FFmpeg identifies itself as nonfree or unredistributable.")
    if re.search(r"(?im)^/usr/local/bin/widevine_cdm/.*\.(?:so|bin|dll|wvd|pem|der)$", output):
        issues.append("The image contains Widevine binaries or device data.")
    if re.search(r"(?m)^/app/.*/app_secrets\.json$", output):
        issues.append("The image bundles the upstream project's shared application credentials.")
    return issues


def collect_components(image_ref, source_revision):
    packages = run(
        DOCKER, "run", "--rm", "--platform", PLATFORM, "--network", "none",
        "--entrypoint", "dpkg-query", image_ref, "-W",
        "-f=${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n",
        capture=True,
    )
    python = run(
        DOCKER, "run", "--rm", "--platform", PLATFORM, "--network", "none",
        "--entrypoint", "python3", image_ref, "-c",
        "import importlib.metadata as m, json; "
        "print(json.dumps(sorted([dict(name=d.name, version=d.version, "
        "license=d.metadata.get('License-Expression') or d.metadata.get('License'), "
        "project_urls=d.metadata.get_all('Project-URL') or []) for d in m.distributions()], "
        "key=lambda d: d['name'].lower())))",
        capture=True,
    )
    debian = []
    for row in packages.splitlines():
        binary, version, source, source_version = row.split("\t")
        debian.append({
            "name": binary, "version": version, "source_name": source, "source_version": source_version,
            "source_url": f"https://snapshot.debian.org/package/{source}/{source_version}/",
        })
    return {"upstream_revision": source_revision, "debian_packages": debian, "python_packages": json.loads(python)}


def build(args):
    upstream, core, prerelease = parse_version(args.version)
    build_number = args.build_number if args.build_number is not None else (0 if prerelease else 1)
    if not 0 <= build_number <= 9999:
        raise ValueError("UGOS build numbers must be in the range 0–9999")
    if prerelease and build_number != 0:
        raise ValueError("For preview versions, build number 0 is reserved")
    package = f"{core}.{build_number:04d}"
    bundle_name = f"upk-{package}" + (f"-{upstream}" if prerelease else "")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / bundle_name
    if destination.exists():
        raise FileExistsError(f"Output already exists: {destination}")

    tag = f"{IMAGE}:{upstream}"
    digest = args.digest or resolve_image(tag)
    if not DIGEST.fullmatch(digest):
        raise ValueError("Digest must be a lowercase sha256 digest")
    image_ref = f"{IMAGE}@{digest}"
    manifest = json.loads(run(DOCKER, "buildx", "imagetools", "inspect", "--raw",
                              image_ref, capture=True))
    config_digest = manifest.get("config", {}).get("digest", "")
    if not DIGEST.fullmatch(config_digest):
        raise ValueError("The pinned digest must identify an image manifest, not an index")
    run(DOCKER, "pull", "--platform", PLATFORM, image_ref)
    upstream_image, = json.loads(run(DOCKER, "image", "inspect", image_ref, capture=True))
    upstream_labels = upstream_image["Config"].get("Labels") or {}
    reported = upstream_labels.get("org.opencontainers.image.version") or upstream_labels.get("io.hass.version")
    if reported and reported.removeprefix("v") != upstream:
        raise ValueError(f"The pinned image reports version {reported}, expected {upstream}")
    upstream_issues = image_licensing(image_ref)
    for issue in upstream_issues:
        print(f"Upstream redistribution check: {issue}", flush=True)
    use_compatible = args.image_mode == "compatible" or (args.image_mode == "auto" and upstream_issues)

    with tempfile.TemporaryDirectory(prefix=".build-", dir=output) as work:
        stage = Path(work)
        recipe = None
        revision = upstream_labels.get("org.opencontainers.image.revision")
        issues = upstream_issues
        expected_config = config_digest
        if use_compatible:
            from compatible import build_image

            tag, revision, recipe = build_image(stage, args.version, upstream, revision)
            image_ref = tag
            expected_config = None
            issues = image_licensing(image_ref)
            if issues:
                raise ValueError("Compatible image did not pass its runtime redistribution checks")
        image, = json.loads(run(DOCKER, "image", "inspect", image_ref, capture=True))
        if (image["Os"], image["Architecture"]) != ("linux", "amd64"):
            raise ValueError(f"Expected Linux AMD64 image for {tag}")
        config = image["Config"]
        entrypoint = (config.get("Entrypoint") or []) + (config.get("Cmd") or [])
        if not entrypoint:
            raise ValueError("The image has no startup command")

        project = stage / "project"
        common = project / "rootfs_common"
        images = project / "rootfs_amd64/images"
        common.mkdir(parents=True)
        images.mkdir(parents=True)
        source = (ROOT / "ugos/project.yaml").read_text()
        (project / "project.yaml").write_text(re.sub(
            r'^version: .+$', f'version: "{core}"', source, count=1, flags=re.MULTILINE
        ))
        shutil.copyfile(ROOT / "ugos/rootfs_common/icon.png", common / "icon.png")
        compose = common / "docker-compose.yaml"
        compose.write_text(render_compose(tag, package, upstream, entrypoint))
        ugcli, sdk_digest = sdk_runner(stage)
        if args.check_registry_only:
            result = subprocess.run([*ugcli, "check"], cwd=project, capture_output=True, text=True)
            print(result.stdout + result.stderr, end="")
            if result.returncode == 0 or "missing image tar" not in result.stdout + result.stderr:
                raise ValueError("ugcli did not report a missing image tar for the registry-only build")
            print("ugcli rejected the registry-only project without an image tar", flush=True)
        if image_ref != tag:
            run(DOCKER, "image", "tag", image_ref, tag)
        image_tar = images / "music-assistant.tar"
        run(DOCKER, "image", "save", "--platform", PLATFORM, "--output", str(image_tar), tag)
        saved_config = verify_image_tar(image_tar, tag, expected_config, not issues)
        run(*ugcli, "check", cwd=project)
        pack_upk(ugcli, project, build_number, image_tar.stat().st_size)

        generated = json.loads((project / "build_dir/rootfs/config.json").read_text())
        if generated["version"]["version"] != package or generated["arch"] != "amd64":
            raise ValueError("ugcli generated an unexpected package version or architecture")
        upk = project / "build_dir/pkgs/upk" / package_filename(generated["appId"], package)
        if upk.stat().st_size <= 0:
            raise ValueError("ugcli produced an empty package")
        bundle = stage / "bundle"
        bundle.mkdir()
        upk.rename(bundle / upk.name)
        (bundle / "SHA256SUMS").write_text(f"{sha256(bundle / upk.name)}  {upk.name}\n")
        shutil.copyfile(compose, bundle / "docker-compose.yaml")
        (bundle / "components.json").write_text(json.dumps(collect_components(image_ref, revision), indent=2) + "\n")
        if recipe:
            (bundle / "Dockerfile.ugos").write_text(recipe)
            for name in ("LICENSE", "NOTICE"):
                source_file = stage / "source" / name
                if source_file.is_file():
                    shutil.copyfile(source_file, bundle / f"music-assistant-{name}")
        metadata = {
            "package": upk.name, "package_bytes": (bundle / upk.name).stat().st_size,
            "package_version": package, "upstream_version": upstream,
            "upstream_tag": args.version, "prerelease": prerelease, "image_tag": tag,
            "upstream_image_digest": digest, "upstream_image_config_digest": config_digest,
            "upstream_revision": revision, "image_config_digest": saved_config, "platform": PLATFORM,
            "image_variant": "compatible" if use_compatible else "original",
            "upstream_redistribution_blockers": upstream_issues,
            "ugcli_version": UGCLI_VERSION, "ugcli_sha256": sdk_digest,
            "redistribution_blockers": issues,
            "catalog": catalog_metadata(generated),
        }
        (bundle / "build-info.json").write_text(json.dumps(metadata, indent=2) + "\n")
        bundle.rename(destination)
    print(f"Installation package: {destination / upk.name}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="GitHub/GHCR version of Music Assistant")
    parser.add_argument("--digest", help="Use a previously recorded AMD64 manifest digest")
    parser.add_argument("--build-number", type=int)
    parser.add_argument("--image-mode", choices=("auto", "compatible", "original"), default="auto",
                        help="Auto uses the source build if the upstream image has restricted files")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--check-registry-only", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        build(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Build failed: {error}\n")


if __name__ == "__main__":
    main()
