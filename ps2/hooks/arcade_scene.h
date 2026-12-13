/* The stage a scene byte (0x00338E9C, arcade 0x0C392B08) plays, as the scene of its first loop: 2..7 for Stages 1-6,
 * 0 for anything else. The scene goes up by one at each stage (the arcade's script op 0x0C061550), so Arcade
 * EXTENDED's second loop (GAME START 2, the playlist that plays the loop twice) runs scenes 8..13 with the same stage
 * scripts; a NORMAL or HARDER game's scene 8 is its ending. The hooks that keep the arcade's rules, timing and loads
 * to Stages 1-6 take the second loop's stages as these (run 12: the arcade rules switched off at scene 8, and the
 * Stage 6 boss's side parts, still above the screen, stopped where the arcade's went on). Format 1020. */
#ifndef ARCADE_SCENE_H
#define ARCADE_SCENE_H
#define ARCADE_SCENE_DIFFICULTY 0x00338F0Cu /* $gp-28132 (u8): GAME START 0 NORMAL, 1 HARDER, 2 EXTENDED */
static inline unsigned arcade_stage_scene(unsigned scene)
{
	if (scene >= 2u && scene <= 7u)
		return scene;
	if (scene >= 8u && scene <= 13u && *(volatile unsigned char *)ARCADE_SCENE_DIFFICULTY == 2u)
		return scene - 6u;
	return 0;
}
#endif
