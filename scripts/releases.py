#!/usr/bin/env python3
"""Select stable upstream releases and record successful scheduled builds."""

import argparse
import base64
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from build import UPK_LIMIT, package_filename, parse_version, sha256


UPSTREAM_REPO = "music-assistant/server"
PROCESSED = "processed-upstream/"
MANAGED_RELEASE = "<!-- Managed by the Music Assistant UGOS release workflow. -->"
RELEASE_TAG = re.compile(r"upk-v([0-9]+\.[0-9]+\.[0-9]+)\.([0-9]{4})")


def api(endpoint):
    request = Request(f"https://api.github.com/{endpoint}", headers={
        "Accept": "application/vnd.github+json", "User-Agent": "music-assistant-ugos",
    })
    token = os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def pages(endpoint):
    separator = "&" if "?" in endpoint else "?"
    for page in range(1, 101):
        results = api(f"{endpoint}{separator}per_page=100&page={page}")
        yield from results
        if len(results) < 100:
            return
    raise RuntimeError("GitHub pagination limit reached")


def stable(release):
    if release.get("draft") or release.get("prerelease"):
        return False
    try:
        return not parse_version(release["tag_name"])[2]
    except ValueError:
        return False


def version_key(core):
    return tuple(map(int, core.split(".")))


def latest_stable():
    release = api(f"repos/{UPSTREAM_REPO}/releases/latest")
    if stable(release):
        return release
    return next(item for item in pages(f"repos/{UPSTREAM_REPO}/releases") if stable(item))


def select(repo, requested):
    if requested:
        parse_version(requested)
        try:
            return api(f"repos/{UPSTREAM_REPO}/releases/tags/{quote(requested, safe='')}")
        except HTTPError as error:
            if error.code != 404:
                raise
            # Some upstream releases use a leading v in Git but not in the image tag.
            alternative = requested[1:] if requested.startswith("v") else "v" + requested
            return api(f"repos/{UPSTREAM_REPO}/releases/tags/{quote(alternative, safe='')}")
    release = latest_stable()
    highest = (0, 0, 0)
    for ref in api(f"repos/{repo}/git/matching-refs/tags/{PROCESSED}"):
        try:
            _, core, preview = parse_version(ref["ref"].removeprefix("refs/tags/" + PROCESSED))
        except ValueError:
            continue
        if not preview:
            highest = max(highest, version_key(core))
    for existing in pages(f"repos/{repo}/releases"):
        tag = RELEASE_TAG.fullmatch(existing["tag_name"])
        if tag and not existing["draft"] and any(asset["name"].endswith(".upk") for asset in existing["assets"]):
            highest = max(highest, version_key(tag[1]))
    _, core, _ = parse_version(release["tag_name"])
    return release if version_key(core) > highest else None


def gh(*args):
    subprocess.run(["gh", *args], check=True)


def finalize(repo, revision, selection, bundle, approved, record):
    if not selection:
        return
    metadata = json.loads((bundle / "build-info.json").read_text())
    package = bundle / metadata["package"]
    expected = (bundle / "SHA256SUMS").read_text().split()[0]
    if sha256(package) != expected:
        raise RuntimeError("The UPK checksum does not match")
    if metadata["upstream_tag"] != selection["tag_name"]:
        raise RuntimeError("The bundle upstream tag does not match the selected release")

    blockers = list(metadata["redistribution_blockers"])
    if package.stat().st_size >= UPK_LIMIT:
        blockers.append("Package exceeds the GitHub Release asset limit (2 GiB).")
    if not approved:
        blockers.append("Repository redistribution approval is disabled.")
    if not stable(selection):
        blockers.append("Preview packages are kept in CI only.")

    if not blockers:
        tag = f'upk-v{metadata["package_version"]}'
        assets = [package, bundle / "SHA256SUMS", bundle / "build-info.json", bundle / "components.json"]
        assets += sorted(bundle.glob("music-assistant-*"))
        assets += sorted(bundle.glob("Dockerfile.ugos"))
        assets += [Path("THIRD_PARTY_NOTICES.md")]
        notes = bundle / "release-notes.md"
        catalog = bundle / "apps.json"
        catalog.write_text(json.dumps(catalog_document(repo, tag, metadata), indent=2) + "\n")
        assets.append(catalog)
        repository_releases = list(pages(f"repos/{repo}/releases"))
        existing = next((item for item in repository_releases if item["tag_name"] == tag), None)
        if existing and not existing["draft"]:
            matched = next((asset for asset in existing["assets"] if asset["name"] == package.name), None)
            if not matched or matched.get("digest") != "sha256:" + expected:
                raise RuntimeError(f"Release {tag} already exists with different assets; increase the build number")
        else:
            if existing:
                if MANAGED_RELEASE not in (existing.get("body") or ""):
                    raise RuntimeError(f"Release {tag} is an unmanaged draft")
            else:
                gh("release", "create", tag, "--repo", repo, "--target", revision, "--draft",
                   "--title", f'Music Assistant {metadata["upstream_version"]} for UGOS',
                   "--notes-file", str(notes))
            # An upload can fail after some files arrive. The draft can resume
            # on the next run, and remains private until the full set uploads.
            gh("release", "upload", tag, *map(str, assets), "--repo", repo, "--clobber")
            versions = [
                version_key(match[1]) + (int(match[2]),)
                for release in repository_releases
                if not release["draft"] and (match := RELEASE_TAG.fullmatch(release["tag_name"]))
            ]
            current = version_key(metadata["package_version"])
            is_latest = not versions or current > max(versions)
            gh("release", "edit", tag, "--repo", repo, "--draft=false",
               f"--latest={str(is_latest).lower()}", "--notes-file", str(notes))

    result = "Published the GitHub Release." if not blockers else "Publication skipped. " + " ".join(blockers)
    print(result)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a") as file:
            file.write(f'\n**UPK {metadata["package_version"]}** · {result}\n')
    if record and stable(selection):
        ref = "refs/tags/" + PROCESSED + metadata["upstream_version"]
        try:
            api(f"repos/{repo}/git/ref/{ref.removeprefix('refs/')}")
        except HTTPError as error:
            if error.code != 404:
                raise
            gh("api", f"repos/{repo}/git/refs", "--method", "POST", "-f", f"ref={ref}", "-f", f"sha={revision}")


