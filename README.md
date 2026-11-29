# Music Assistant for UGOS Pro

A community App Center package for [Music Assistant](https://www.music-assistant.io/). The first hardware target is UGREEN NASync DXP2800 (AMD64). The package opens the upstream Music Assistant interface, mounts a NAS music folder read-only and keeps server data in a separate folder selected during installation.

## Installation

Install the **Docker** application from App Center. In UGOS File Manager, create a private folder for Music Assistant data and identify the shared folder containing your music. Use separate, non-nested folders. Leave TCP ports 8095 (web/API) and 8097 (streaming) available.

Open [GitHub Releases](https://github.com/maxkonoplin/music-assistant-ugos/releases) for published packages and checksums. In **App Center → Manual installation**, select the AMD64 NASync UPK. On the install form, select your private **Music Assistant data** folder and your **Local music folder**. Open **Music Assistant** from the desktop, create its admin account, and add **Filesystem (local disk)** with path `/media`. The direct LAN address is `http://NAS-IP:8095`.

UGREEN documents manual installation of developer UPKs on authorized devices. A GitHub download does not confer that authorization. General distribution through App Center requires UGREEN review, and the ability to install a reviewed package downloaded from GitHub on an unauthorised NAS is unconfirmed. See [device authorization and the DXP2800 checklist](docs/nas-testing.md).

## Community App Store

1. In the [UGOS Pro Community App Store](https://club.ugnas.com/forum.php?mod=viewthread&tid=6529), open **Settings** and add an application source.
2. Use the [public Music Assistant catalog URL](https://raw.githubusercontent.com/maxkonoplin/music-assistant-ugos/main/apps.json) as the source address, then refresh the store.
3. Open **Music Assistant** on an AMD64 NAS. At installation, select a private **Music Assistant data** folder and a separate **Local music folder**. The store uses the four-part UPK version to offer updates after a new package is published.

The catalog's first download becomes available when the first UPK is published. Installations still follow the NAS authorization requirements.

## Music and players

- **Local files.** Add one Filesystem source per media type. Local and streaming tracks can be linked by the original server. It selects the highest-quality version, preferring a local copy when quality is equal. [Filesystem sources](https://www.music-assistant.io/music-providers/local-files/) · [Stream selection](https://www.music-assistant.io/faq/tech-info/)
- **Yandex Music.** Add the built-in source and sign in with a device code. Browse **My Wave** and sync **Liked Tracks**. See [provider installation and updates](docs/yandex-music.md).
- **iPhone.** Open the LAN URL in Safari and enable the Sendspin web player. Select **This Device** to play on the iPhone. [iPhone playback](https://www.music-assistant.io/faq/stream-to/#my-iphone)
- **Home Assistant and AI clients.** Add the official Music Assistant integration in Home Assistant. For MCP clients, enable the upstream FastMCP Server plugin and follow its authentication setup. [Home Assistant](https://www.music-assistant.io/integration/) · [FastMCP](https://www.music-assistant.io/plugins/fastmcp-server/)

The compatibility build uses FFmpeg from Debian and the public Music Assistant release source. Integrations that require Music Assistant's shared service credentials or bundled Widevine device files can differ from the official image. [Compatibility and distribution](docs/distribution.md)

## Updates and recovery

Install a newer UPK through App Center using the same data path. The container makes a cold backup before the new Music Assistant process can migrate the database. Keep a second copy and the previous UPK for recovery. [Update, rollback and uninstall](docs/updates.md)

## Maintainers

[GitHub Actions](.github/workflows/upk.yml) checks stable upstream releases every six hours. It builds and tests the latest unprocessed release and publishes an eligible UPK, checksums and build information after the distribution policy permits it. Stable builds that pass the tests but cannot be published are still recorded. No per-release input is needed for releases that use the supported upstream build layout. [Build and release policy](docs/distribution.md)
