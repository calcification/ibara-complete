/* Replaces CDVDACCS .text+0x9a8. The patcher relocates the absolute calls
   and both halves of the original references to module data. */
.set noreorder
.set noat
.set mips1
.text
.globl paced_read
paced_read:
    addiu $sp,$sp,-48
    sw    $ra,36($sp)
    sw    $s5,40($sp)
    sw    $s4,32($sp)
    sw    $s3,28($sp)
    sw    $s2,24($sp)
    sw    $s1,20($sp)
    sw    $s0,16($sp)
    addu  $s1,$a0,$zero
    addiu $s0,$a2,2047
    srl   $s0,$s0,11
    addu  $s0,$s0,$a1
    addiu $s3,$a3,2047
    srl   $s3,$s3,11
    jal   0x118                   /* CpuSuspendIntr */
     addiu $a0,$sp,44
    lui   $at,0
    lw    $s2,0x3174($at)         /* Read mode pointer. */
    lw    $a0,44($sp)
    jal   0x120                   /* CpuResumeIntr */
     nop
    jal   0x180                   /* FlushDcache */
     sltiu $s5,$s3,41              /* Leave short reads, including BGM, alone. */
    bnez  $s5,issue_whole
     nop
next_chunk:
    sltiu $t0,$s3,9
    beqz  $t0,issue_read
     addiu $s4,$zero,8
issue_whole:
    addu  $s4,$s3,$zero
issue_read:
    addu  $a0,$s0,$zero
    addu  $a1,$s4,$zero
    addu  $a2,$s1,$zero
    jal   0x31c                   /* sceCdRead */
     addu $a3,$s2,$zero
    addiu $t0,$zero,1
    bne   $v0,$t0,busy
     nop
    jal   0x334                   /* sceCdSync */
     addu $a0,$zero,$zero
    bnez  $v0,report_error
     addiu $t0,$zero,2
    jal   0x48c                   /* Normalize sceCdGetError. */
     nop
    andi  $v0,$v0,0xff
    addiu $t0,$zero,1
    bne   $v0,$t0,signal_error
     addiu $t0,$zero,3
    bnez  $s5,success
     subu $s3,$s3,$s4
    jal   0x23c                   /* DelayThread */
     addiu $a0,$zero,2000
    addu  $s0,$s0,$s4
    sll   $t0,$s4,11
    bnez  $s3,next_chunk
     addu $s1,$s1,$t0
success:
    b     done
     addu $s0,$zero,$zero
busy:
    jal   0x23c                   /* Retail delay on rejected read. */
     addiu $a0,$zero,10000
    addiu $t0,$zero,1
report_error:
    addu  $s0,$t0,$zero
    jal   0x634                   /* Retail flag handling for sync/busy. */
     addiu $a0,$zero,8
    addu  $t0,$s0,$zero
signal_error:
    addu  $s0,$t0,$zero
    lui   $at,0
    lw    $a0,0x3134($at)
    jal   0x280                   /* SignalSema */
     nop
done:
    addu  $v0,$s0,$zero
    lw    $ra,36($sp)
    lw    $s5,40($sp)
    lw    $s4,32($sp)
    lw    $s3,28($sp)
    lw    $s2,24($sp)
    lw    $s1,20($sp)
    lw    $s0,16($sp)
    jr    $ra
     addiu $sp,$sp,48
