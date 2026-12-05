# Music Assistant for UGOS Pro

A community App Center package for [Music Assistant](https://www.music-assistant.io/). The first hardware target is UGREEN NASync DXP2800 (AMD64). The package opens the upstream Music Assistant interface, mounts a NAS music folder read-only and keeps server data in a separate folder selected during installation.

## Release status

Music Assistant **2.10.14** (UPK **2.10.14.0001**) passed the Linux AMD64 build and runtime checks. CI verified the web UI, FLAC indexing, and data persistence across a restart. The UPK and `SHA256SUMS` are available to repository maintainers in the draft release. Public downloads and catalog installation are pending publication. UPK 2.10.14.0001 is installed on a DXP2800 and its web interface responds (checked 2026-12-05); indexing, playback and upgrades on that device have not been verified. [CI run](https://github.com/mc-skynet/music-assistant-ugos/actions/runs/46274685286) · [Maintainer draft](https://github.com/mc-skynet/music-assistant-ugos/releases/tag/untagged-cf59a7e2409b4869a1fb)

## Installation

Install the **Docker** application from App Center. The package declares UGOS Pro **1.16.0.0000** and Docker suite **1.7.0.0000** as its minimum versions. In UGOS File Manager, create a private folder for Music Assistant data and identify the shared folder containing your music. Use separate, non-nested folders. Leave TCP ports 8095 (web/API) and 8097 (streaming) available.

Download the AMD64 NASync UPK and its matching `SHA256SUMS`. Verify the checksum, then open **App Center → Manual installation** and select the UPK. On the install form, select your private **Music Assistant data** folder and your **Local music folder**. Open **Music Assistant** from the desktop, create its admin account, and add **Filesystem (local disk)** with path `/media`. The direct LAN address is `http://NAS-IP:8095`. [GitHub Releases](https://github.com/mc-skynet/music-assistant-ugos/releases)

UGREEN documents manual installation of developer UPKs on authorized devices. A GitHub download does not confer that authorization. General distribution through App Center requires UGREEN review, and the ability to install a reviewed package downloaded from GitHub on an unauthorised NAS is unconfirmed. See [device authorization and the DXP2800 checklist](docs/nas-testing.md).

## Community App Store

1. In the [UGOS Pro Community App Store](https://club.ugnas.com/forum.php?mod=viewthread&tid=6529), open **Settings** and add an application source.
2. Use the [public Music Assistant catalog URL](https://raw.githubusercontent.com/mc-skynet/music-assistant-ugos/main/apps.json) as the source address, then refresh the store.
3. Open **Music Assistant** on an AMD64 NAS. At installation, select a private **Music Assistant data** folder and a separate **Local music folder**. The store uses the four-part UPK version to offer updates after a new package is published.

The catalog's first download becomes available when the first UPK is published. Installations still follow the NAS authorization requirements.

## Music and players

- **Local files.** Add one Filesystem source per media type. Local and streaming tracks can be linked by the original server. It selects the highest-quality version, preferring a local copy when quality is equal. [Filesystem sources](https://www.music-assistant.io/music-providers/local-files/) · [Stream selection](https://www.music-assistant.io/faq/tech-info/)
- **Yandex Music.** Add the built-in source and sign in with a device code. Browse **My Wave** and sync **Liked Tracks**. See [provider installation and updates](docs/yandex-music.md).
- **iPhone.** Open the LAN URL in Safari and enable the Sendspin web player. Select **This Device** to play on the iPhone. [iPhone playback](https://www.music-assistant.io/faq/stream-to/#my-iphone)
- **Home Assistant and AI clients.** Add the official Music Assistant integration in Home Assistant. For MCP clients, enable the upstream FastMCP Server plugin and follow its authentication setup. [Home Assistant](https://www.music-assistant.io/integration/) · [FastMCP](https://www.music-assistant.io/plugins/fastmcp-server/)

The compatibility build uses FFmpeg from Debian and the public Music Assistant release source. Integrations that require Music Assistant's shared service credentials or bundled Widevine device files can differ from the official image. [Compatibility and distribution](docs/distribution.md)

## Updates and recovery

Before upgrading, stop Music Assistant in App Center and copy its private data folder. Use the same data path when installing the newer UPK. The container also makes a cold backup before the new Music Assistant process can migrate the database. Keep the previous UPK and a matching backup for rollback. [Update, rollback and uninstall](docs/updates.md)

## Maintainers

[GitHub Actions](.github/workflows/upk.yml) checks stable upstream releases every six hours. It builds and tests the latest unprocessed release and uploads the verified UPK, checksums and build information to a draft GitHub Release. The draft becomes public when the distribution policy permits it. No per-release input is needed for releases that use the supported upstream build layout. [Build and release policy](docs/distribution.md)
