from scipy.fft import rfft, rfftfreq
import numpy as np
from . import config, dsp
import aubio, threading
from collections import deque

class Analyzer:
    def __init__(self, out):
        self.out = out

        # --- FFT / bands ---
        self.freqs = rfftfreq(config.CHUNK, 1.0 / config.SAMPLE_RATE).astype(np.float32)
        self.window = np.hanning(config.CHUNK).astype(np.float32)
        self.fft_in = np.zeros(config.CHUNK, dtype=np.float32)
        self.band_idx = np.searchsorted(self.freqs, config.BAND_EDGES_HZ)
        self.band_counts = np.diff(self.band_idx).astype(np.float32)
        assert (self.band_counts > 0).all(), "a band has no FFT bins; widen it or raise CHUNK"
        self.band_norm = [dsp.Follower() for _ in config.BAND_NAMES]
        self.flux_norm = dsp.Follower()
        self.level_norm = dsp.Follower(floor=config.NOISE_GATE)
        self.prev_log = None
        self.centroid = None

        # --- loudness envelopes ---
        self.e_short = self.e_long = None
        self.a_short = 1 - np.exp(-config.CHUNK_S / config.INTENSITY_SHORT_S)
        self.a_long = 1 - np.exp(-config.CHUNK_S / config.INTENSITY_LONG_S)

        # --- aubio ---
        self.tempo = aubio.tempo("default", config.CHUNK * 2, config.CHUNK, config.SAMPLE_RATE)           # BPM + beat grid (full mix)
        self.kick_tempo = aubio.tempo("default", config.CHUNK * 2, config.CHUNK, config.SAMPLE_RATE)      # deep kicks
        self.kick_tempo.set_threshold(config.KICK_THRESHOLD)
        self.transient = aubio.onset("specdiff", config.CHUNK * 2, config.CHUNK, config.SAMPLE_RATE)      # high/clicky kicks + onsets
        self.transient.set_threshold(config.KICK_THRESHOLD)
        self.kick_lp = dsp.StreamFilter(dsp.butter(4, config.KICK_LOW_HZ, btype="low", fs=config.SAMPLE_RATE, output="sos"))
        self.kick_bp = dsp.StreamFilter(dsp.butter(4, list(config.KICK_HIGH_BAND), btype="band", fs=config.SAMPLE_RATE, output="sos"))

        # --- rhythm state ---
        self.bpm = 0.0
        self.bpm_hist = []
        self.last_beat_t = None
        self.kick_env = 0.0
        self.onsets = deque()

        # --- slow thread state (note / key) ---
        self.ring = np.zeros(config.CHROMA_N, dtype=np.float32)
        self.ring_lock = threading.Lock()
        f = rfftfreq(config.CHROMA_N, 1.0 / config.SAMPLE_RATE)
        self.ch_mask = (f >= config.CHROMA_RANGE_HZ[0]) & (f <= config.CHROMA_RANGE_HZ[1])
        self.ch_pc = np.round(69 + 12 * np.log2(f[self.ch_mask] / 440.0)).astype(int) % 12
        self.ch_win = np.hanning(config.CHROMA_N).astype(np.float32)
        self.chroma_fast = np.zeros(12)
        self.chroma_slow = np.zeros(12)
        self.ticks = 0
        self.key_idx = None
        self.note = "NA"
        self.key = "NA"

        # --- misc ---
        self.silent = False
        self.last_rms = 0.0
        self.slow_sent = {}

    # ---------- send values only when they change (plus a 1 s refresh) ----------
    def _slow(self, items, addr, val, t):
        prev = self.slow_sent.get(addr)
        if prev is None or prev[0] != val or t - prev[1] > 1.0:
            items.append((addr, val))
            self.slow_sent[addr] = (val, t)

    # ---------- per-chunk analysis (analysis thread) ----------
    def process(self, chunk, n):
        t = n * config.CHUNK_S
        rms = float(np.sqrt(np.dot(chunk, chunk) / config.CHUNK))
        self.last_rms = rms

        # Keep the long window for note/key fed
        with self.ring_lock:
            self.ring[:-config.CHUNK] = self.ring[config.CHUNK:]
            self.ring[-config.CHUNK:] = chunk

        # ---- Noise gate: send one zero frame on entering silence, then wait ----
        if rms < config.NOISE_GATE:
            if not self.silent:
                self.silent = True
                self.kick_env = 0.0
                self.onsets.clear()
                self.out.send_frame([(config.ADDR[k], 0.0) for k in config.CHUNK_RATE_KEYS])
            return
        self.silent = False

        # ---- Spectrum ----
        np.multiply(chunk, self.window, out=self.fft_in)
        mag = np.abs(rfft(self.fft_in))
        mag[0] = 0.0                                   # drop DC

        # ---- Frequency bands (mean magnitude per band, adaptively normalised) ----
        sums = np.add.reduceat(mag[:self.band_idx[-1]], self.band_idx[:-1])
        means = (sums / self.band_counts).tolist()
        bands = [f(v) for f, v in zip(self.band_norm, means)]

        # ---- Spectral centroid (smoothed) ----
        c_raw = float(np.dot(self.freqs, mag)) / (float(mag.sum()) + 1e-8)
        self.centroid = c_raw if self.centroid is None else self.centroid + config.CENTROID_ALPHA * (c_raw - self.centroid)

        # ---- Spectral flux (positive change in log spectrum) ----
        log_mag = np.log1p(mag)
        if self.prev_log is None:
            self.prev_log = log_mag
        flux = float(np.maximum(log_mag - self.prev_log, 0.0).sum())
        self.prev_log = log_mag
        flux_n = self.flux_norm(flux)

        # ---- Spectral flatness (tonal 0 -> noisy 1) ----
        spec = mag[1:] + 1e-6
        flatness = float(np.exp(np.mean(np.log(spec))) / np.mean(spec))

        # ---- Loudness: normalised level + build/drop intensity ----
        level = self.level_norm(rms)
        if self.e_short is None:
            self.e_short = self.e_long = rms
        self.e_short += self.a_short * (rms - self.e_short)
        self.e_long += self.a_long * (rms - self.e_long)
        intensity = min(self.e_short / (self.e_long + 1e-6), 2.0) / 2.0

        # ---- BPM + beat grid (full mix) ----
        beat = self.tempo(chunk)[0] > 0
        raw_bpm = float(self.tempo.get_bpm())
        if raw_bpm > 0 and float(self.tempo.get_confidence()) >= config.BPM_CONFIDENCE:
            self.bpm_hist.append(dsp.fold_bpm(raw_bpm))
            if len(self.bpm_hist) > config.BPM_HIST_LEN:
                self.bpm_hist.pop(0)
            if len(self.bpm_hist) == config.BPM_HIST_LEN:
                h = np.array(self.bpm_hist)
                if h.std() / (h.mean() + 1e-8) <= config.BPM_STABILITY_TOL:
                    self.bpm = float(np.median(h))
        if beat:
            self.last_beat_t = t
        if self.bpm > 0 and self.last_beat_t is not None:
            phase = ((t - self.last_beat_t) / (60.0 / self.bpm)) % 1.0
        else:
            phase = 0.0

        # ---- Kick: deep (low-passed tempo) OR high (band-passed onset) ----
        kick_low = self.kick_tempo(self.kick_lp(chunk))[0] > 0
        kick_high = self.transient(self.kick_bp(chunk))[0] > 0
        peak, decay = config.KICK_EFFECTS[config.KICK_EFFECT]
        if kick_low or kick_high:
            self.kick_env = peak
        else:
            self.kick_env = self.kick_env * decay if self.kick_env > 0.02 else 0.0

        # ---- Onsets per second ----
        if kick_high:
            self.onsets.append(t)
        while self.onsets and t - self.onsets[0] > 1.0:
            self.onsets.popleft()

        # ---- OSC ----
        items = [(config.ADDR[name], float(v)) for name, v in zip(config.BAND_NAMES, bands)]
        items += [
            (config.ADDR["volume"], rms),
            (config.ADDR["level"], level),
            (config.ADDR["intensity"], float(intensity)),
            (config.ADDR["centroid"], float(self.centroid)),
            (config.ADDR["flux"], flux_n),
            (config.ADDR["flatness"], min(flatness, 1.0)),
            (config.ADDR["kick"], float(self.kick_env)),
            (config.ADDR["beat"], 1.0 if beat else 0.0),
            (config.ADDR["beat_phase"], float(phase)),
            (config.ADDR["onsets"], float(len(self.onsets))),
        ]
        self._slow(items, config.ADDR["bpm"], float(self.bpm), t)
        self._slow(items, config.ADDR["note"], self.note, t)
        self._slow(items, config.ADDR["key"], self.key, t)
        if config.LED_CENTROID_MAPPING:
            items += list(zip(config.LED_KNOB_ADDRS, (float(k) for k in dsp.led_centroid_knobs(self.centroid))))
        self.out.send_frame(items)

    # ---------- slow analysis: note + key (slow thread) ----------
    def slow_tick(self):
        if self.silent:
            return
        with self.ring_lock:
            audio = self.ring.copy()
        mag = np.abs(rfft(audio * self.ch_win))[self.ch_mask]
        chroma = np.bincount(self.ch_pc, weights=np.sqrt(mag), minlength=12)
        total = chroma.sum()
        if total <= 0:
            return
        chroma /= total
        self.chroma_fast = 0.7 * self.chroma_fast + 0.3 * chroma      # ~0.7 s memory -> note
        self.chroma_slow = 0.97 * self.chroma_slow + 0.03 * chroma    # ~8 s memory -> key
        self.ticks += 1
        self.note = config.NOTES[int(np.argmax(self.chroma_fast))]

        if config.ENABLE_KEY and self.ticks >= config.KEY_MIN_TICKS:
            z = (self.chroma_slow - self.chroma_slow.mean()) / (self.chroma_slow.std() + 1e-8)
            scores = config.KEY_PROFILES @ z
            best = int(np.argmax(scores))
            if self.key_idx is None or scores[best] > scores[self.key_idx] + config.KEY_SWITCH_MARGIN:
                self.key_idx = best
            i = self.key_idx
            self.key = f"{config.NOTES[i]} Major" if i < 12 else f"{config.NOTES[i - 12]} Minor"