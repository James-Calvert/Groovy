from scipy.signal import butter, sosfilt
from . import config
import numpy as np

class Follower:
    """Adaptive 0-1 normaliser: an attack-limited peak that slowly forgets."""
    def __init__(self, half_life_s=config.PEAK_HALF_LIFE_S, growth=config.PEAK_GROWTH, floor=config.PEAK_FLOOR):
        self.peak, self.floor, self.growth = floor, floor, growth
        self.decay = 0.5 ** (config.CHUNK_S / half_life_s)

    def __call__(self, x):
        p = max(self.peak * self.decay, self.floor)
        if x > p:
            p = min(x, p * self.growth)
        self.peak = p
        return min(x / p, 1.0)


class StreamFilter:
    """Butterworth filter that keeps its state between chunks (no click at each chunk edge)."""
    def __init__(self, sos):
        self.sos = sos
        self.zi = np.zeros((sos.shape[0], 2))

    def __call__(self, x):
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y.astype(np.float32)


def fold_bpm(b):
    lo, hi = config.BPM_RANGE
    while b < lo:
        b *= 2
    while b >= hi:
        b /= 2
    return b


def led_centroid_knobs(c):
    """Crossfade three knobs along the centroid"""
    a0, a1, a2 = config.LED_CENTROID_ANCHORS
    lo, hi = config.LED_KNOB_RANGE
    span = hi - lo
    c = min(max(c, a0), a2) # Limit c to [a0, a2] range
    knobs = [0.0, 0.0, 0.0]
    if c < a1:
        seg, t = 0, (c - a0) / (a1 - a0)
    else:
        seg, t = 1, (c - a1) / (a2 - a1)
    knobs[seg] = hi - span * t
    knobs[seg + 1] = lo + span * t
    return knobs