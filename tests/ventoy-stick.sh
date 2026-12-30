#!/usr/bin/env bash
# Make a virtual Ventoy stick (an MBR disk image, no root needed) with the test ISO on it, set up by the same
# tools/ventoy_json.py as the real one.   ventoy-stick.sh <unpacked ventoy-x.y.z folder> <iso> <out.img>
set -euo pipefail
cd "$(dirname "$0")/.."
V=$1; ISO=$2; OUT=$3
S=$(mktemp -d); trap 'rm -rf "$S"' EXIT
ln "$ISO" "$S/" 2>/dev/null || cp "$ISO" "$S/"
python3 tools/ventoy_json.py "$S/ventoy/ventoy.json" "/$(basename "$ISO")"
rm -f "$OUT" "$OUT.p1"
mke2fs -q -t ext4 -O ^metadata_csum_seed,^orphan_file -d "$S" "$OUT.p1" 1200M
P1=$((1200 * 2048)); P2=$((2048 + P1))                       # sectors
truncate -s $(((P2 + 65536 + 2048) * 512)) "$OUT"
printf 'label: dos\nstart=2048, size=%s, type=83, bootable\nstart=%s, size=65536, type=ef\n' $P1 $P2 | sfdisk -q "$OUT"
dd if="$V/boot/boot.img" of="$OUT" bs=1 count=440 conv=notrunc status=none
head -c 16 /dev/urandom | dd of="$OUT" bs=1 seek=384 conv=notrunc status=none       # Ventoy's disk id
dd if="$OUT.p1" of="$OUT" bs=1M seek=1 conv=notrunc,sparse status=none
xz -dc "$V/ventoy/ventoy.disk.img.xz" | dd of="$OUT" bs=1M seek=$((P2 / 2048)) conv=notrunc status=none
rm -f "$OUT.p1"
