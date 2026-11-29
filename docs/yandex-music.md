# Yandex Music

The [original contributor repository](https://github.com/trudenboy/ma-provider-yandex-music) documents that its provider now ships as part of Music Assistant. The upstream server's release source includes it at `music_assistant/providers/yandex_music`, so installation is done in the UI.

1. Open **Settings → Music Sources → Add a music source → Yandex Music**.
2. Select **Login with device code**, follow the link shown by Music Assistant and approve the request in your Yandex account. QR login is also available.
3. Choose the desired audio quality. FLAC streaming requires Yandex Music Plus. Test a known track and browse **My Wave**. Verify **Liked Tracks** and library sync after the first provider sync.
4. Update the UPK to update the bundled provider. Reopen the source settings after upgrading and check authentication and playback.

The contributor's repository lists its 2.x provider with a minimum of Music Assistant 2.7.0 and testing against 2.7.0b1. For current builds use the provider shipped with the exact upstream release tag. This avoids replacing files inside a running container. [Upstream configuration and known issues](https://www.music-assistant.io/music-providers/yandex-music/)
