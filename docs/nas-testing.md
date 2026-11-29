# Developer authorization and device acceptance

## Developer authorization

1. Prepare a DXP2800 running up-to-date UGOS Pro. This package declares UGOS Pro 1.16.0.0000 and Docker application 1.7.0.0000 as its minimum versions. Record both actual versions for the acceptance report.
2. Sign in to the [UGREEN Developer Center](https://developer.ugnas.com/en/) and open **Device Signature Application**. Submit the administrator name, device serial number and MAC address of built-in network adapter 1 from **Control Panel → About** directly to UGREEN.
3. Download the approved file, name it `ugdev.sig` and upload it to the root of that administrator's **Personal Folder**. Choose **App Center → Settings → App Development Settings → Authorize**.
4. Use **App Center → Manual installation** for the AMD64 NASync UPK. [UGREEN preparation guide](https://developer.ugnas.com/en/doc/backend/quick-start/prepare) · [UGREEN test guide](https://developer.ugnas.com/en/doc/backend/quick-start/testing)

Keep the authorization file and device details private. For normal customers, UGREEN documents App Center delivery after official review. Verify any claim about GitHub downloads without developer authorization on a second, ordinary NAS before advertising it.

## DXP2800 acceptance checklist

| Check | Expected result |
| --- | --- |
| Manual install and dependencies | An authorized AMD64 NAS accepts the UPK. App Center identifies the Docker dependency and rejects unsupported firmware. Music Assistant appears under Entertainment. |
| Launch and status | The desktop icon opens the original interface on TCP 8095. Start and Stop work from App Center. Check status when healthy, stopped, and when another app occupies 8095 or 8097. Inspect Docker logs for a conflict or start failure. |
| Music | A known FLAC album under the selected folder indexes and plays. Repeat with MP3. Browse Yandex Music, play My Wave and verify that liked tracks reach the library. |
| Clients | Play a track on the iPhone Sendspin web player. Verify discovery for a LAN player, Home Assistant integration and an authenticated MCP request if enabled. |
| Reboot | Restart the NAS while Music Assistant is running. App Center and the web UI show a running service after boot. |
| Update and rollback | Add a provider, favourite and playlist. Update from an older UPK and confirm settings, provider session, library and playlist persist. Check that a backup exists. Restore the compatible backup with the previous UPK and repeat the playback check. |
| Removal | Stop and uninstall the UPK. Confirm the music folder and its files are intact. |
| Community App Store | Add the public catalog URL in Settings and refresh. Verify the icon, AMD64 entry, both directory prompts and update detection from the full UPK version. |
| General distribution | With a UGREEN-reviewed package and a separate NAS without `ugdev.sig`, test the App Center listing and ask UGREEN whether that exact approved file also supports manual installation. |

Automated checks use a Linux Docker environment. They cover the image, packaging and container behavior. App Center rendering, device signing, discovery, account-backed playback and NAS reboot require hardware.
