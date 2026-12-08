/* The executable's entry point when the hook image has a low-RAM part (scripts/build_ee_hooks.py OVL_*,
 * research/noir/README.md "Code space").
 *
 * The baked block at 0x01F00000 is 124 KB. Code linked to run at 0x000C0000-0x000FFFFF (the first PNACH builds' cave:
 * no game code addresses it, and the game's stack at 0x00081FC0 grows down away from it) cannot be a load segment
 * there: a PT_LOAD at 0x000C0000 kills PCSX2 v1.7.4000 during LoadExecPS2 (the kernel's loader works in that area while
 * it loads). So the executable carries it as a segment at __ovl_load (free at boot), and this routine, the ELF's entry
 * point, copies it down before the game's own entry runs, then writes back the data cache and invalidates the
 * instruction cache (FlushCache 0 and 2, syscall 100) and jumps to the game's entry 0x00100008 (bake_elf checks the
 * retail entry). The registers the kernel hands the game (a0-a3, ra; sp and gp are untouched) are kept in 128 bits, as
 * the hook stubs keep the game's registers (stub.S). */
	.set	noreorder
	.set	noat
	.text

#define RETAIL_ENTRY 0x00100008

	.globl	kuro_boot
	.type	kuro_boot, @function
	.align	4
kuro_boot:
	la	$t0, boot_save
	sq	$a0, 0x00($t0)
	sq	$a1, 0x10($t0)
	sq	$a2, 0x20($t0)
	sq	$a3, 0x30($t0)
	sq	$ra, 0x40($t0)
	la	$t0, __ovl_start	/* destination (the run address) */
	la	$t1, __ovl_end
	la	$t2, __ovl_load		/* source (where the executable loaded it) */
1:	beq	$t0, $t1, 2f
	nop
	lw	$t3, 0($t2)
	addiu	$t2, $t2, 4
	sw	$t3, 0($t0)
	b	1b
	addiu	$t0, $t0, 4
2:	li	$a0, 0			/* FlushCache(0): write back the data cache */
	li	$v1, 100
	syscall
	nop
	li	$a0, 2			/* FlushCache(2): invalidate the instruction cache */
	li	$v1, 100
	syscall
	nop
	la	$t0, boot_save
	lq	$a0, 0x00($t0)
	lq	$a1, 0x10($t0)
	lq	$a2, 0x20($t0)
	lq	$a3, 0x30($t0)
	lq	$ra, 0x40($t0)
	li	$t9, RETAIL_ENTRY
	jr	$t9
	nop
	.size	kuro_boot, . - kuro_boot

	.data
	.align	4
boot_save:
	.space	0x50
