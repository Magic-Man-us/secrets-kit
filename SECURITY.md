# Security policy

## Supported versions

Secrets Kit is in initial development. Security fixes target the latest source on the default branch. No maintenance branches or backports are currently offered.

## Report a concern privately

On GitHub, open **Security → Report a vulnerability** if the option is available. If it is unavailable, ask the maintainers for a private contact in a public issue. Keep the request general and share details only after establishing a private channel.

Include the version or commit, platform, affected operation and expected behavior. Use a minimal example with invented data. Never include credentials, private keys, password stores, environment files or unredacted logs.

If a real credential was exposed, revoke or rotate it at the provider. Removing the local entry does not invalidate existing copies.

## Scope

Secrets Kit assumes a trusted Linux account, storage backend and application. Read the [threat model](THREAT_MODEL.md) for the trust boundaries and [recovery guide](docs/recovery.md) for interrupted writes and backups.
