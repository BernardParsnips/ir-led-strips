import asyncio
import random
import math
import time
import machine
import neopixel


class LFO:
  """Continuous Low-Frequency Oscillator that sweeps a parameter between `low` and `high`.

    Args:
        freq_hz (float): Oscillation speed in cycles per second (Hz).
            Example: 0.2 = 1 full cycle every 5 seconds; 1.0 = 1 cycle per second.
        low (float): Minimum output value at the bottom of the wave.
        high (float): Maximum output value at the peak of the wave.
        waveform (str): Shape of the oscillation. Valid options:
            - "sine": Smooth, natural rise and fall (default).
            - "triangle": Linear up-and-down ramp.
            - "saw": Linear ramp from `low` to `high`, then instant snap back to `low` (ideal for 'hue').
            - "square": Alternates instantly between `high` (first 50%) and `low` (second 50%).
        phase (float): Starting position in the cycle from 0.0 to 1.0 (e.g., 0.5 = halfway through).
    """

  VALID_WAVEFORMS = ("sine", "triangle", "saw", "square")

  def __init__(self, freq_hz=0.2, low=0.0, high=1.0, waveform="sine", phase=0.0):  
    if waveform not in self.VALID_WAVEFORMS:
      raise ValueError(
          f"Invalid waveform '{waveform}'. Choose from {self.VALID_WAVEFORMS}"
      )
    self.freq_hz = float(freq_hz)
    self.low = float(low)
    self.high = float(high)
    self.waveform = waveform  # "sine", "triangle", "saw", "square"
    self.phase = float(phase)  # Normalized [0.0, 1.0]
    self.enabled = True

  def tick(self, dt):
    if not self.enabled:
      return self.low

    self.phase = (self.phase + self.freq_hz * dt) % 1.0
    p = self.phase

    if self.waveform == "sine":
      norm = 0.5 * (1.0 - math.cos(2.0 * math.pi * p))
    elif self.waveform == "triangle":
      norm = 2.0 * p if p < 0.5 else 2.0 * (1.0 - p)
    elif self.waveform == "saw":
      norm = p
    elif self.waveform == "square":
      norm = 1.0 if p < 0.5 else 0.0
    else:
      norm = 0.5 * (1.0 - math.cos(2.0 * math.pi * p))

    return self.low + (self.high - self.low) * norm


class Envelope:
  """One-shot Attack-Decay envelope triggered by events (buttons, IR remotes, sensors).

    Rests at `low` until `.trigger()` is called, rises to `high` over `attack` seconds,
    then fades smoothly back to `low` over `decay` seconds.

    Args:
        attack (float): Rise time in seconds from `low` to `high` (must be > 0, e.g., 0.05).
        decay (float): Fall time in seconds from `high` back to `low` (must be > 0, e.g., 0.8).
        low (float): Resting value when idle (default 0.0).
        high (float): Peak value reached at the end of the attack stage (default 1.0).
    """
  
  def __init__(self, attack=0.1, decay=0.5, low=0.0, high=1.0):
    self.attack = max(1e-4, float(attack))  # Seconds to rise from low -> high
    self.decay = max(1e-4, float(decay))  # Seconds to fall from high -> low
    self.low = float(low)
    self.high = float(high)
    self._elapsed = 0.0
    self._active = False

  def trigger(self):
    """Start (or restart) the envelope from the attack phase."""
    self._elapsed = 0.0
    self._active = True

  def tick(self, dt):
    """Advance the envelope by `dt` seconds and return the current output value."""
    if not self._active:
      return self.low

    self._elapsed += dt
    if self._elapsed < self.attack:
      norm = self._elapsed / self.attack
    elif self._elapsed < (self.attack + self.decay):
      decay_pos = (self._elapsed - self.attack) / self.decay
      # Smooth exponential-style ease-out curve for natural LED fade
      norm = (1.0 - decay_pos) ** 2
    else:
      self._active = False
      norm = 0.0

    return self.low + (self.high - self.low) * norm


# --- Module-level defaults (built once at import time, ~256 bytes RAM) ---
DEFAULT_GAMMA = 2.5
DEFAULT_GAMMA_LUT = bytes(
    int(((i / 255.0) ** DEFAULT_GAMMA) * 255.0 + 0.5) for i in range(256)
)
LINEAR_LUT = bytes(range(256))
TWO_PI = 2.0 * math.pi


