#!/usr/bin/env bash
set -euo pipefail

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
output="$(realpath -m -- "${1:?Pass an output directory}")"
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
mkdir -p "$output"

checkout() {
    local url="$1" revision="$2" path="$3"
    git init -q "$path"
    git -C "$path" fetch -q --depth 1 "$url" "$revision"
    git -C "$path" checkout -q --detach FETCH_HEAD
}

source="$scratch/OPL-MMCE-PAD-TEST-source"
checkout https://github.com/ps2-mmce/Open-PS2-Loader.git bb415d223d5bba9b9f8d9d6b41ba8ef2b88b5927 "$source"
checkout https://github.com/ps2homebrew/Open-PS2-Loader-lang.git b23b743d9f8c65e7a305db945f442e5755019221 "$source/lng_src"
checkout https://github.com/bignaux/lwNBD.git 9777a10f840679ef89b1ec6a588e2d93803d7c37 "$source/modules/network/lwNBD"

git -C "$source" apply "$here/opl-current-sdk.patch"
git -C "$source" apply "$here/opl-mmce-pad-window.patch"
cp "$here"/opl-current-sdk.patch "$here"/opl-mmce-pad-window.patch "$here"/BUILD-MMCE-PAD-TEST.md "$source"
tar --exclude=.git -C "$scratch" -czf "$output/OPL-MMCE-PAD-TEST-source.tar.gz" OPL-MMCE-PAD-TEST-source

build() {
    make -C "$source" -j4 -o download_lng -o download_lwNBD NOT_PACKED=1 \
        IOP_CC="mipsel-none-elf-gcc -std=gnu17 -Wno-error=incompatible-pointer-types -Wno-error=int-conversion" \
        EE_CC="mips64r5900el-ps2-elf-gcc -std=gnu17 -Wno-error=incompatible-pointer-types -Wno-error=int-conversion" \
        LOCALVERSION=mmce-pad-test
    cp "$source/opl.elf" "$output/$1"
}

build OPL-MMCE-PAD-TEST.ELF
git -C "$source" apply -R "$here/opl-mmce-pad-window.patch"
build OPL-MMCE-CONTROL.ELF
if cmp -s "$output/OPL-MMCE-CONTROL.ELF" "$output/OPL-MMCE-PAD-TEST.ELF"; then
    echo "The control and test ELFs are identical" >&2
    exit 1
fi
(cd "$output" && sha256sum OPL-MMCE-CONTROL.ELF OPL-MMCE-PAD-TEST.ELF OPL-MMCE-PAD-TEST-source.tar.gz > SHA256SUMS.txt)
