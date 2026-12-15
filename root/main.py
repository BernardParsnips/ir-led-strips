import _thread
import asyncio
import random
import time
from machine import Pin

from wave_pixels import WaveNeoPixel
from ir_rx.nec import NEC_16
from presets import DEFAULT_PRESET, PRESETS, IR_BUTTON_MAP, apply_preset, apply_step

FPS = 30
POWER_MAP = {
    0x02: "off",
    0x03: "on",  # or handle "on" on a dedicated button while keeping "flat_line" in IR_BUTTON_MAP
}

is_on = True
pending_action = None
previous_action = None
pending_ir_log = None
pending_ir_error = None
strip_loop_task = None
ir_action_lock = _thread.allocate_lock()
led_running = True
led_thread_started = False
led_thread_stopped = False


def ir_callback(data, addr, ctrl):
    global pending_action, previous_action, pending_ir_log
    if data < -1:
        return
    if data == -1:
        if previous_action is not None:
            ir_action_lock.acquire()
            try:
                pending_action = previous_action
            finally:
                ir_action_lock.release()
        return

    previous_action = None
    if data in POWER_MAP:
        action = ("power", POWER_MAP[data])
    elif data in IR_BUTTON_MAP:
        action = ("preset", IR_BUTTON_MAP[data])
        if action[1] in ("up", "down"):
            previous_action = action
    else:
        action = None

    ir_action_lock.acquire()
    try:
        if action is not None:
            pending_action = action
        pending_ir_log = (data, addr, ctrl, action)
    finally:
        ir_action_lock.release()


def ir_error_callback(error):
    global pending_ir_error
    ir_action_lock.acquire()
    try:
        pending_ir_error = error
    finally:
        ir_action_lock.release()


async def drive_strips(s1, s2, fps=FPS):
    s1._running = True
    s2._running = True
    s1._dirty = True
    s2._dirty = True

    frame_ms = max(1, int(1000 / fps))
    last_ms = time.ticks_ms()

    try:
        while led_running:
            now_ms = time.ticks_ms()
            dt = time.ticks_diff(now_ms, last_ms) / 1000.0
            last_ms = now_ms

            s1.step_frame(dt)
            s2.step_frame(dt)

            elapsed_ms = time.ticks_diff(time.ticks_ms(), now_ms)
            await asyncio.sleep_ms(max(1, frame_ms - elapsed_ms))
    finally:
        s1._running = False
        s2._running = False


async def turn_on(strip, start_delay_ms=0):
    if start_delay_ms > 0:
        await asyncio.sleep_ms(start_delay_ms)
    
    preset = PRESETS.get("flat_line", {})
    hsv = preset.get("params", {}).get("hsv")
    max_brightness = preset.get("params", {}).get("max_brightness")
    startup_time = random.uniform(0.5, 4.9)
    await fluorescent_warmup(
        strip,
        duration_s=startup_time,
        target_brightness=max_brightness or 200,
        hsv=hsv,
    )
    await apply_preset(strip, DEFAULT_PRESET)
    strip._running = True
    strip._dirty = True


async def turn_off(strip):
    preset = PRESETS.get("off", {})
    env = preset.get("envelopes", {}).get("value")

    await apply_preset(strip, "off")

    if env is not None and strip._running:
        wait_ms = int((env.attack + env.decay) * 1000) + 50
        await asyncio.sleep_ms(wait_ms)
    
    for param in tuple(strip._modulators.keys()):
        strip.detach(param)
    strip._running = False
    strip.stop()


async def control_presets(strip1, strip2):
    global pending_action, pending_ir_error, pending_ir_log, is_on
    while led_running:
        ir_action_lock.acquire()
        try:
            action = pending_action
            pending_action = None
            ir_log = pending_ir_log
            pending_ir_log = None
            ir_error = pending_ir_error
            pending_ir_error = None
        finally:
            ir_action_lock.release()

        if ir_log is not None:
            data, addr, ctrl, logged_action = ir_log
            print('Data {:02x} Addr {:04x} Ctrl: {} Pending Action: {}'.format(
                data, addr, ctrl, logged_action
            ))
        if ir_error is not None:
            print("IR error:", ir_error)

        if action is not None:
            kind, value = action

            if kind == "power":
                if value == "off" and is_on:
                    await asyncio.gather(
                        turn_off(strip1),
                        turn_off(strip2)
                    )
                    is_on = False
                elif value == "on" and not is_on:
                    await asyncio.gather(
                        turn_on(strip1),
                        turn_on(strip2, start_delay_ms=16)
                    )
                    is_on = True
            elif kind == "preset" and is_on:
                if value in ("up", "down"):
                    apply_step(strip1, value)
                    apply_step(strip2, value)
                else:
                    await asyncio.gather(
                        apply_preset(strip1, value),
                        apply_preset(strip2, value)
                    )

        await asyncio.sleep_ms(20)


