# Test MemCard PRO2 input with an Ibara ISO patch

This experiment runs on a regular MMCE-capable OPL build, with the ISO on the MemCard PRO2. It follows an original PS2 report of delayed and held directions early in Stage 1 over MMCE. Mode 1 helped slightly. Loading through Ethernet cleared the symptom.

Download just [apply_mmce_read_test.py](../../patcher/apply_mmce_read_test.py), put it next to your ISO, and open Terminal in that folder. Build a second ISO using Python 3.10 or later. Start with the same Ibara Complete ISO you played through the PRO2, or use the clean Japanese retail ISO to test retail Arcade.

```sh
python3 apply_mmce_read_test.py "Ibara KURO.iso" --output "Ibara KURO-MMCE-Test.iso"
```

The input is opened read-only. The output is a full-size ISO, 3,932,848,128 bytes. The script also works on macOS and requires only Python's standard library.

## Test on PS2

1. With your normal MMCE-capable OPL, select the existing ISO from the PRO2. Leave OPL Mode 1 and Arcade Slowdown off, and keep your usual controller.
2. Start Arcade Normal and alternate short direction taps, then hold and release a direction during the first 30 seconds of Stage 1. Note when the ship lags or keeps moving and how long the opening takes to load.
3. Reboot and repeat with the test ISO, using the same OPL and per-game settings. Check movement, audio, and whether any sprites appear late. If this helps, repeat in Noir.

Use one copy at a time if OPL groups the two files by game ID. The PCSX2 results only establish that the new read pattern reaches the disc interface and the game reaches playable stages. The PRO2 test will show whether this changes real controller behavior.

## What the patch does

The stock K74 Arcade trace continues to issue 64-sector texture commands during the opening of Stage 1. In one run, there were 79 such read commands below stage tick 2101 after gameplay started at tick 944. The last sampled 64-sector command was near tick 1971. Meanwhile the soundtrack continued issuing 40-sector commands. These smaller music reads continue past the period where the user noticed the lag.

The patcher replaces the 316-byte routine at `.text+0x9A8` in `IOP/CDVDACCS.IRX`. Requests larger than 40 sectors are served in up to eight-sector commands. The routine waits for each command to finish, checks its result, and calls `DelayThread(2000)` before advancing to the next one. Requests of 40 sectors or fewer keep their original command size and receive no extra delay. The module keeps the original caller-facing read completion, buffer size, asset offsets, and IOP error reporting. The extra CD commands can increase load time and may change how quickly a stage's prefetched assets arrive.

- Retail IRX file starts at LBA 1,800,286, and the routine starts at ISO byte `0xDBC2FA48` (IRX offset `0xA48`). Its first two original opcodes are `27bdffd0 afbf0024`; the replacement retains those and adds `afb50028` at the third slot (original `afb40020`).
- The patch requires SHA-256 `541b8f40e21cbd372714f31d868cb5c0ee295f378bda6ca2ddbcb86fafa18d33` for the input IRX. It replaces the routine and the corresponding 14 ELF relocation entries. The output IRX SHA-256 is `bde259520058d787bb03e214a65bc3309698f821d805638c4ffa0974e91e45af`.
- `cdvd_paced.s` is the MIPS I source. `mipsel-none-elf-as -o paced.o cdvd_paced.s` followed by `mipsel-none-elf-objcopy -O binary -j .text paced.o paced.bin` yields the 316 bytes represented by `PACED_WORDS` in the patcher.
- See [Phase 18](../phase18/README.md) for the earlier bank-size experiments. This patch preserves bank capacity and changes how each bank is filled.

## Emulator verification

PCSX2 2.8.2 with normal disc timing reached playable Stage 1 in Arcade and Noir from the K74 test ISO and in Arcade from the patched retail ISO. With K74 Arcade, the first sampled playable tick was 944 at baseline and 948 with the patch. The patched trace contained eight-sector reads at sequential LBAs and retained 40-sector music commands. There were zero 64-sector commands in the sampled gameplay window. A byte comparison against each input ISO confined every change to the routine and its relocation entries. Reapplying the patch to its own output was rejected by the IRX fingerprint check.
