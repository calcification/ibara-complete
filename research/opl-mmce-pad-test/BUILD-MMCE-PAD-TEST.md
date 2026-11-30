# OPL MMCE controller input test

The source in this archive starts at [OPL MMCE beta 2](https://github.com/ps2-mmce/Open-PS2-Loader/releases/tag/OPL-MMCE-beta-2), commit `bb415d223d5bba9b9f8d9d6b41ba8ef2b88b5927`. It includes the applied toolchain compatibility patch and MMCE pacing patch. `lng_src` is Open-PS2-Loader-lang commit `b23b743d9f8c65e7a305db945f442e5755019221`. `modules/network/lwNBD` is commit `9777a10f840679ef89b1ec6a588e2d93803d7c37`.

Use the Linux AMD64 PS2Homebrew toolchain image `ghcr.io/ps2homebrew/ps2homebrew@sha256:48c1cbf875830c1006a30ed70c1ed2ce17ec492a43bc142e94aaaec7917a2dec`. From the extracted source directory, run this inside the image with the PS2DEV, PS2SDK, and GSKIT variables provided by the image.

```sh
make -j4 -o download_lng -o download_lwNBD NOT_PACKED=1 \
  IOP_CC="mipsel-none-elf-gcc -std=gnu17 -Wno-error=incompatible-pointer-types -Wno-error=int-conversion" \
  EE_CC="mips64r5900el-ps2-elf-gcc -std=gnu17 -Wno-error=incompatible-pointer-types -Wno-error=int-conversion" \
  LOCALVERSION=mmce-pad-test
```

The result is `opl.elf`. For the control build, use another fresh extraction and run `git apply -R opl-mmce-pad-window.patch` before building. The original build used a git checkout, so the version string can differ when building from the archive. Both distributed variants use the same toolchain, SDK compatibility changes, and bundled dependencies.

The pacing variant caps MMCE file reads at four 2048-byte sectors per transaction and sleeps for 2 ms after each transaction. The MMCE driver releases SIO2 before the sleep. The OPL file I/O semaphore still serializes each logical read. The test also checks the actual result of the third read attempt so a successful retry can complete the request.

The build packages contain OPL software only. See upstream license files for redistribution terms.
