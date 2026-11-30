Experimental OPL build for controller lag at the start of Ibara Stage 1 on PS2 when loading the ISO from MemCard PRO2 over MMCE. Ethernet cleared the symptom on the same hardware. OPL Mode 1 helped only slightly.

Both ELFs use the same OPL MMCE beta 2 base and toolchain. The control uses stock MMCE read timing. The test limits MMCE reads to 8 KiB per transaction and waits 2 ms after each transaction so the controller driver has a chance to use SIO2. Longer load times are possible. Both loaders booted to the menu in PCSX2 2.8.2. PRO2 input timing still needs original hardware testing.

### Test on PS2

1. Copy both ELF files to a USB drive and run them separately from wLaunchELF. Keep your regular OPL installation and the ISO on the PRO2.
2. Boot the control ELF, select the PRO2 copy of Ibara, and leave Mode 1 off. Use your usual controller and leave Arcade's Slowdown option off.
3. Start Arcade Normal and tap alternating directions, then briefly hold and release a direction during the first 30 seconds of Stage 1. Note sticky or delayed movement and how long the stage takes to load.
4. Reboot the PS2 and repeat with the test ELF, using the same settings and controller. Report whether input improves and how the load times compare.

The source archive includes both build patches, build instructions, and dependency revisions. The Ibara ISO and patcher are unchanged.
