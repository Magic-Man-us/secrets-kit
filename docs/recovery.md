# Recovering a Secrets Kit store

## Before a change

Use **one writer at a time** across the CLI, Python applications and other pass clients. Pause automated writers before taking a backup, importing entries or restoring a store. Keep them paused through verification.

Back up the entire encrypted store, including hidden `.gpg-id` recipient files in the root and subdirectories. The CLI uses `~/.password-store`. Applications using a custom `PassBackend` root need a backup of that directory.

Keep the corresponding GPG private keys and their unlock information protected separately from the store. Different subdirectories may use different recipients. Ensure you can recover a matching private key for every group of entries. A new key with the same name cannot decrypt old entries.

## Resume an interrupted import

Secrets Kit validates the input before starting writes, then saves entries individually. There is no batch rollback. The original input remains in plaintext, so protect it throughout recovery.

1. Preserve the original input and a snapshot of the current store. Check the failure report. **Completed** writes returned successfully, the **uncertain** write may have taken effect and **pending** writes were never attempted. Skipped entries are outside these counts.
2. Compare the affected entries with the intended source in a trusted environment. Use a check that reports only a match or mismatch. If the process stopped without a report, check every intended write.
3. Preview the same file with the original prefix and format. For example, run `secret import .env --prefix service --dry-run`. A preview checks names and planned actions. A skipped entry may still hold an older value.
4. Retry missing entries with the default skip behavior. For replacements, prepare a protected input containing only the entries that still need changing. Preview it with `--overwrite --dry-run` before removing `--dry-run`.
5. Verify the affected application can use the expected credentials before resuming writers.

The CLI reports counts on partial failure. Include `--show-names` on the original import if the terminal can safely display entry names. Python callers can inspect `completed`, `uncertain` and `pending` on `PartialImportError`.

## Rehearse a restore

Restore a copy to an isolated, trusted Linux account with a separate GPG keyring. Keep the live store intact. Restore the matching keys, confirm recipient fingerprints and restrict access to the restored files. Skip `secret init` for a restored store.

Verify that the expected names appear and that a trusted application can decrypt a representative entry for each recipient group without printing values. Listing names alone cannot confirm key recovery. Check for rotations since the backup before switching applications to the restored store.

If no matching private key can be recovered, request replacement credentials from each provider. Restoring a backup cannot reactivate a revoked credential. Deleting a local entry leaves provider access and existing backups unchanged.
