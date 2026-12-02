# Ibara PCB input player for a Raspberry Pi Pico (MicroPython). docs/PCB_INPUT_PLAYER.md has the wiring.
#
# Plays inputs.bin (tools/pcb_inputs.py: two bytes per frame, frame 0 = the coin) into the board's control lines,
# one frame per vertical sync, starting at the first vertical sync after the GO button is pressed. The original
# Ibara resets its random seed at every game start, so from the coin on the board plays the same game as the MAME run
# the file came from, until the first frame where the two differ in slowdown.
#
# Copy this file and inputs.bin to the Pico (Thonny: File > Save as > Raspberry Pi Pico; or `mpremote cp`).
# USB serial shows the measured frame rate and progress.

import rp2
import time
from machine import Pin, mem32

# ---------------------------------------------------------------- settings
MODE = "play"        # "play": inputs.bin; "coin": GO inserts one coin (wiring test); "sync": only report the frame rate
SYNC = "csync"       # "csync": JAMMA composite sync (pin P); "vsync": a separate vertical sync signal
SYNC_PIN = 14
GO_PIN = 15          # momentary button to GND
LED_PIN = 25         # the Pico's own LED
DRIVE_LOW = True     # True: 74LS07 buffer (a pressed control = Pico pin LOW); False: NPN transistors (pressed = HIGH)
# Pico pins for: up, down, left, right, button 1, button 2, button 3, start (inputs.bin byte 0 bits 0-7), coin (byte 1)
CONTROL_PINS = (2, 3, 4, 5, 6, 7, 8, 9, 10)
FILE = "inputs.bin"
# ----------------------------------------------------------------

SIO_OUT_SET = 0xD0000014
SIO_OUT_CLR = 0xD0000018

pins = [Pin(n, Pin.OUT) for n in CONTROL_PINS]
ALL = 0
for n in CONTROL_PINS:
    ALL |= 1 << n
# pressed-pin masks for every value of byte 0, and the coin's
P1_MASK = [sum(1 << CONTROL_PINS[b] for b in range(8) if v >> b & 1) for v in range(256)]
COIN_MASK = 1 << CONTROL_PINS[8]


def output(pressed):
    if DRIVE_LOW:
        mem32[SIO_OUT_SET] = ALL & ~pressed
        mem32[SIO_OUT_CLR] = pressed
    else:
        mem32[SIO_OUT_CLR] = ALL & ~pressed
        mem32[SIO_OUT_SET] = pressed


output(0)  # everything released
led = Pin(LED_PIN, Pin.OUT)
go = Pin(GO_PIN, Pin.IN, Pin.PULL_UP)

data = b""
if MODE == "play":
    try:
        with open(FILE, "rb") as f:
            data = f.read()
    except OSError:
        print("no", FILE, "on the Pico: copy it next to main.py")
TOTAL = len(data) // 2

frames = 0          # vertical syncs seen
playing = False
index = 0
coin_left = 0
last_us = 0


def on_frame(_):
    global frames, index, playing, coin_left, last_us
    now = time.ticks_us()
    if time.ticks_diff(now, last_us) < 8000:  # the other broad pulses of the same vertical interval
        return
    last_us = now
    frames += 1
    if playing:
        if index < TOTAL:
            pressed = P1_MASK[data[2 * index]]
            if data[2 * index + 1] & 1:
                pressed |= COIN_MASK
            output(pressed)
            index += 1
        else:
            output(0)
            playing = False
    elif coin_left:
        coin_left -= 1
        output(COIN_MASK if coin_left else 0)


if SYNC == "csync":
    # Composite sync is low for ~5 us each line and for ~27 us broad pulses in the vertical interval: report every low
    # pulse longer than ~16 us (2 cycles per loop at 1 MHz).
    @rp2.asm_pio()
    def broad_pulse():
        wrap_target()
        wait(1, pin, 0)
        wait(0, pin, 0)
        set(x, 7)
        label("low")
        jmp(pin, "short")
        jmp(x_dec, "low")
        irq(rel(0))
        label("short")
        wrap()

    sync_pin = Pin(SYNC_PIN, Pin.IN)
    sm = rp2.StateMachine(0, broad_pulse, freq=1_000_000, in_base=sync_pin, jmp_pin=sync_pin)
    sm.irq(on_frame, hard=True)
    sm.active(1)
else:
    Pin(SYNC_PIN, Pin.IN).irq(on_frame, Pin.IRQ_FALLING, hard=True)

print("Ibara PCB input player:", MODE, "mode,", TOTAL, "frames loaded" if MODE == "play" else "")
print("Press GO to start." if MODE != "sync" else "Reporting the frame rate.")

last_frames, last_report = frames, time.ticks_ms()
while True:
    if go.value() == 0 and not playing and not coin_left and MODE != "sync":
        time.sleep_ms(30)  # debounce
        if go.value() == 0:
            if MODE == "play" and TOTAL:
                index = 0
                playing = True
                print("playing")
            elif MODE == "coin":
                coin_left = 9  # 8 frames pressed
                print("coin")
            while go.value() == 0:
                time.sleep_ms(10)
    elif go.value() == 0 and playing:  # GO again: stop and release everything
        playing = False
        output(0)
        print("stopped at frame", index)
        while go.value() == 0:
            time.sleep_ms(10)
    now = time.ticks_ms()
    if time.ticks_diff(now, last_report) >= 1000:
        rate = (frames - last_frames) * 1000 / time.ticks_diff(now, last_report)
        last_frames, last_report = frames, now
        if playing:
            print("frame", index, "of", TOTAL, " sync %.2f Hz" % rate)
        else:
            print("sync %.2f Hz" % rate + ("" if rate > 50 else "  (no sync: check the sync wire)"))
        led.value(1 if playing else (not led.value()))
    time.sleep_ms(5)