async def fluorescent_warmup(
    strip,
    duration_s=1.8,
    target_brightness=255,
    hsv=(0.12, 0.2, 1.0),
):
    """Simulate an old fluorescent tube warming up, then sync strip state to the final look."""
    n = strip.num_leds
    if n <= 0:
        return

    mid = (n - 1) / 2.0
    denom = max(mid, 1.0)
    r_base, g_base, b_base = strip.hsv_to_rgb(*hsv)
    lut = strip._gamma_lut
    target_b = max(0, min(255, int(target_brightness)))

    was_running = strip._running
    strip._running = False
    await asyncio.sleep_ms(20)

    start_ms = time.ticks_ms()
    duration_ms = max(100, int(duration_s * 1000))

    try:
        while True:
            elapsed_ms = time.ticks_diff(time.ticks_ms(), start_ms)
            p = min(1.0, elapsed_ms / duration_ms)

            spread_p = min(1.0, p / 0.65)
            sync_p = max(0.0, (p - 0.65) / 0.35)
            flicker_amp = (1.0 - p) * 0.35

            for i in range(n):
                edge_weight = abs(i - mid) / denom
                threshold = 1.0 - spread_p
                if edge_weight >= threshold:
                    local_wave = min(1.0, (edge_weight - threshold) / 0.25 + 0.35)
                else:
                    local_wave = 0.0

                end_boost = 0.25 * edge_weight * (1.0 - sync_p)
                base_level = max(local_wave, end_boost)

                if base_level > 0.05 and flicker_amp > 0.01:
                    jitter = 1.0 + random.uniform(-flicker_amp, flicker_amp)
                else:
                    jitter = 1.0

                combined = max(base_level * jitter, sync_p)
                if p >= 1.0:
                    combined = 1.0

                bright = max(0, min(255, int(target_b * min(1.0, combined) + 0.5)))
                strip.np[i] = (
                    lut[(r_base * bright + 255) >> 8],
                    lut[(g_base * bright + 255) >> 8],
                    lut[(b_base * bright + 255) >> 8],
                )

            strip.np.write()

            if p >= 1.0:
                break
            await asyncio.sleep_ms(25)

        # Sync WaveNeoPixel's internal HSV and brightness to the warm-up finish
        strip.update(
            hsv=hsv,
            hue_spread=0.0,
            wave_hue_shift=0.0,
            min_brightness=target_b,
            max_brightness=target_b,
            spatial_freq=0.0,
            speed=0.0,
        )
    finally:
        strip._running = was_running


async def main(strip1, strip2):
    global strip_loop_task
    await asyncio.gather(
        turn_on(strip1),
        turn_on(strip2, start_delay_ms=16)
    )
    if strip_loop_task is None or strip_loop_task.done():
        strip_loop_task = asyncio.create_task(drive_strips(strip1, strip2, fps=FPS))
    await control_presets(strip1, strip2)
    if strip_loop_task is not None:
        await strip_loop_task


def led_controller_thread():
    global led_thread_stopped
    strip1 = None
    strip2 = None
    try:
        strip1 = WaveNeoPixel(pin_num=2, num_leds=30, fps=FPS)
        strip2 = WaveNeoPixel(pin_num=17, num_leds=30, fps=FPS)
        asyncio.run(main(strip1, strip2))
    finally:
        try:
            if strip1 is not None:
                strip1.stop()
        finally:
            try:
                if strip2 is not None:
                    strip2.stop()
            finally:
                led_thread_stopped = True


ir = NEC_16(Pin(15, Pin.IN), ir_callback)
ir.error_function(ir_error_callback)
onboard_led = Pin(25, Pin.OUT)

try:
    _thread.start_new_thread(led_controller_thread, ())
    led_thread_started = True
    onboard_led.on()
    while led_running and not led_thread_stopped:
        time.sleep_ms(50)
    if led_running and led_thread_stopped:
        raise RuntimeError("LED controller thread stopped unexpectedly")
except KeyboardInterrupt:
    pass
finally:
    led_running = False
    while led_thread_started and not led_thread_stopped:
        time.sleep_ms(10)
    ir.close()
    onboard_led.off()