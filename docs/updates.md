# Updates, rollback and uninstall

## Update from App Center

1. Download the next UPK and compare its SHA-256 with the release checksum. Keep the previous UPK available.
2. Stop Music Assistant from App Center. In File Manager, copy or snapshot its private data folder. Give the copy a versioned name and keep it outside both the active data and music folders.
3. Choose **App Center → Manual installation** with the new UPK. Select the same paths if asked. Start the application if App Center leaves it stopped.
4. Verify the new server version in Music Assistant, check the library and providers, then play a known track. Look in the Docker application logs if the server fails to start.

The package locks the data directory and reserves the default web and stream ports before launching the server. On a package version change it compresses the existing data before the upstream process can open it. The archive is written to `UGOS Backups/before-upgrade-from-PACKAGE_VERSION.tar.gz` inside the data folder. A startup retry keeps the original archive. Cold backups include settings, databases, session data and hidden files. They contain credentials and consume space, so restrict access and remove old archives in File Manager after verifying newer backups.

## Rollback

1. Stop the failed package and verify the web URL is no longer reachable. Save its current data folder under a separate name in case it is needed for diagnosis.
2. Prepare an empty private folder. Restore an independent pre-update copy or extract the archive taken from the exact previous package into it, including hidden files. Keep the failed state and the recovery copy separate.
3. Install the previous UPK with the restored folder if App Center allows a downgrade. If it rejects the version or retains the new data location, uninstall the failed package first and then install the previous one with the restored folder. Keep the music path the same.
4. Start the application and verify the old server version, login, playlists and playback. Verify renewed authorization for any service that rotated credentials after the backup.

Restoring an older binary with a database already migrated by a newer version can fail. Match both sides of the rollback. This procedure uses the App Center and File Manager. The Docker app SDK has no documented host-side rollback hook.

## Uninstall

Stop and uninstall from App Center. The music folder is an external, read-only bind mount. Keep an independent copy of application data before uninstalling. To remove saved settings and credentials after uninstall, delete only the dedicated application data and backup folders.