def asset_url(repo, tag, name):
    return f"https://github.com/{repo}/releases/download/{tag}/{name}"


def catalog_document(repo, tag, metadata):
    app = dict(metadata["catalog"])
    app.update({
        "version": metadata["upstream_version"],
        "upk_version": metadata["package_version"],
        "icon_url": f"https://raw.githubusercontent.com/{repo}/main/ugos/rootfs_common/icon.png",
        "release_tag": tag,
        "download_urls": {"amd64": asset_url(repo, tag, metadata["package"])},
        "post_install_note": "Open Music Assistant and add Filesystem (local disk) with the path /media.",
    })
    return {"apps": [app]}


def sync_catalog(repo):
    candidates = []
    for release in pages(f"repos/{repo}/releases"):
        tag = RELEASE_TAG.fullmatch(release["tag_name"])
        if not tag or release["draft"] or release["prerelease"]:
            continue
        assets = {
            asset["name"] for asset in release["assets"]
            if asset["state"] == "uploaded" and asset["size"] > 0
        }
        if {"SHA256SUMS", "build-info.json", "apps.json"} <= assets:
            candidates.append((version_key(f"{tag[1]}.{tag[2]}"), release, assets))
    if not candidates:
        print("The app catalog is waiting for a published UPK.")
        return

    key, release, assets = max(candidates, key=lambda candidate: candidate[0])
    tag = release["tag_name"]
    with urlopen(asset_url(repo, tag, "apps.json"), timeout=30) as response:
        catalog = json.load(response)
    app, = catalog["apps"]
    package = package_filename(app["appname"], app["upk_version"])
    if (
        "upk-v" + app["upk_version"] != tag
        or package not in assets
        or app["download_urls"]["amd64"] != asset_url(repo, tag, package)
    ):
        raise ValueError("The published app catalog does not match its UPK")
    app["updated_at"] = release["published_at"][:10]

    endpoint = f"repos/{repo}/contents/apps.json"
    current = api(endpoint)
    current_catalog = json.loads(base64.b64decode(current["content"]))
    previous, = current_catalog["apps"]
    if key < version_key(previous["upk_version"]) or catalog == current_catalog:
        return
    payload = base64.b64encode((json.dumps(catalog, indent=2) + "\n").encode()).decode()
    gh("api", endpoint, "--method", "PUT", "--silent",
       "-f", f"message=Update Music Assistant catalog to {app['upk_version']}",
       "-f", f"sha={current['sha']}", "-f", f"content={payload}")
    print(f"App catalog synchronized with UPK {app['upk_version']}.")


def notes(selection, metadata):
    upstream = selection.get("html_url") or f'https://github.com/{UPSTREAM_REPO}/releases/tag/{selection["tag_name"]}'
    description = "See the README for installation steps and differences from upstream."
    return (
        f'{MANAGED_RELEASE}\n\n'
        f'## Music Assistant {metadata["upstream_version"]} for UGOS Pro\n\n'
        f'AMD64 / NASync · UPK {metadata["package_version"]} · image {metadata["image_variant"]}. '
        f'{description}\n\n'
        f'- [Upstream release notes]({upstream})\n'
        f'- [Installation](https://github.com/maxkonoplin/music-assistant-ugos#installation)\n'
        f'- Upstream AMD64 image digest: `{metadata["upstream_image_digest"]}`\n'
        f'- Embedded image configuration digest: `{metadata["image_config_digest"]}`\n'
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("select")
    plan.add_argument("--repo", required=True)
    plan.add_argument("--version")
    plan.add_argument("--output", type=Path, required=True)
    publish = commands.add_parser("finalize")
    publish.add_argument("--repo", required=True)
    publish.add_argument("--revision", required=True)
    publish.add_argument("--selection", type=Path, required=True)
    publish.add_argument("--bundle", type=Path, required=True)
    publish.add_argument("--approved", action="store_true")
    publish.add_argument("--record", action="store_true")
    catalog = commands.add_parser("sync-catalog")
    catalog.add_argument("--repo", required=True)
    args = parser.parse_args()
    if args.command == "sync-catalog":
        sync_catalog(args.repo)
    elif args.command == "select":
        selection = select(args.repo, args.version)
        args.output.write_text(json.dumps(selection))
        print(selection["tag_name"] if selection else "No new stable upstream release.")
    else:
        selection = json.loads(args.selection.read_text())
        metadata = json.loads((args.bundle / "build-info.json").read_text())
        (args.bundle / "release-notes.md").write_text(notes(selection, metadata))
        finalize(args.repo, args.revision, selection, args.bundle, args.approved, args.record)


if __name__ == "__main__":
    main()
