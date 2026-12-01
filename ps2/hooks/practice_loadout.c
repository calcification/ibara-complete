/* Extra rows in the shared Practice menu and loadout at the native start/restart boundary. */
#include "ibara_ps2.h"

#define PRACTICE 0x00338FA4u
#define ARRANGE  0x00338F44u
#define ATTRACT  0x00338E7Cu
#define PODS     0x0044C8A0u
#define POD_SIZE 0x30u
#define PLAYER_WEAPON 0x270u
#define PLAYER_WEAPON_STOCK 0x271u
#define PLAYER_WEAPONS_OWNED 0x278u
#define WEAPON_COUNT 7u

extern u32 kuro_on, prac_arrange;
extern const char noir_return_help[];

/* Index 0 preserves the starting stock from CONFIG or the selected Play Data slot. */
static u8 practice_bombs[3], practice_weapons[3];
static const char *const bomb_values[] = {"DEFAULT", "0", "1", "2", "3", "4"};
static const char *const arcade_weapon_values[] = {
	"DEFAULT", "NONE", "ROCKET", "BURNER", "GATLING", "HOMING", "NAPALM", "MG", "5-WAY"
};
static const char *const stock_values[] = {"ALL", "NONE"};
static const char bombs_label[] = "BOMB STOCK", weapons_label[] = "WEAPONS";
static const char bombs_help[] = "\x83\x7b\x83\x80\x82\xcc\x82\xa9\x82\xb8\x82\xf0"; /* ボムのかずを */
static const char weapons_help[] = "\x83\x45\x83\x46\x83\x7c\x83\x93\x82\xf0"; /* ウェポンを */
#define RETAIL_TEXT(addr) ((const char *)(addr))
#define SELECT_HELP RETAIL_TEXT(0x00301FD8u)

const char *practice_labels[7] = {
	RETAIL_TEXT(0x00301C58u), RETAIL_TEXT(0x00301C80u), RETAIL_TEXT(0x00301C90u),
	RETAIL_TEXT(0x00301CA0u), bombs_label, weapons_label, RETAIL_TEXT(0x00301C50u),
};
const char *practice_help[14] = {
	RETAIL_TEXT(0x00301FA0u), RETAIL_TEXT(0x00301D70u),
	RETAIL_TEXT(0x00301FC0u), SELECT_HELP,
	RETAIL_TEXT(0x00301FF0u), RETAIL_TEXT(0x00301E20u),
	RETAIL_TEXT(0x00302010u), RETAIL_TEXT(0x00302030u),
	bombs_help, SELECT_HELP, weapons_help, SELECT_HELP,
	RETAIL_TEXT(0x00301EF0u), RETAIL_TEXT(0x00301F10u),
};

void practice_layout(u32 noir)
{
	practice_labels[3] = noir ? bombs_label : RETAIL_TEXT(0x00301CA0u);
	practice_labels[4] = noir ? weapons_label : bombs_label;
	practice_labels[5] = noir ? RETAIL_TEXT(0x00301C50u) : weapons_label;
	practice_help[6] = noir ? bombs_help : RETAIL_TEXT(0x00302010u);
	practice_help[7] = noir ? SELECT_HELP : RETAIL_TEXT(0x00302030u);
	practice_help[8] = noir ? weapons_help : bombs_help;
	practice_help[10] = noir ? noir_return_help : weapons_help;
	practice_help[11] = noir ? RETAIL_TEXT(0x00301F10u) : SELECT_HELP;
	/* The mode switch flushes these two retail row limits. */
	EE_RAM(u32, 0x001CB0A4u) = 0x2A020007u - noir;
	EE_RAM(u32, 0x001CB298u) = 0x28410007u - noir;
}

static u32 practice_mode(void)
{
	return kuro_on ? 2u : prac_arrange;
}

const char *practice_value(const char *retail, u32 row)
{
	const u32 mode = practice_mode(), bomb_row = mode == 2u ? 3u : 4u;
	if (row == bomb_row)
		return bomb_values[practice_bombs[mode]];
	if (row == bomb_row + 1u)
		return mode ? stock_values[practice_weapons[mode]] : arcade_weapon_values[practice_weapons[mode]];
	return retail ? retail : "";
}

