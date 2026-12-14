/* The console clock in local time: the Stage 6 garden clock and the dates the game stamps.
 *
 * On the arcade the garden clock shows the board's RTC (RTC9701): its per-frame routine 0x0C04F330 reads seconds,
 * minutes and hours into 0x0C286500, and the clock object (0x0C079AB0, state 0) sets its hour (mod 12), minute and
 * second hands from them. The PS2 port does the same (clock object 0x001957F0, state 0) from the game's clock reader
 * 0x0010C530, which converts the CD clock the vsync handler reads every 30 frames (0x001AADF0 into 0x00339258:
 * status, then BCD second, minute, hour, -, day, month, year). Two faults kept it from showing the player's time:
 *
 *   - The CD clock keeps Japan time (GMT+9) on every PS2, and PCSX2 copies that. Sony's convention is that software
 *     shows it in the console's own time zone and daylight-saving setting (System Configuration), which the game
 *     never applied: outside Japan the clock showed Japan time.
 *   - The reader gives up when the record's status byte is not 0 (0x001B26A0 returns -1) and the caller then packs
 *     whatever was on its stack. A user's PS2 reports a non-zero status with valid fields (endrun.c), so the clock
 *     there showed garbage.
 *
 * clock_read replaces 0x0010C530 (both callers: the garden clock and the ranking's name-entry date 0x001146D0). It
 * reads the BCD fields whatever the status, keeps the last good time if a field is out of range, and moves the time
 * to the console's zone: Japan time - 9 h + the zone's offset (GetOsdConfigParam, syscall 75, bits 21-31, minutes,
 * signed) + 1 h with daylight saving (GetOsdConfigParam2, syscall 111, bit 12). The output is the retail layout:
 * second, minute, hour, -, day, month, year - 2000.
 *
 * The hands only turn the clock's three hand objects (states 1-3 set their angle +0x0C from the parent's +92/+96/+100);
 * nothing in play reads them, so replays are unaffected (MAME runs with another time already played through Stage 6). */
#include "ibara_ps2.h"

#define CLOCK_RAW 0x00339258u

static u8 last[7] = {0, 0, 0, 0, 1, 1, 0}; /* 00:00:00 on 2000-01-01 until a good reading */

static u32 osd_word(u32 call)
{
	static volatile u32 w;
	register u32 a0 __asm__("$4") = (u32)&w;
	register u32 a1 __asm__("$5") = 4u; /* GetOsdConfigParam2(&w, 4, 0); GetOsdConfigParam(&w) ignores a1, a2 */
	register u32 a2 __asm__("$6") = 0u;
	register u32 v1 __asm__("$3") = call;
	w = 0;
	__asm__ __volatile__("syscall"
			     : "+r"(a0), "+r"(a1), "+r"(a2), "+r"(v1)
			     :
			     : "$1", "$2", "$7", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15", "$24", "$25",
			       "memory");
	return w;
}

/* local time - Japan time, in minutes; the console's setting is read once */
static s32 zone(void)
{
	static u8 known;
	static s32 minutes;
	if (!known) {
		s32 tz = (s32)(osd_word(75u) >> 21 & 0x7FFu);
		if (tz & 0x400)
			tz -= 0x800;
		if (tz < -720 || tz > 840)
			tz = 540; /* not a zone: leave Japan time */
		minutes = tz - 540 + ((osd_word(111u) >> 12 & 1u) ? 60 : 0);
		known = 1;
	}
	return minutes;
}

static u32 days_in(u32 month, u32 year)
{
	static const u8 d[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
	return month == 2u && !(year & 3u) ? 29u : d[month - 1u];
}

/* the local time in the retail layout; returns 1 if the CD clock's fields were valid this time */
u32 clock_local(u8 *out)
{
	static const u8 field[6] = {1, 2, 3, 5, 6, 7}; /* second, minute, hour, day, month, year */
	static const u8 low[6] = {0, 0, 0, 1, 1, 0}, high[6] = {59, 59, 23, 31, 12, 99};
	static const u8 slot[6] = {0, 1, 2, 4, 5, 6};
	u32 k, v[6], ok = 1;
	for (k = 0; k < 6u; k++) {
		const u8 b = EE_RAM(u8, CLOCK_RAW + field[k]);
		v[k] = (b >> 4) * 10u + (b & 15u);
		if ((b >> 4) > 9u || (b & 15u) > 9u || v[k] < low[k] || v[k] > high[k])
			ok = 0;
	}
	if (ok && v[3] <= days_in(v[4], v[5])) {
		s32 m = (s32)(v[2] * 60u + v[1]) + zone();
		u32 day = v[3], month = v[4], year = v[5];
		if (m < 0) {
			m += 1440;
			if (--day == 0u) {
				if (--month == 0u) {
					month = 12u;
					year = year ? year - 1u : 99u;
				}
				day = days_in(month, year);
			}
		} else if (m >= 1440) {
			m -= 1440;
			if (++day > days_in(month, year)) {
				day = 1u;
				if (++month > 12u) {
					month = 1u;
					year = year < 99u ? year + 1u : 0u;
				}
			}
		}
		v[1] = (u32)m % 60u;
		v[2] = (u32)m / 60u;
		v[3] = day;
		v[4] = month;
		v[5] = year;
		for (k = 0; k < 6u; k++)
			last[slot[k]] = (u8)v[k];
	} else {
		ok = 0;
	}
	for (k = 0; k < 7u; k++)
		if (k != 3u)
			out[k] = last[k];
	return ok;
}

/* replaces 0x0010C530 (j at its first word): the game's callers pass the 7-byte output and read nothing back */
void clock_read(u8 *out)
{
	clock_local(out);
}
