/* NOIR MODE's high-score table (bl_rank.c), saved after the options in AUTOBOMB.DAT (settings.c). */
#define HS_ENTRIES 10
#define HS_ALL_CLEAR 0x01u /* flags: the game reached the ending (Black Label draws the score in green) */

struct hs_entry {
	u32 score;
	u8 name[3];    /* ASCII 0x20-0x7A */
	u8 fighter;    /* Black Label's code: side << 3 | ship << 2 | type (ship sprite and type badge) */
	u8 stage;      /* stage reached, 1-6; 7 = all clear */
	u8 flags;      /* HS_ALL_CLEAR */
	u8 tint;       /* the name's colour: 0 white (a default entry), 1 red (entered by player 1), 2 blue (player 2) */
	u8 reserved[5];
};

extern struct hs_entry hs_table[HS_ENTRIES];
void hs_defaults(void);
u32 hs_sum(const struct hs_entry *e);
