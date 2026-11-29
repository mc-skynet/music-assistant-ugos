# Security

Use [GitHub private vulnerability reporting](https://github.com/maxkonoplin/music-assistant-ugos/security) for issues in the packaging, update workflow or backup handling. For upstream server issues, follow the [Music Assistant security policy](https://github.com/music-assistant/server/security).

Keep Music Assistant and its credentials on trusted systems. The package uses host networking for player discovery. It does not configure a router, public reverse proxy, or Music Assistant Remote Access. Restrict access to the data folder and backups. A backup includes Music Assistant sessions and configuration. Keep device authorization files private and verify the UPK checksum before installation.

When reporting, include the package version, UGOS and Docker versions, and steps to reproduce. Redact credentials, serial numbers, MAC addresses, IP addresses and other private data from logs.
