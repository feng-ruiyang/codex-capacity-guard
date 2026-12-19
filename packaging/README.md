# Packaging Quota Steer

The public [apt branch](https://github.com/feng-ruiyang/codex-capacity-guard/tree/apt) contains a flat Debian archive. It is independent from the Debian and Ubuntu distribution repositories. The source definition embeds the public key, which is scoped to this archive. Keep the private key off GitHub and off CI.

| Item | Value |
| --- | --- |
| Archive signing key | `19F3 96E9 46B2 44D0 E44B 3C8E D892 0E64 8EC0 797A` |
| Key expiration | 2029-12-18 UTC |
| Source definition SHA-256 | `2a992302f0111b9fad7bf41ff6fa86cddf4d3dafeb41e73f9cc4d09b584c18c9` |
| Package | `quota-steer`, architecture `all`, Python 3.9+ |
| Release verification | [Ubuntu installation tests](https://github.com/feng-ruiyang/codex-capacity-guard/actions/runs/50451423539) |

## Verify a release

Download `quota-steer.asc`, `SHA256SUMS`, `SHA256SUMS.asc`, `quota-steer.sources`, the zip and the .deb from the same release. Compare the full public fingerprint with the value above before trusting a downloaded key.

~~~bash
gpg --show-keys --fingerprint quota-steer.asc
gpg --dearmor -o quota-steer.gpg quota-steer.asc
gpgv --keyring "$PWD/quota-steer.gpg" SHA256SUMS.asc SHA256SUMS
sha256sum -c SHA256SUMS
~~~

## Build locally

Run these from the source repository root. The build uses the Python standard library and an explicit file list. The package places a CLI under `/usr/bin` and plugin files under `/usr/share/quota-steer`. There are no maintainer scripts or automatic changes to individual Codex profiles. Package versions follow `quota-steer/VERSION`. The plugin manifest tracks the bundled hook code separately, so CLI-only updates do not require a hook change.

~~~bash
python3 -IB -m unittest discover -s quota-steer/tests -v
python3 -IB packaging/build.py ../release-assets
dpkg-deb --info ../release-assets/*.deb
~~~

## Maintainer release procedure

1. Bump the CLI version and update documentation. Bump the plugin version separately if the plugin contents changed. Check the public source definition and the version-specific download links.
2. Prepare a clean clone of the existing `apt` branch in `../apt-publish`. Preserve existing versioned packages and by-hash objects so cached clients can still fetch them.
3. With `GNUPGHOME` pointing to the local signing directory, run `python3 -IB packaging/sign.py ../apt-publish ../release-assets`. Run `bash packaging/check.sh ../apt-publish ../release-assets` and compare `quota-steer.sources` with the pinned copy in this directory.
4. Publish only the public archive files to the apt branch. Verify the hosted Ubuntu installation job on the matching source revision, then publish the tagged GitHub release with the six generated assets. Never replace an existing versioned package with different contents.
5. Before the archive key expires, rotate or extend it, publish the updated public key and source checksum, and notify users to refresh the source definition. If the key is lost or compromised, stop signing and distribute a replacement trust anchor through a separately verified channel.
