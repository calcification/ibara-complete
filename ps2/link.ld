/* Injected hook image: everything contiguous from CAVE_BASE (passed with --defsym by build_ee_hooks.py).
 * .hookhdr first so debug headers sit at a predictable address (the cave base).
 * Objects named ovl_*.o (build_ee_hooks.py "overlay_sources") form .ovl instead, linked to run at OVL_BASE (low RAM):
 * the executable carries it at OVL_LOAD and boot_ovl.S copies it down at the entry point. Uninitialised data in them is
 * part of .ovl (copied as zeros). */
OUTPUT_ARCH(mips)
ENTRY(__cave_start)
SECTIONS
{
	. = CAVE_BASE;
	__cave_start = .;
	.hookhdr : { KEEP(*(.hookhdr)) }
	. = ALIGN(16);
	.text : { *(EXCLUDE_FILE(*ovl_*.o) .text EXCLUDE_FILE(*ovl_*.o) .text.*) }
	. = ALIGN(16);
	.rodata : { *(EXCLUDE_FILE(*ovl_*.o) .rodata EXCLUDE_FILE(*ovl_*.o) .rodata.* EXCLUDE_FILE(*ovl_*.o) .rodata1) }
	. = ALIGN(16);
	__data_start = .;
	.data : { *(EXCLUDE_FILE(*ovl_*.o) .data EXCLUDE_FILE(*ovl_*.o) .data.* EXCLUDE_FILE(*ovl_*.o) .sdata
		    EXCLUDE_FILE(*ovl_*.o) .sdata.*) }
	. = ALIGN(16);
	.bss : { *(EXCLUDE_FILE(*ovl_*.o) .bss EXCLUDE_FILE(*ovl_*.o) .bss.* EXCLUDE_FILE(*ovl_*.o) .sbss
		   EXCLUDE_FILE(*ovl_*.o) .sbss.* EXCLUDE_FILE(*ovl_*.o) COMMON) }
	. = ALIGN(16);
	__cave_end = .;
	.ovl OVL_BASE : {
		__ovl_start = .;
		*ovl_*.o(.text .text.*)
		. = ALIGN(16);
		*ovl_*.o(.rodata .rodata.* .rodata1)
		. = ALIGN(16);
		*ovl_*.o(.data .data.* .sdata .sdata.*)
		. = ALIGN(16);
		*ovl_*.o(.bss .bss.* .sbss .sbss.* COMMON)
		. = ALIGN(16);
		__ovl_end = .;
	}
	__ovl_load = OVL_LOAD;
	/DISCARD/ : { *(.comment) *(.note*) *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.gnu.attributes) *(.mdebug*) }
}
