import numpy as np

# ---- Audio input ----
SAMPLE_RATE = 44100
CHUNK       = 1024            # samples per callback (23.2 ms)
DEVICE      = 1               # index, or a name substring e.g. "USB Audio CODEC"; None = system default
NOISE_GATE  = 0.01            # RMS below this = silence, analysis is skipped
QUEUE_DEPTH = 8               # chunks buffered between callback and analysis (~185 ms)
INPUT_GAIN = 1.0

# ---- OSC ----
OSC_TARGETS = [("192.168.178.63", 8012), ("192.168.178.42", 8012)]     
OSC_BUNDLE  = False           # True = one UDP packet per chunk instead of ~20 (faster on the Pi,
                              # but the receiver must understand OSC bundles)

ADDR = {
    "bass": "/bass", "lower_mid": "/lower_mid", "mid": "/mid", "upper_mid": "/mid/upper",
    "presence": "/presence", "air": "/air",
    "volume": "/volume", "level": "/level", "intensity": "/intensity",
    "centroid": "/centroid", "flux": "/flux", "flatness": "/flatness",
    "kick": "/kick", "beat": "/beat", "beat_phase": "/beat_phase", "onsets": "/onsets",
    "bpm": "/bpm", "note": "/Note", "key": "/key",
}

# ---- Frequency bands ----
BAND_NAMES    = ("bass", "lower_mid", "mid", "upper_mid", "presence", "air")
BAND_EDGES_HZ = (20, 250, 400, 2000, 4000, 8000, 20000)      # one more edge than names

# ---- Adaptive normalisation (shared by bands, level, flux) ----
PEAK_HALF_LIFE_S = 10.0       # how fast the remembered "loudest recent value" fades
PEAK_GROWTH      = 1.1        # max growth of that peak per chunk (stops one spike wrecking the scale)
PEAK_FLOOR       = 1.0        # normaliser never scales below this, so noise can't fill the range

# ---- Spectral centroid ----
CENTROID_ALPHA = 0.15         # smoothing per chunk (1.0 = raw, lower = smoother)

# ---- BPM ----
BPM_RANGE         = (90, 200) # readings are doubled/halved into this range (Hip-Hop: 70-100, House: 120 - 130, Techno: 125-150, Hard Techno: 140-160, D&B: 170-180, Hardcore: 160-200+)
BPM_CONFIDENCE    = 0.2       # ignore aubio readings below this confidence
BPM_HIST_LEN      = 5         # readings kept
BPM_STABILITY_TOL = 0.06      # only accept a new BPM when the history agrees within 6%

# ---- Kick / transient detection ----
KICK_LOW_HZ    = 275          # low-pass for deep kicks
KICK_HIGH_BAND = (300, 8000)  # band-pass for high/clicky kicks
KICK_THRESHOLD = 0.3          # lower = more sensitive
KICK_EFFECT    = "fade"       # key of KICK_EFFECTS
KICK_EFFECTS   = {            # (value sent on the kick chunk, decay applied every chunk after)
    "flash": (1.0, 0.0),      # 1 for one chunk, then 0
    "fade":  (0.6, 0.55),     # (peak, decay)
}

# ---- Intensity (build / drop) ----
INTENSITY_SHORT_S = 0.5
INTENSITY_LONG_S  = 10.0

# ---- Note + key (slow thread) ----
ENABLE_KEY        = True
CHROMA_N          = 8192      # analysis window: 186 ms, 5.4 Hz bins
CHROMA_RANGE_HZ   = (130, 2100)
SLOW_TICK_S       = 0.25
KEY_SWITCH_MARGIN = 0.5       # new key must beat the current one by this much 
KEY_MIN_TICKS     = 8         # ~2 s of audio before the first key is reported

# ---- LED panel: centroid -> three colour knobs ----
LED_CENTROID_MAPPING = True
LED_KNOB_ADDRS       = ("/low_centroid", "/med_centroid", "/high_centroid")
LED_CENTROID_ANCHORS = (750, 2500, 4000)    # Hz where knob 1 / 2 / 3 is at full  (was: 500/2500/4000) 
LED_KNOB_RANGE       = (0.2, 1.0)           # (floor of the fading knob, peak)

STATUS_EVERY_SEC = 2.0        # 0 = no status line

# ============================================================
# Constants derived from config
# ============================================================
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Krumhansl-Schmuckler key profiles, z-scored; row i = profile with tonic moved to note i
_maj = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_min = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_maj = (_maj - _maj.mean()) / _maj.std()
_min = (_min - _min.mean()) / _min.std()
KEY_PROFILES = np.array([np.roll(_maj, i) for i in range(12)] +
                        [np.roll(_min, i) for i in range(12)])      # 24 x 12

CHUNK_RATE_KEYS = BAND_NAMES + ("volume", "level", "intensity", "flux", "flatness",
                                "kick", "beat", "beat_phase", "onsets")
assert BPM_RANGE[1] >= 2 * BPM_RANGE[0], "BPM_RANGE must span at least one octave"
CHUNK_S = CHUNK / SAMPLE_RATE