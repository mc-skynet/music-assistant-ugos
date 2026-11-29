# Third-party notices

This is an independent Music Assistant package for UGOS Pro. The app icon belongs to this project. Music Assistant and UGREEN names identify the upstream project and platform.

- Music Assistant Server is distributed under Apache License 2.0. The compatibility build uses the exact revision reported in `build-info.json`. It accompanies the build with that revision's license, notices and Docker recipe. [Server source, license and notices](https://github.com/music-assistant/server)
- The Music Assistant frontend is a dependency pinned by the server source. [Frontend source and license](https://github.com/music-assistant/frontend)
- The build uses Debian's Trixie FFmpeg packages and their matching libraries for PyAV. `components.json` records installed Debian binary and source versions and links to the exact source snapshots. [Debian FFmpeg source](https://packages.debian.org/source/trixie/ffmpeg) · [Debian snapshot archive](https://snapshot.debian.org/)
- The upstream recipe uses AirPlay CLI, shairport-sync, Snapcast and go-librespot. Their exact versions are in the generated recipe and installed package inventory. [AirPlay CLI](https://github.com/music-assistant/airplay-cli) · [shairport-sync](https://github.com/mikebrady/shairport-sync) · [Snapcast](https://github.com/badaix/snapcast) · [go-librespot](https://github.com/devgianlu/go-librespot)
- The build records installed Python distributions, versions and available license metadata in `components.json`. The upstream source and referenced dependency sources carry their own license terms.
- The UGREEN SDK is downloaded only for packaging. It is not shipped in the UPK. `upk-tool` and Noust were consulted as references. The package is generated and signed with UGREEN's official CLI. [UGREEN SDK](https://developer.ugnas.com/doc/tools/ugcli.html) · [upk-tool](https://github.com/fuho/upk-tool) · [Noust](https://noust.dev/docs/guides/fleet/ugreen/)

Streaming services have their own authorizations, account requirements and terms. This package supplies no third-party device files or service keys in its compatibility build.
