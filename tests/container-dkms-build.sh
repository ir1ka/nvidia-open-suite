#!/bin/bash
# Disposable container: install the distribution's newest kernel headers, then
# build and install the real DKMS package. No module load, no hardware access.
# The firmware package is a disposable exact-version fixture; compilation does
# not use it. APT/dpkg, dh_dkms, DKMS and the kernel build are real.
set -euo pipefail
: "${DEB_PATH:?}"; : "${OUT:=/out}"; : "${DRIVER:?}"
DISTRO=${DISTRO:-debian}
case "$DISTRO" in
 debian) HEADERS_PACKAGE=${HEADERS_PACKAGE:-linux-headers-amd64}; FIRMWARE=firmware-nvidia-gsp; FIRMWARE_VERSION=$DRIVER-1;;
 ubuntu) HEADERS_PACKAGE=${HEADERS_PACKAGE:-linux-headers-generic-hwe-24.04}; FIRMWARE=nvidia-firmware; FIRMWARE_VERSION=$DRIVER-1ubuntu1;;
 *) echo "Unsupported DISTRO=$DISTRO" >&2; exit 2;;
esac
export DEBIAN_FRONTEND=noninteractive
mkdir -p "$OUT"
trap 'cp /var/lib/dkms/nvidia-open-suite/*/build/make.log "$OUT/make.log" 2>/dev/null || true' EXIT
apt-get update > "$OUT/apt-update.log" 2>&1
apt-get install -y --no-install-recommends "$HEADERS_PACKAGE" > "$OUT/headers-install.log" 2>&1
KVER=$(ls -d /lib/modules/*/build 2>/dev/null | sed 's|/lib/modules/||;s|/build$||' | sort -V | tail -1)
[ -n "$KVER" ] || { echo 'No kernel headers installed' >&2; exit 1; }
[ -e "/lib/modules/$KVER/build/include" ] || { echo "Headers incomplete for $KVER" >&2; exit 1; }
echo "Kernel headers: $KVER" | tee "$OUT/headers.txt"
d=/work/firmware; mkdir -p "$d/DEBIAN"
printf 'Package: %s\nVersion: %s\nArchitecture: amd64\nMaintainer: Test <root@localhost>\nDescription: DKMS build fixture\n' "$FIRMWARE" "$FIRMWARE_VERSION" > "$d/DEBIAN/control"
dpkg-deb --build "$d" /work/firmware.deb >/dev/null
dpkg -i /work/firmware.deb > "$OUT/firmware-install.log" 2>&1
apt-get install -y "$DEB_PATH" > "$OUT/dkms-install.log" 2>&1
[ "$(dpkg-query -W -f='${Status}' nvidia-open-suite-dkms)" = 'install ok installed' ]
SUITE_VERSION=$(sed -n 's/^PACKAGE_VERSION="\(.*\)"/\1/p' /usr/src/nvidia-open-suite-*/dkms.conf | head -1)
[ -n "$SUITE_VERSION" ]
dkms status -m nvidia-open-suite -v "$SUITE_VERSION" -k "$KVER" | tee "$OUT/dkms-status.log"
grep -q ': installed' "$OUT/dkms-status.log"
INSTALLED_DIR=/lib/modules/$KVER/updates/dkms
ls -l "$INSTALLED_DIR" > "$OUT/installed-modules.txt" 2>&1
find /var/lib/dkms/nvidia-open-suite/"$SUITE_VERSION" -name '*.ko*' -print > "$OUT/build-artifacts.txt" 2>&1 || true
for m in nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem; do
 f=$(ls "$INSTALLED_DIR/$m.ko"* 2>/dev/null | head -1)
 [ -n "$f" ] || { echo "Missing installed $m.ko" >&2; cat "$OUT/installed-modules.txt" >&2; exit 1; }
done
INSTALLED=$(ls "$INSTALLED_DIR"/nvidia*.ko* | wc -l)
[ "$INSTALLED" -eq 5 ] || { echo "Expected five installed modules, found $INSTALLED" >&2; cat "$OUT/installed-modules.txt" >&2; exit 1; }
modinfo -F version "$(ls "$INSTALLED_DIR"/nvidia.ko* | head -1)" | tee "$OUT/modinfo-version.txt"
grep -q "^$DRIVER" "$OUT/modinfo-version.txt"
modinfo -F full_bar1_p2p "$(ls "$INSTALLED_DIR"/nvidia.ko* | head -1)" | tee "$OUT/modinfo-marker.txt"
grep -q . "$OUT/modinfo-marker.txt"
printf 'PASS: real DKMS build and install for NVIDIA %s on %s headers %s; five modules built and installed\n' "$DRIVER" "$DISTRO" "$KVER" > "$OUT/result.txt"