#define EDIT_ROW   0x00338F5Cu /* $gp-28052: the row being edited (-1 none) */
#define EDIT_ID    0x00339498u /* $gp-26712: row + 1 (the rows below make room) */
#define EDIT_LINES 0x003394A0u /* $gp-26704: values - 1 (lines to open) */
#define EDIT_VALUE 0x00339490u /* $gp-26720: the highlighted value */
struct practice_popup { u32 count; const char *const *names; };
const struct practice_popup *practice_popup_for(u32 row);

/* Keep the native Play Data popup and Exit paths. Extra rows cycle on Circle.
 * The retail handlers for rows 0-2 (start, STAGE SELECT, START POSITION) branch back into the row compare chain and
 * reach this hook too, after opening their popup or starting the game: as retail, they go on to the menu loop.
 * (Sending them to the Play Data handler replaced the stage and position popups with Play Data's.) */
u32 practice_accept(u32 row)
{
	const u32 mode = practice_mode(), bomb_row = mode == 2u ? 3u : 4u;
	if (row < 3u)
		return 0x001CAF40u;
	if (row < bomb_row)
		return 0x001CB478u;
	if (row == bomb_row + 2u)
		return 0x001CB384u;
	/* BOMB STOCK and WEAPONS open the retail edit popup, as STAGE SELECT does: the edit state below, the list from
	 * practice_popup_for (practice_popup_entry, 0x001CAE3C) and the commit in practice_popup_commit
	 * (practice_commit_entry, 0x001CB18C, ahead of the retail chain whose row 3 is Play Data). The entry stub plays
	 * the accept sound. */
	{
		const struct practice_popup *popup = practice_popup_for(row);
		EE_RAM(u32, EDIT_ROW) = row;
		EE_RAM(u32, EDIT_ID) = row + 1u;
		EE_RAM(u32, EDIT_LINES) = popup->count - 1u;
		EE_RAM(u32, EDIT_VALUE) = row == bomb_row ? practice_bombs[mode] : practice_weapons[mode];
	}
	return 0u;
}

const struct practice_popup *practice_popup_for(u32 row)
{
	static const struct practice_popup bombs = {sizeof bomb_values / sizeof *bomb_values, bomb_values};
	static const struct practice_popup stock = {sizeof stock_values / sizeof *stock_values, stock_values};
	static const struct practice_popup arcade = {sizeof arcade_weapon_values / sizeof *arcade_weapon_values,
	                                             arcade_weapon_values};
	const u32 mode = practice_mode(), bomb_row = mode == 2u ? 3u : 4u;
	if (row == bomb_row)
		return &bombs;
	if (row == bomb_row + 1u)
		return mode ? &stock : &arcade;
	return 0;
}

/* 1 if the row was ours (committed), else 0 (the retail chain handles it) */
u32 practice_popup_commit(u32 row, u32 value)
{
	const struct practice_popup *popup = practice_popup_for(row);
	const u32 mode = practice_mode(), bomb_row = mode == 2u ? 3u : 4u;
	if (!popup)
		return 0u;
	if (value < popup->count) {
		if (row == bomb_row)
			practice_bombs[mode] = (u8)value;
		else
			practice_weapons[mode] = (u8)value;
	}
	return 1u;
}

