import asyncio
from wave_pixels import Envelope, LFO

DEFAULT_PRESET = "flat_line"

# Each entry maps a preset name to keyword arguments accepted by strip.update(...)
# Optional "lfos" and "envelopes" sub-dicts let a preset swap active modulators too.
PRESETS = {
    # --- Baseline flat line & power ---
    "flat_line": {
        "params": {
            "hsv": (0.10, 1.0, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.0,
            "min_brightness": 160,
            "max_brightness": 160,
            "drive": 1.0,
            "duty_bias": 0.0,
            "spatial_freq": 0.0,
            "speed": 0.0,
        },
        "lfos": {},
    },
    "off": {
        "params": {
            #"speed": 0.0,
        },
        "envelopes": {
            "value": Envelope(attack=0.01, decay=2.0, low=0.0, high=1.0),
        },
        "lfos": {},
    },
    # --- Row 2: R, G, B, W (flat colors) ---
    "color_red": {
        "params": {
            "hsv": (0.0, 1.0, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.0,
            "spatial_freq": 0.0,
            "speed": 0.0,
        },
        "lfos": {},
    },
    "color_green": {
        "params": {
            "hsv": (0.33, 1.0, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.0,
            "spatial_freq": 0.0,
            "speed": 0.0,
        },
        "lfos": {},
    },
    "color_blue": {
        "params": {
            "hsv": (0.66, 1.0, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.0,
            "spatial_freq": 0.0,
            "speed": 0.0,
        },
        "lfos": {},
    },
    "color_white": {
        "params": {
            "hsv": (0.12, 0.2, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.0,
            "spatial_freq": 0.0,
            "speed": 0.0,
        },
        "lfos": {},
    },
    # --- Left column (rows 3–6): warm tones (red-orange -> orange -> amber -> yellow) ---
    "warm_vermilion": {
        "params": {
            "hsv": (0.03, 1.0, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.08,
            "spatial_freq": 1.0,
            "speed": 1.5,
        },
        "lfos": {},
    },
    "warm_orange": {
        "params": {
            "hsv": (0.06, 1.0, 1.0),
            "hue_spread": 0.05,
            "wave_hue_shift": 0.06,
            "spatial_freq": 1.0,
            "speed": 2.0,
        },
        "lfos": {},
    },
    "warm_amber": {
        "params": {
            "hsv": (0.09, 1.0, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.05,
            "spatial_freq": 0.5,
            "speed": 1.0,
        },
        "lfos": {},
    },
    "warm_yellow": {
        "params": {
            "hsv": (0.14, 1.0, 1.0),
            "hue_spread": 0.04,
            "wave_hue_shift": 0.04,
            "spatial_freq": 0.5,
            "speed": 1.0,
        },
        "lfos": {},
    },
    # --- Middle column (rows 3–6): cool tones (aqua -> cyan -> cobalt -> deep teal) ---
    "cool_aqua": {
        "params": {
            "hsv": (0.47, 1.0, 1.0),
            "hue_spread": 0.12,
            "wave_hue_shift": 0.05,
            "spatial_freq": 1.5,
            "speed": 2.0,
        },
        "lfos": {},
    },
    "cool_cyan": {
        "params": {
            "hsv": (0.52, 1.0, 1.0),
            "hue_spread": 0.15,
            "wave_hue_shift": -0.06,
            "spatial_freq": 1.5,
            "speed": 2.5,
        },
        "lfos": {},
    },
    "cool_cobalt": {
        "params": {
            "hsv": (0.59, 1.0, 1.0),
            "hue_spread": 0.10,
            "wave_hue_shift": -0.08,
            "spatial_freq": 2.0,
            "speed": 2.0,
        },
        "lfos": {},
    },
    "cool_teal": {
        "params": {
            "hsv": (0.50, 0.9, 0.85),
            "hue_spread": 0.08,
            "wave_hue_shift": 0.05,
            "spatial_freq": 1.0,
            "speed": 1.5,
        },
        "lfos": {},
    },
    # --- Right color column (rows 3–6): violet -> plum -> magenta -> rose ---
    "neon_violet": {
        "params": {
            "hsv": (0.76, 1.0, 1.0),
            "hue_spread": 0.12,
            "wave_hue_shift": 0.12,
            "spatial_freq": 1.5,
            "speed": 2.5,
        },
        "lfos": {},
    },
    "neon_plum": {
        "params": {
            "hsv": (0.81, 1.0, 1.0),
            "hue_spread": 0.15,
            "wave_hue_shift": -0.10,
            "spatial_freq": 2.0,
            "speed": 3.0,
        },
        "lfos": {},
    },
    "neon_magenta": {
        "params": {
            "hsv": (0.88, 1.0, 1.0),
            "hue_spread": 0.10,
            "wave_hue_shift": 0.08,
            "spatial_freq": 1.5,
            "speed": 3.0,
        },
        "lfos": {},
    },
    "neon_rose": {
        "params": {
            "hsv": (0.94, 1.0, 1.0),
            "hue_spread": 0.08,
            "wave_hue_shift": 0.05,
            "spatial_freq": 1.0,
            "speed": 2.0,
        },
        "lfos": {},
    },
    # --- Right-hand dynamic modes ---
    "flash": {
        "params": {
            "min_brightness": 0,
            "max_brightness": 255,
            "drive": 7.0,
            "duty_bias": -0.65,
            "spatial_freq": 1.0,
            "speed": 6.0,
        },
        "lfos": {},
    },
    "strobe": {
        "params": {
            "min_brightness": 0,
            "max_brightness": 255,
            "drive": 8.5,
            "duty_bias": -0.75,
            "spatial_freq": 0.15,
            "speed": 8.0,
        },
        "lfos": {},
    },
    "fade": {
        "params": {
#             "hue_spread": 0.0,
#             "wave_hue_shift": 0.0,
            "min_brightness": 0,
            "max_brightness": 230,
            "drive": 0.8,
            "duty_bias": 0.0,
            "spatial_freq": 0.0,
            "speed": 0.0,
        },
        "lfos": {
            "value": LFO(freq_hz=0.25, low=0.4, high=1.0, waveform="sine"),
        },
    },
    "smooth": {
        "params": {
            "hue_spread": 0.5,
            "wave_hue_shift": 0.0,
            "min_brightness": 60,
            "max_brightness": 240,
            "drive": 1.2,
            "duty_bias": 0.0,
            "spatial_freq": 1.0,
            "speed": 1.8,
        },
        "lfos": {
            "hue": LFO(freq_hz=0.2, low=0.0, high=1.0, waveform="saw"),
        },
    },
    # --- Preserved custom scenes ---
    "cyberpunk": {
        "params": {
            "hsv": (0.86, 1.0, 1.0),
            "hue_spread": 0.06,
            "wave_hue_shift": -0.34,
            "min_brightness": 35,
            "max_brightness": 255,
            "drive": 3.5,
            "duty_bias": -0.45,
            "spatial_freq": 1.5,
            "speed": 4.0,
        },
        "lfos": {
            "hue_spread": LFO(
                freq_hz=0.15, low=0.0, high=0.06, waveform="sine"
            ),
            "speed": LFO(
                freq_hz=0.0333, low=-15.50, high=15.50, waveform="sine"
            ),
            "min_brightness": LFO(
                freq_hz=0.35, low=35, high=80, waveform="saw"
            ),
        },
    },
    "blade_runner": {
        "params": {
            "hsv": (0.52, 1.0, 1.0),
            "hue_spread": -0.08,
            "wave_hue_shift": 0.34,
            "min_brightness": 30,
            "max_brightness": 255,
            "drive": 3.0,
            "duty_bias": -0.40,
            "spatial_freq": 1.5,
            "speed": 3.5,
        },
        "lfos": {
            "wave_hue_shift": LFO(
                freq_hz=0.15, low=-0.34, high=-0.24, waveform="sine"
            ),
            "speed": LFO(
                freq_hz=0.0333, low=-15.50, high=15.50, waveform="sine"
            ),
        },
    },
    "akira": {
        "params": {
            "hsv": (0.97, 1.0, 1.0),
            "hue_spread": 0.04,
            "wave_hue_shift": -0.35,
            "min_brightness": 80,
            "max_brightness": 255,
            "drive": 3.0,
            "duty_bias": -0.40,
            "spatial_freq": 1.5,
            "speed": 3.5,
        },
        "lfos": {
            "hue_spread": LFO(
                freq_hz=0.15, low=-0.04, high=0.04, waveform="sine"
            ),
            "speed": LFO(
                freq_hz=0.0333, low=-15.50, high=15.50, waveform="sine"
            ),
        },
    },
    "fire": {
        "params": {
            "hsv": (0.0, 1.0, 1.0),
            "hue_spread": 0.0,
            "wave_hue_shift": 0.14,
            "min_brightness": 30,
            "max_brightness": 255,
            "drive": 2.2,
            "duty_bias": -0.45,
            "spatial_freq": 1.5,
            "speed": 1.0,
        },
        "lfos": {
            "duty_bias": LFO(
                freq_hz=0.0875, low=-0.60, high=-0.30, waveform="sine"
            ),
        },
    },
}

# Map your NEC IR hex button codes to preset names
# Adjust 0x10–0x17 if your bottom two rows use different hex codes
IR_BUTTON_MAP = {
    # row 1
    0x00: "up",
    0x01: "down",
    0x02: "off",
    0x03: "flat_line",
    # row 2
    0x04: "color_red",
    0x05: "color_green",
    0x06: "color_blue",
    0x07: "color_white",
    # row 3
    0x08: "warm_vermilion",
    0x09: "cool_aqua",
    0x0A: "neon_violet",
    0x0B: "flash",
    # row 4
    0x0C: "warm_orange",
    0x0D: "cool_cyan",
    0x0E: "neon_plum",
    0x0F: "strobe",
    # row 5
    0x10: "warm_amber",
    0x11: "cool_cobalt",
    0x12: "neon_magenta",
    0x13: "fade",
    # row 6
    0x14: "cyberpunk",
    0x15: "blade_runner",
    0x16: "akira",
    0x17: "fire",
}


def _clone_modulator(mod):
    """Return a fresh, reset copy of an LFO or Envelope instance."""
    if isinstance(mod, LFO):
        cloned = LFO(
            freq_hz=mod.freq_hz,
            low=mod.low,
            high=mod.high,
            waveform=mod.waveform,
            phase=0.0,
        )
        cloned.enabled = mod.enabled
        return cloned

    if isinstance(mod, Envelope):
        return Envelope(
            attack=mod.attack,
            decay=mod.decay,
            low=mod.low,
            high=mod.high,
        )

    return mod


async def apply_preset(strip, name, steps=32, step_amount=0.08, step_ms=50):
    """Clear old modulators, attach any new ones, and gradually blend/apply parameters."""
    preset = PRESETS.get(name)
    if not preset:
        return
    
    # Get preset blend config
    blend_cfg = preset.get("blend", {})
    steps = blend_cfg.get("steps", steps)
    step_amount = blend_cfg.get("step_amount", step_amount)
    step_ms = blend_cfg.get("step_ms", step_ms)

    # Detach any existing LFO or Envelope modulators from previous preset
    for param in tuple(strip._modulators.keys()):
        if isinstance(strip._modulators[param], (LFO, Envelope)):
            strip.detach(param)

    # Attach new Envelopes defined by this preset
#     for param, mod in preset.get("envelopes", {}).items():
#         strip.attach(param, mod)
#         if hasattr(mod, "trigger"):
#             mod.trigger()
# 
#     # Attach new LFOs defined by this preset
#     for param, lfo in preset.get("lfos", {}).items():
#         lfo.phase = 0.0
#         strip.attach(param, lfo)

# Attach fresh Envelopes defined by this preset
    for param, env in preset.get("envelopes", {}).items():
        fresh_env = _clone_modulator(env)
        strip.attach(param, fresh_env)
        if hasattr(fresh_env, "trigger"):
            fresh_env.trigger()

    # Attach fresh LFOs defined by this preset
    for param, lfo in preset.get("lfos", {}).items():
        fresh_lfo = _clone_modulator(lfo)
        strip.attach(param, fresh_lfo)
    
    params = dict(preset["params"])
    target_hsv = params.pop("hsv", None)

    # Apply non-HSV parameters immediately
    if params:
        strip.update(**params)

    # Gradually blend HSV toward target over `steps` frames
    if target_hsv is not None:
        if steps <= 1 or step_amount >= 1.0:
            strip.update(hsv=target_hsv)
        else:
            for _ in range(steps):
                strip.blend_hsv(target_hsv, amount=step_amount, apply=True)
                await asyncio.sleep_ms(step_ms)
            strip.update(hsv=target_hsv)


def apply_step(strip, action, step=10, val_step=0.1):
    """Handle relative brightness changes ('up' / 'down') on the active look."""
    delta = step if action == "up" else (-step if action == "down" else 0)
    if delta == 0:
        return

    new_max = max(0, min(255, strip._max_b + delta))
    if strip._min_b == strip._max_b:
        kwargs = {"min_brightness": new_max, "max_brightness": new_max}
    else:
        new_min = max(0, min(new_max, strip._min_b + delta))
        kwargs = {"min_brightness": new_min, "max_brightness": new_max}

    if "value" not in strip._modulators:
        v_delta = val_step if action == "up" else -val_step
        kwargs["value"] = max(0.05, min(1.0, strip._val + v_delta))

    strip.update(**kwargs)
