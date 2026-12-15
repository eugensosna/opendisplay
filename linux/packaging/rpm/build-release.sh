#!/usr/bin/env bash
# Builds the `opendisplay` RPM from this checkout with release.spec, on a
# Fedora host or container (as root, or with sudo for dnf). Used by
# .github/workflows/linux-release.yml; runs the same way locally:
#
#   podman run --rm -v "$PWD:/src:Z" -w /src fedora:45 \
#     linux/packaging/rpm/build-release.sh 1.34.0 /src/rpm-out
#
# $1  app version (`1.34.0`, or `1.34.0-dev.abc1234` off a release)
# $2  directory that receives the binary RPM and its .sha256
#
# The RPM lands as opendisplay-fc<NN>-<arch>.rpm: a fixed name per Fedora
# release and architecture, like the other release attachments.
set -euo pipefail

od_version="$1"
out="$(realpath -m "$2")"
# RPM forbids `-` in Version; `~` sorts a pre-release before the release.
rpm_version="${od_version//-/\~}"

root="$(cd "$(dirname "$0")/../../.." && pwd)"
spec="$root/linux/packaging/rpm/release.spec"
sudo=""
[ "$(id -u)" = 0 ] || sudo=sudo

$sudo dnf -y install --setopt=install_weak_deps=False \
  git rpm-build rpmdevtools 'dnf-command(builddep)'
$sudo dnf -y builddep --setopt=install_weak_deps=False "$spec"

top="$(mktemp -d)"
mkdir -p "$top/SOURCES"
# A container checkout belongs to another uid.
git config --global --add safe.directory "$root"
git -C "$root" archive --format=tar.gz --prefix="opendisplay-${rpm_version}/" \
  -o "$top/SOURCES/opendisplay-${rpm_version}.tar.gz" HEAD

rpmbuild -bb \
  --define "_topdir $top" \
  --define "od_version $od_version" \
  --define "od_rpm_version $rpm_version" \
  "$spec"

arch="$(rpm --eval '%{_arch}')"
fc="$(rpm --eval '%{?fedora}')"
[ -n "$fc" ] || { echo "not a Fedora build root" >&2; exit 1; }
built="$top/RPMS/$arch/opendisplay-${rpm_version}-1.fc${fc}.${arch}.rpm"
name="opendisplay-fc${fc}-${arch}.rpm"
mkdir -p "$out"
install -m644 "$built" "$out/$name"
(cd "$out" && sha256sum "$name" > "$name.sha256")

rpm -qpi "$out/$name"
rpm -qpl "$out/$name"
rpm -qpR "$out/$name"
cat "$out/$name.sha256"