class WaveNeoPixel:
  """Drives a WS2812B LED strip using a tanh-shaped cosine waveform with asyncio support.

    Args:
        pin_num (int): Raspberry Pi Pico GPIO pin number connected to LED DIN (e.g., 2 or 15).
        num_leds (int): Total number of WS2812B pixels in the strip (e.g., 24, 60).
        color (tuple[int, int, int]): Base RGB color as (R, G, B), each 0–255.
            Ignored if `hsv` is provided. Default: (160, 0, 255).
        hsv (tuple[float, float, float] | None): Optional base color as (H, S, V):
            - H (Hue): 0.0–1.0 (or 0–360 degrees). 0.0=Red, 0.33=Green, 0.66=Blue.
            - S (Saturation): 0.0 (white) to 1.0 (vivid pure color).
            - V (Value): 0.0 (off) to 1.0 (full intensity).
        hue_spread (float):
            - 0.0 = single color
            - 1.0 = full rainbow across strip
        wave_hue_shift (float):
            - 0.0 = off
            - 0.14 = red -> yellow at peaks
        min_brightness (int): Floor brightness (0–255) at wave troughs.
            0 = completely off; setting >= `max_brightness` creates a flat solid glow.
        max_brightness (int): Peak brightness (0–255) at wave crests.
        drive (float): Wave slope steepness (0.1 to 10.0).
            - ~0.5: Soft, rounded sine-like wave.
            - ~2.5: Punchy pulse with steep transitions (default).
            - >6.0: Steep, flat-topped square-like pulses.
        duty_bias (float): Pulse width / duty cycle offset (-0.99 to +0.99).
            - Negative (e.g., -0.5): Narrow bright pulses, longer dark/dim gaps.
            - 0.0: Equal bright and dim durations.
            - Positive (e.g., +0.5): Wide bright plateaus, brief dim dips.
        spatial_freq (float): Number of complete wave cycles visible across the strip at once.
            - 0.0: Entire strip pulses/breathes in unison.
            - 1.0: One full pulse spans the length of the strip.
            - 2.0: Two pulses visible simultaneously.
        gamma (float): Perceptual brightness curve correction (1.0 to 3.0, default 2.5).
            - 1.0: Raw linear PWM values.
            - 2.2–2.8: Smooth, natural-looking fades for human vision (2.5 recommended).
        fps (int): Target frame rate for `run()` loop (1 to 120, default 60).
        
        
    Quick Rule of Thumb for Values
    - hue_spread:
        0.15–0.25 gives a subtle two-tone gradient (like sunset or ocean);
        1.0 fits one full rainbow across the strip; 2.0 fits two rainbows.
    - wave_hue_shift:
        Keep between -0.25 and +0.25 for natural color transitions on peaks
        (e.g., red → yellow, blue → cyan, magenta → pink),
        or push toward 0.5 for high-contrast complementary flashes.
    """
  
  # All parameter names valid for `.attach(param_name, modulator)`
  MODULATABLE_PARAMS = (
      "hue",
      "hue_spread",
      "wave_hue_shift",
      "saturation",
      "value",
      "duty_bias",
      "drive",
      "min_brightness",
      "max_brightness",
      "spatial_freq",
      "speed",
  )

  def __init__(
      self,
      pin_num,
      num_leds,
      color=None,
      hsv=(0.06, 1.0, 0.0),
      hue_spread=0.0,
      wave_hue_shift=0.0,
      min_brightness=0,
      max_brightness=255,
      drive=1.0,
      duty_bias=0.0,
      spatial_freq=0.0,
      gamma=2.5,
      fps=30,
  ):
    self.np = neopixel.NeoPixel(machine.Pin(pin_num), num_leds)
    self.num_leds = num_leds
    self.spatial_freq = float(spatial_freq)
    self.time_shift = 0.0
    self.speed = 0.0
    self.fps = int(fps)
    self.hue_spread = float(hue_spread)
    self.wave_hue_shift = float(wave_hue_shift)
    self._running = False
    self._gamma = float(gamma)
    self._gamma_lut = self._build_gamma_lut(self._gamma)
    self._dirty = True
    
    # Store HSV components so hue/saturation can be modulated independently
    if hsv is not None:
      self._hue, self._sat, self._val = self._normalize_hsv(*hsv)
      self.color = self.hsv_to_rgb(self._hue, self._sat, self._val)
    else:
      self._hue, self._sat, self._val = 0.75, 1.0, 1.0
      self.color = color

    self._min_b = int(min_brightness)
    self._max_b = int(max_brightness)
    self._drive = float(drive)
    self._bias = float(duty_bias)
    self._modulators = {}  # Dict mapping parameter_name -> LFO or Envelope
    self._recalculate_bounds()

  @staticmethod
  def _build_gamma_lut(gamma):
    """Return a 256-byte gamma lookup table, reusing module-level defaults when possible."""
    if gamma <= 1.0:
      return LINEAR_LUT
    if abs(gamma - DEFAULT_GAMMA) < 1e-4:
      return DEFAULT_GAMMA_LUT
    return bytes(int(((i / 255.0) ** gamma) * 255.0 + 0.5) for i in range(256))

  def set_gamma(self, gamma):
    """Update gamma correction (1.0 = off, ~2.5 = natural WS2812B fade)."""
    val = max(1.0, float(gamma))
    if val != self._gamma:
      self._gamma = val
      self._gamma_lut = self._build_gamma_lut(val)
  
  @staticmethod
  def _normalize_hsv(h, s=1.0, v=1.0):
    h = ((h % 360.0) / 360.0) if h > 1.0 else (h % 1.0)
    return float(h), float(s), float(v)

  @staticmethod
  def hsv_to_rgb(h, s=1.0, v=1.0):
    """Convert HSV to an 8-bit (R, G, B) tuple.

        Args:
            h (float): Hue from 0.0–1.0 (normalized) OR 0–360 (degrees).
            s (float): Saturation from 0.0 (white) to 1.0 (full color).
            v (float): Value/brightness from 0.0 (black) to 1.0 (full brightness).

        Returns:
            tuple[int, int, int]: (R, G, B) values in range 0–255.
        """
    h = ((h % 360.0) / 360.0) if h > 1.0 else (h % 1.0)
    i = int(h * 6.0)
    f = (h * 6.0) - i
    p = int(255 * v * (1.0 - s))
    q = int(255 * v * (1.0 - f * s))
    t = int(255 * v * (1.0 - (1.0 - f) * s))
    v_int = int(255 * v)

    i %= 6
    if i == 0:
      return (v_int, t, p)
    if i == 1:
      return (q, v_int, p)
    if i == 2:
      return (p, v_int, t)
    if i == 3:
      return (p, q, v_int)
    if i == 4:
      return (t, p, v_int)
    return (v_int, p, q)

  def attach(self, param_name, modulator):
    """Bind an LFO or Envelope to automatically animate a parameter every frame.

        Args: param_name (str): Target parameter name. Must be one of:
            - "hue" (0.0–1.0 or 0–360)
            - "hue_spread" (float): Rainbow/color spread across the strip (0.0 = solid, 1.0 = full rainbow)
            - "wave_hue_shift" (float): Hue shift from wave trough to crest (0.0 = off, e.g., 0.14 = red -> yellow)
            - "saturation" (0.0–1.0)
            - "duty_bias" (-0.99 to +0.99)
            - "drive" (0.1–10.0)
            - "min_brightness" (0–255)
            - "max_brightness" (0–255)
            - "spatial_freq" (float, e.g., 0.0–5.0)
            - "speed" (radians/sec, negative reverses direction)
            - "value" (float | None): HSV brightness/value only (0.0–1.0), keeping current H and S.

            modulator (LFO | Envelope): An initialized LFO or Envelope instance.

        Returns:
            LFO | Envelope: The attached modulator (useful for storing Envelope references).
        """
    if param_name not in self.MODULATABLE_PARAMS:
      raise ValueError(
          f"Cannot modulate '{param_name}'. Valid options:"
          f" {self.MODULATABLE_PARAMS}"
      )
    self._modulators[param_name] = modulator
    self._dirty = True
    return modulator

  def detach(self, param_name):
    """Stop modulating `param_name` and leave it at its last value."""
    if self._modulators.pop(param_name, None) is not None:
        self._dirty = True

  def _recalculate_bounds(self):
    d = self._drive if abs(self._drive) > 1e-4 else 1e-4
    self._top = math.tanh(d * (1.0 + self._bias))
    self._bottom = math.tanh(d * (-1.0 + self._bias))
    self._inv_range = 1.0 / (self._top - self._bottom)

    effective_min = min(self._min_b, self._max_b)
    self._effective_min = effective_min
    self._span = self._max_b - effective_min

  def _wave_sample(self, phase):
    """Return (norm_0_to_1, brightness_0_to_255) for a given phase angle."""
    base = math.cos(phase)
    raw = math.tanh(self._drive * (base + self._bias))
    norm = (raw - self._bottom) * self._inv_range
    bright = int(self._effective_min + self._span * norm + 0.5)
    return norm, bright

  def brightness_at(self, phase):
    """Compute the 0–255 brightness at a given phase angle (in radians)."""
    return self._wave_sample(phase)[1]

  def update(
      self,
      time_shift=None,
      min_brightness=None,
      max_brightness=None,
      drive=None,
      duty_bias=None,
      spatial_freq=None,
      speed=None,
      color=None,
      hsv=None,
      hue=None,
      hue_spread=None,
      wave_hue_shift=None,
      saturation=None,
      value=None,
      force=False,
  ):
    """Update any subset of parameters and immediately write one frame to the LEDs.
        Args:
            time_shift (float | None): Wave phase offset in radians.
            min_brightness (int | None): Floor brightness (0–255).
            max_brightness (int | None): Peak brightness (0–255).
            drive (float | None): Slope steepness (0.1–10.0).
            duty_bias (float | None): Pulse width offset (-0.99 to +0.99).
            spatial_freq (float | None): Wave cycles across the strip (0.0+).
            speed (float | None): Travel speed in radians/sec (used by run()).
            color (tuple[int, int, int] | None): Direct (R, G, B) tuple (0–255 each).
            hsv (tuple[float, float, float] | None): Direct (H, S, V) tuple.
            hue (float | None): Hue only (0.0–1.0 or 0–360), keeping current S and V.
            hue_spread (float): Rainbow/color spread across the strip (0.0 = solid, 1.0 = full rainbow)
            wave_hue_shift (float): Hue shift from wave trough to crest (0.0 = off, e.g., 0.14 = red -> yellow)
            saturation (float | None): Saturation only (0.0–1.0), keeping current H and V.
            value (float | None): HSV brightness/value only (0.0–1.0), keeping current H and S.
        """
    dirty = bool(force)
    color_dirty = False

    if min_brightness is not None:
      val = max(0, min(255, int(min_brightness)))
      if val != self._min_b:
        self._min_b = val
        dirty = True

    if max_brightness is not None:
      val = max(0, min(255, int(max_brightness)))
      if val != self._max_b:
        self._max_b = val
        dirty = True

    if drive is not None:
      val = float(drive)
      if val != self._drive:
        self._drive = val
        dirty = True

    if duty_bias is not None:
      val = max(-0.99, min(0.99, float(duty_bias)))
      if val != self._bias:
        self._bias = val
        dirty = True

    if dirty and (min_brightness is not None or max_brightness is not None or drive is not None or duty_bias is not None):
      self._recalculate_bounds()

    if spatial_freq is not None:
      self.spatial_freq = float(spatial_freq)
      dirty = True
    if hue_spread is not None:
      self.hue_spread = float(hue_spread)
      dirty = True
    if wave_hue_shift is not None:
      self.wave_hue_shift = float(wave_hue_shift)
      dirty = True
    if speed is not None:
      self.speed = float(speed)
      dirty = True
    if time_shift is not None:
      self.time_shift = float(time_shift)
      dirty = True

    if hsv is not None:
      nh, ns, nv = self._normalize_hsv(*hsv)
      if (nh, ns, nv) != (self._hue, self._sat, self._val):
        self._hue, self._sat, self._val = nh, ns, nv
        color_dirty = True
    if hue is not None:
      nh = ((hue % 360.0) / 360.0) if hue > 1.0 else (hue % 1.0)
      if nh != self._hue:
        self._hue = nh
        color_dirty = True
    if saturation is not None:
      ns = max(0.0, min(1.0, float(saturation)))
      if ns != self._sat:
        self._sat = ns
        color_dirty = True
    if value is not None:
      nv = max(0.0, min(1.0, float(value)))
      if nv != self._val:
        self._val = nv
        color_dirty = True

    if color_dirty:
      self.color = self.hsv_to_rgb(self._hue, self._sat, self._val)
      dirty = True
    elif color is not None:
      self.color = color
      dirty = True

    if not dirty and not self._dirty:
      return

    self._dirty = False
    
    step = (2.0 * math.pi * self.spatial_freq) / self.num_leds
    lut = self._gamma_lut

    if self.hue_spread == 0.0 and self.wave_hue_shift == 0.0:
      # Fast single-color path (zero per-pixel HSV math)
      r_base, g_base, b_base = self.color
      for i in range(self.num_leds):
        phase = (i * step) - self.time_shift
        bright = self.brightness_at(phase)
        self.np[i] = (
            lut[(r_base * bright + 255) >> 8],
            lut[(g_base * bright + 255) >> 8],
            lut[(b_base * bright + 255) >> 8],
        )
    else:
      # Per-pixel gradient path (supports spatial spread, wave-coupled shift, or both)
      hue_step = self.hue_spread / self.num_leds
      wave_shift = self.wave_hue_shift
      base_h = self._hue
      sat = self._sat
      val = self._val
      hsv_to_rgb = self.hsv_to_rgb

      for i in range(self.num_leds):
        phase = (i * step) - self.time_shift
        norm, bright = self._wave_sample(phase)
        pix_hue = base_h + (i * hue_step) + (norm * wave_shift)
        r_pix, g_pix, b_pix = hsv_to_rgb(pix_hue, sat, val)
        self.np[i] = (
            lut[(r_pix * bright + 255) >> 8],
            lut[(g_pix * bright + 255) >> 8],
            lut[(b_pix * bright + 255) >> 8],
        )

    self.np.write()

  async def run(self, speed=3.0):
    """Non-blocking asyncio render loop that ticks attached modulators at self.fps.
        Args:
            speed (float | None): Initial wave travel speed in radians/second.
                - Positive (e.g., 3.0): Moves forward along the strip.
                - 0.0: Stationary wave (modulators like LFOs still animate).
                - Negative (e.g., -3.0): Moves backward along the strip.
                - None: Keeps whatever self.speed is currently set to.
    """
    if speed is not None:
        self.speed = float(speed)
    self._running = True
    self._dirty = True
    frame_ms = max(1, int(1000 / self.fps))
    last_ms = time.ticks_ms()

    while self._running:
      frame_start = time.ticks_ms()
      dt = time.ticks_diff(frame_start, last_ms) / 1000.0
      last_ms = frame_start

      #self.time_shift = (self.time_shift + self.speed * dt) % TWO_PI
      if self.speed != 0.0:
        new_shift = (self.time_shift + self.speed * dt) % TWO_PI
        if new_shift != self.time_shift:
          self.time_shift = new_shift
          self._dirty = True
      
      # Evaluate all attached modulators and pass as kwargs to update()
      if self._modulators:
        mod_updates = {
            param: mod.tick(dt) for param, mod in self._modulators.items()
        }
        self.update(**mod_updates)
      elif self._dirty:
        self.update()

      elapsed_ms = time.ticks_diff(time.ticks_ms(), frame_start)
      await asyncio.sleep_ms(max(1, frame_ms - elapsed_ms))

  def step_frame(self, dt):
    """Advance one frame by `dt` seconds without spawning a separate task."""
    if not self._running:
      return

    if self.speed != 0.0:
      new_shift = (self.time_shift + self.speed * dt) % TWO_PI
      if new_shift != self.time_shift:
        self.time_shift = new_shift
        self._dirty = True

      if self._modulators:
        mod_updates = {
          param: mod.tick(dt) for param, mod in self._modulators.items()
        }
        self.update(**mod_updates)
      elif self._dirty:
        self.update()

  def stop(self):
    """Halt the run() loop, wait for WS2812B latch reset, and turn all LEDs off."""
    self._running = False
    time.sleep_ms(5)  # Allow any interrupted WS2812B frame to latch/reset
    self.np.fill((0, 0, 0))
    self.np.write()
  
  def blend_hsv(self, hsv, amount=0.5, apply=True):
    """Blend current HSV toward a target (H, S, V) along the shortest hue arc.

        Args:
            hsv (tuple[float, float, float]): Target (H, S, V) values.
            amount (float): Blend factor from 0.0 (keep current) to 1.0 (snap to target).
            apply (bool): If True, immediately updates the strip via `self.update(hsv=...)`.

        Returns:
            tuple[float, float, float]: The resulting blended (H, S, V) tuple.
    """
    t = max(0.0, min(1.0, float(amount)))
    target_h, target_s, target_v = self._normalize_hsv(*hsv)

    hue_delta = ((target_h - self._hue + 0.5) % 1.0) - 0.5
    blended_h = (self._hue + hue_delta * t) % 1.0
    blended_s = max(0.0, min(1.0, self._sat + (target_s - self._sat) * t))
    blended_v = max(0.0, min(1.0, self._val + (target_v - self._val) * t))

    merged = (blended_h, blended_s, blended_v)
    if apply:
      self.update(hsv=merged)
    return merged
