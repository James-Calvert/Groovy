import queue, time
from . import audio, config

def ask(prompt, default, cast=str):
    while True:
        raw = input(f"{prompt} [{default}]: ").strip()
        if not raw:
            return default
        try:
            return cast(raw)
        except ValueError:
            print("Invalid input, try again")

def get_user_info():
    while True:
        lo = ask("Lowest BPM", config.BPM_RANGE[0], int)
        hi = ask("Highest BPM", config.BPM_RANGE[1], int)
        if hi >= 2 * lo:
            break
        print(f"Highest BPM must be at least double the lowest (>= {2 * lo})")
    config.BPM_RANGE = (lo, hi)

    config.INPUT_GAIN = ask("Input gain", config.INPUT_GAIN, float)
    config.DEVICE = ask("Device index or name", config.DEVICE,
                 lambda s: int(s) if s.isdigit() else s)

def analysis_loop(analyzer):
    n, last_err = 0, None
    while not audio.stop.is_set():
        try:
            chunk = audio.audio_q.get(timeout=0.2)
        except queue.Empty:
            continue
        if len(chunk) != config.CHUNK:
            continue
        n += 1
        t0 = time.perf_counter()
        try:
            analyzer.process(chunk, n)
        except Exception as e:                       # never let one bad chunk kill the thread
            if repr(e) != last_err:
                print(f"[analysis error] {e!r}")
                last_err = repr(e)
        dt = (time.perf_counter() - t0) * 1000
        audio.stats["n"] += 1
        audio.stats["sum"] += dt
        audio.stats["max"] = max(audio.stats["max"], dt)


def slow_loop(analyzer):
    last_err = None
    while not audio.stop.wait(config.SLOW_TICK_S):
        try:
            analyzer.slow_tick()
        except Exception as e:
            if repr(e) != last_err:
                print(f"[slow analysis error] {e!r}")
                last_err = repr(e)


def print_status(analyzer):
    n = max(audio.stats["n"], 1)
    print(f"proc avg {audio.stats['sum'] / n:5.1f} ms  max {audio.stats['max']:5.1f} ms "
          f"(budget {config.CHUNK_S * 1000:.1f}) | dropped {audio.stats['dropped']}  overruns {audio.stats['overruns']} | "
          f"vol {analyzer.last_rms:.3f}  bpm {analyzer.bpm:5.1f}  key {analyzer.key}  note {analyzer.note}")
    audio.stats.update(n=0, sum=0.0, max=0.0, dropped=0, overruns=0)