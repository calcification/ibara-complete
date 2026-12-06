
## Update 29,427: the Stage 6 boss's parts (format 50)

The split at 29,427 was in the effect pool: the PS2 made 765 draws, the arcade 486. The effect dumps of both
machines (`pool_state.py`, the age byte at +0x30) show the same new effects except 54 burst effects (slots 374..443)
and three type-4 explosions at (242, 500) that only the PS2 made. Four enemies died in that update on both machines:
the boss core (slot 30) and its parts 38..41; parts 39..41 are types 0x14..0x16. The death routine 0x0016DB00
(arcade 0x0C092A70, a 38-case switch on +8) explodes types 0x13..0x16 at enemy 0's position, size 4. The arcade's
case 0x0C092DD0 takes the enemy index from r6, which nothing in it sets; from the kind dispatch (0x0C0A0836) r6 holds
the handler's own address, so it reads its position from 0x8298A424 and the screen test of 0x0C0AB240 drops it.
Format 50: with GAME LOGIC ARCADE the jal at 0x0016DE64 is a nop. A MAME run logging r6 at that case over all of run 1
(`r6.lua`, a read tap on its literal 0x0C092EA8) checks that no arcade call there passes the screen test.