void practice_apply_loadout(void)
{
	if (!EE_RAM(u32, PRACTICE) || EE_RAM(u8, ATTRACT))
		return;
	const u32 mode = kuro_on ? 2u : EE_RAM(u32, ARRANGE) != 0u;
	const u32 bombs = practice_bombs[mode], choice = practice_weapons[mode];
	for (u32 side = 0; side < 2u; side++) {
		const u32 player = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
		if (!EE_RAM(u32, player))
			continue;
		if (bombs) {
			EE_RAM(u8, player + PS2_PLAYER_BOMBS) = (u8)(bombs - 1u);
			EE_RAM(u8, player + PS2_PLAYER_FRAGS) = 0;
		}
		if (!mode && !choice)
			continue;
		const u32 enabled = mode ? !choice : choice > 1u;
		const u32 weapon = mode ? 5u : choice - 2u; /* MG when all weapons are stocked */
		const u32 kind = weapon * 2u | side;
		EE_RAM(u8, player + PLAYER_WEAPON) = enabled ? (u8)weapon : 0xFFu;
		EE_RAM(u8, player + PLAYER_WEAPONS_OWNED) = mode && enabled ? WEAPON_COUNT : 0u;
		EE_RAM(u8, player + PS2_PLAYER_POD_COUNT) = enabled ? 3u : 0u;
		for (u32 i = 0; i < WEAPON_COUNT; i++)
			EE_RAM(u8, player + PLAYER_WEAPON_STOCK + i) = mode && enabled;
		for (u32 i = 0; i < 3u; i++) {
			const u32 pod = PODS + (side * 3u + i) * POD_SIZE;
			EE_RAM(u8, player + 0x26Du + i) = enabled ? (u8)kind : 0xFFu;
			for (u32 offset = 0; offset < POD_SIZE; offset += 4u)
				EE_RAM(u32, pod + offset) = 0;
			if (enabled) {
				EE_RAM(u32, pod) = 0xC0000000u;
				EE_RAM(u32, pod + 4u) = EE_RAM(u32, pod + 16u) = kind;
				EE_RAM(u32, pod + 20u) = EE_RAM(u32, player + PS2_PLAYER_X);
				EE_RAM(u32, pod + 24u) = EE_RAM(u32, player + PS2_PLAYER_Y);
				EE_RAM(u8, pod + 46u) = 64u;
			}
		}
	}
}

__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl practice_wrap_entry\n"
	"practice_wrap_entry:\n"
	"\tlui $at,%hi(kuro_on)\n"
	"\tlw $at,%lo(kuro_on)($at)\n"
	"\tli $v0,6\n"
	"\tsubu $v0,$v0,$at\n"
	"\tj 0x001CB314\n"
	"\tsw $v0,-26732($gp)\n"
	".globl practice_accept_entry\n"
	"practice_accept_entry:\n"
	"\tjal practice_accept\n"
	"\tmove $a0,$v1\n"
	"\tbnez $v0,1f\n"
	"\tmove $t0,$v0\n"
	"\tli $a0,95\n"
	"\tjal 0x001370E0\n"
	"\tli $a1,36\n"
	"\tj 0x001CAF40\n"
	"\tnop\n"
	"1:\tjr $t0\n"
	"\tli $v0,3\n"
	/* replaces `slti v0,s0,2` / `bnez v0,0x001CAE84` at 0x001CAE3C: our row's list in s3 / s0 */
	".globl practice_popup_entry\n"
	"practice_popup_entry:\n"
	"\taddiu $sp,$sp,-16\n"
	"\tsd $ra,0($sp)\n"
	"\tjal practice_popup_for\n"
	"\tlw $a0,-28052($gp)\n"
	"\tld $ra,0($sp)\n"
	"\tbeqz $v0,1f\n"
	"\taddiu $sp,$sp,16\n"
	"\tlw $s0,0($v0)\n"
	"\tlw $s3,4($v0)\n"
	"1:\tslti $v0,$s0,2\n"
	"\tbnez $v0,2f\n"
	"\tnop\n"
	"\tj 0x001CAE48\n"
	"\tnop\n"
	"2:\tj 0x001CAE84\n"
	"\tnop\n"
	/* replaces `lw v0,-28052(gp)` / `li v1,1` at 0x001CB18C, the Circle commit chain's start */
	".globl practice_commit_entry\n"
	"practice_commit_entry:\n"
	"\taddiu $sp,$sp,-16\n"
	"\tsd $ra,0($sp)\n"
	"\tlw $a0,-28052($gp)\n"
	"\tjal practice_popup_commit\n"
	"\tlw $a1,-26720($gp)\n"
	"\tld $ra,0($sp)\n"
	"\tbnez $v0,1f\n"
	"\taddiu $sp,$sp,16\n"
	"\tlw $v0,-28052($gp)\n"
	"\tj 0x001CB194\n"
	"\tli $v1,1\n"
	"1:\tj 0x001CB1F0\n"
	"\tnop\n"
	".set pop\n"
);
