# Distribution and release builds

## Why the UPK includes an image

UGREEN's [Docker app specification](https://developer.ugnas.com/en/doc/backend/quick-start/develop-docker-app) requires a saved tar for each service image and architecture. Linux `ugcli` 1.1.0.31 rejected a Compose service that referenced the official image with no local tar. The SDK permits only the icon and Compose file in the common Docker-app root, and image tars in the architecture root. The documented Docker lifecycle is owned by UGOS. A registry-only Docker UPK or an arbitrary runtime download hook is outside the validated SDK path.

The UPK carries a single preloaded Linux AMD64 image, so the user installs it from App Center without configuring Docker projects or entering shell commands. The versioned Compose tag must match the image tar. The build records the exact original GHCR AMD64 manifest and the embedded image config digest.

## Image licensing and function coverage

The official `2.10.14` AMD64 image reported `--enable-nonfree` and included Widevine device files and shared app credentials. Upstream FFmpeg marks builds configured with that option as unredistributable. See the [upstream image recipe](https://github.com/music-assistant/server/blob/2.10.14/Dockerfile.base), the [FFmpeg license](https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md) and [Widevine terms](https://developers.google.com/widevine/drm/overview).

The compatibility build checks out the upstream release commit and changes packaging metadata for the wheel version. It uses the upstream Dockerfile with an automatically generated recipe that replaces its FFmpeg build with Debian's FFmpeg and builds PyAV against the same Debian libraries. It builds its base from Debian Python. The official Music Assistant base layers, FDK-AAC, Widevine device files and upstream shared service credentials are absent. All saved layer paths are scanned. The workflow also checks FFmpeg's actual license output and runs four audio codec tests through FFmpeg and PyAV. Where the server exposes the setup-flow API, the test adds the local source and waits for a FLAC fixture to appear in the library.

The official server selects FFmpeg's native AAC encoder. The compatibility build targets local FLAC/MP3, Yandex Music, Sendspin, Home Assistant and MCP. Account-backed tests and device discovery remain part of acceptance. Apple Music relies on Widevine and upstream credentials, so playback with that provider is unavailable out of the box. Other integrations that rely on shared credentials can require supported user credentials or may be unavailable. The original release's provider list is useful for finding support, and does not guarantee the behavior of any individual provider in the compatibility build.

The FFmpeg and layer checks establish that the identified components are absent. The full image also contains other components and libraries. The release policy requires a maintainer to confirm that the distribution arrangements satisfy their licenses and service terms, including corresponding source obligations, before setting repository variable `UPK_REDISTRIBUTION_APPROVED=true`. This is a policy switch for the build recipe, not a version-specific setting. Investigate changes to native binaries or dependencies before continuing distribution. See [third-party notices](../THIRD_PARTY_NOTICES.md).

## GitHub Actions

The workflow checks the official release feed every six hours at minute 17 UTC. It ignores previews and compares numerically against GitHub Releases with an UPK and the `processed-upstream/<version>` tags. The tag is written only after the build and tests pass. A build failure stays eligible for retry. Concurrent requests wait in the release queue and run in order. Pushes to the default branch, scheduled runs and manual runs with publication enabled upload tested stable packages to a draft GitHub Release. A draft is visible to users with write access. The workflow publishes verified drafts when repository redistribution approval is enabled. An image with detected redistribution blockers is kept off GitHub Releases and Actions artifacts. The installer is a Release asset. GitHub Packages is a separate registry.

For a maintainer build, use **Actions → Music Assistant UPK → Run workflow**. Set `version` to a release tag, and increase `build_number` only when rebuilding the same stable UPK for release. The default `auto` image mode selects the source build when the official image has a detected restriction. The `original` mode is useful for private validation of older tags when the newer public-source recipe does not apply. Preview builds use the separate `.0000` build number and stay in CI. An official image must exist for the selected platform and release.

The release job uses GitHub's built-in token for tags and Releases. Docker builds run without upstream or device secrets. UGREEN's developer authorization file is only used on the physical NAS.

The host-network advisory from `ugcli` is expected because Music Assistant uses it for player discovery. During `ugcli pack`, large images can take several minutes to compress. The build logs elapsed time and package size every minute while the SDK runs.

## App catalog

The root [apps.json](../apps.json) follows the [UGOS Pro Community App Store specification](https://club.ugnas.com/forum.php?mod=viewthread&tid=6529). It is served at the [permanent public URL](https://raw.githubusercontent.com/maxkonoplin/music-assistant-ugos/main/apps.json).

The build derives the application ID, supported architecture, category, port, display text and folder parameters from the SDK's generated package configuration. The release workflow generates the matching catalog with the package version, icon and direct AMD64 asset URL. It uploads the catalog alongside the UPK in the release and refreshes the root file after publication. Updates compare the four version components numerically and keep the highest published UPK. The first URL becomes available when the first UPK is published.

The store compares `upk_version` to find updates. Its install form uses the package's parameters. The catalog supplies labels and help for `DATA_PATH` and `MUSIC_PATH`. It is independent of UGREEN's App Center review and device authorizations.

## Developer build

Run from the repository with Python 3.11+, Git, Docker Engine/Desktop, Compose and Buildx. The script downloads and verifies the current pinned Linux `ugcli`. On macOS it runs the Linux tool in a container; the output still targets NASync AMD64.

```sh
python3 scripts/build.py 2.10.14
python3 -m unittest discover -s tests -v
python3 scripts/smoke.py dist/upk-2.10.14.0001
(cd dist/upk-2.10.14.0001 && shasum -a 256 -c SHA256SUMS)
```

Use `--digest sha256:...` to reuse a recorded upstream AMD64 manifest. For a private test of the original image, use `python3 scripts/build.py 2.10.14 --image-mode original --output dist/private`. The tool places all packages under ignored build output.

## UGREEN distribution

The public developer documentation provides two routes: per-device authorization for manually installed test UPKs and official submission for App Center review. It provides no documented public trust mechanism for an independent GitHub publisher or external automatic update feed. For reviewed applications, UGREEN handles listing and updates. The published review rules describe re-review of updates.

Ask UGREEN to clarify which review channels and signing arrangements apply to the target region, whether an approved UPK can be redistributed through GitHub, and whether scheduled releases can use an official submission API. Until confirmed, treat GitHub UPKs as packages for authorized devices and install upgrades manually. [UGREEN publishing guide](https://developer.ugnas.com/en/doc/backend/quick-start/publish) · [Review rules](https://developer.ugnas.com/doc/review/app-review/audit-key-points.html) · [Noust's App Center distribution](https://noust.dev/docs/guides/fleet/ugreen/)
