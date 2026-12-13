# omamobile-rango-dev-keyring

The public key of the Rango (Pixel 10 Pro Fold) development builds, in
pacman's keyring format. Installing it runs `pacman-key --populate
rango-dev`, which imports the key and marks it trusted
(`rango-dev-trusted`), the same way `omamobile-keyring` does for
Omamobile's own keys.

| Key | Fingerprint | Where its secret lives |
| --- | --- | --- |
| Rango development key (2026-12-05), ed25519, signs and certifies, no expiry | `3D72192FA0C2F8D1827C0170C1496722ADE4AB29` | the Rango build host only; never in a repository |

It signs the packages of the Rango bring-up and the database of the
development image's local repository, `[omamobile]` at
`file:///var/lib/omamobile/repo` (`SigLevel = Required`). pacman's trust
is per key, not per repository: with this package installed pacman
accepts whatever this key signs, so the key signs nothing else.

It is a development trust, separate from the release keys in
`omamobile-keyring`: `omamobile-device-rango` does not
depend on this package, and only the Rango development image installs it.

`pacman-key --populate` imports the key, signs it locally with pacman's
master key (full validity) and sets the owner trust from
`rango-dev-trusted` (`4`, marginal, as in `omamobile-trusted`).

Removing the package deletes the key from pacman's keyring again; if that
fails, or pacman's keyring cannot be read, the removal prints an error and
the commands to check and delete it by hand. To
retire the key while the package stays installed, put its fingerprint as
a bare line into `rango-dev-revoked` and publish a new version.
