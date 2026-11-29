"""Summarise balcony runs of victory-amd: python -I summ.py [--from 120 --to 220] [--csv] runs/<name>.log ...

Per-frame times: gaps between `victory_gpu::frame ... present` debug events (window [from, to] s after
the run's start stamp). avg FPS = frames / seconds spanned; 1% / 0.1% low = frames / seconds of the
slowest 1% / 0.1% of frames (1000 / their mean ms). The other figures are medians of the runtime's 1-s
stats line (logged every 5 s) and of the card-clock line, world seconds only (draws/frame >= 100).
Pipelines made in the window: the cumulative `made=` of the pipeline library / make lines, last value
inside the window minus the last value before it. --csv writes runs/<name>.frames.csv (t_s, frame_ms).
"""
import datetime as dt, re, statistics as st, sys

args = sys.argv[1:]
lo, hi, write_csv = 120.0, 220.0, False
if "--from" in args:
    i = args.index("--from"); lo = float(args[i + 1]); del args[i:i + 2]
if "--to" in args:
    i = args.index("--to"); hi = float(args[i + 1]); del args[i:i + 2]
if "--csv" in args:
    args.remove("--csv"); write_csv = True

ANSI = re.compile(r"\x1b\[[0-9;]*m")
TS = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+)Z")
STAT = re.compile(
    r"([\d.]+) fps, ([\d.]+) ms/frame \(([\d.]+) preparing: copies ([\d.]+) ms ([\d.]+) MB, textures ([\d.]+) ms ([\d.]+) MB; "
    r"([\d.]+) on the GPU; ([\d.]+) copying back ([\d.]+) MB\), (\d+) draws/frame.*?heap buffers ([\d.]+) passes ([\d.]+) ms")
BUSY = re.compile(r"the card about (\d+)% busy")
SHOWN = re.compile(r"frames rendered and frames shown.*?real=([\d.]+) presented=([\d.]+)")
STOOD = re.compile(r"the submitting thread stood waiting for the card ([\d.]+) ms")
MADE = re.compile(r"victory_gpu::pipeline::(?:library|make): host pipeline(?:s all made| library saved).*? made=(\d+)")


def stamp(s):
    return dt.datetime.fromisoformat(s[:26])


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * q))] if xs else float("nan")


def low(gaps, share):
    worst = sorted(gaps, reverse=True)[:max(1, int(len(gaps) * share))]
    return 1000.0 / st.mean(worst)


for path in args:
    start = stamp(open(path.replace(".log", ".start"), encoding="utf-8-sig").read().strip()[:26])
    presents, stats, busy, stood, shown = [], [], [], [], []
    lost, made_before, made_in = [], 0, None
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = ANSI.sub("", raw)
        m = TS.match(line)
        if not m:
            continue
        t = (stamp(m.group(1)) - start).total_seconds()
        if "887A0005" in line or "887A0006" in line or "887A0001" in line or "device removed" in line.lower():
            lost.append((round(t), line.strip()[:200]))
        if (mm := MADE.search(line)):
            if t < lo:
                made_before = int(mm.group(1))
            elif t <= hi:
                made_in = int(mm.group(1))
        if not (lo <= t <= hi):
            continue
        if "victory_gpu::frame:" in line and "present" in line:
            presents.append(t)
        elif (s := STAT.search(line)):
            stats.append([float(x) for x in s.groups()])
        elif (sh := SHOWN.search(line)):
            shown.append(float(sh.group(2)))
        elif (b := BUSY.search(line)):
            busy.append(float(b.group(1)))
            if (w := STOOD.search(line)):
                stood.append(float(w.group(1)))
    world = [s for s in stats if s[10] >= 100]
    gaps = [(b - a) * 1000 for a, b in zip(presents, presents[1:])]
    made = "n/a (no line in window)" if made_in is None else made_in - made_before
    if write_csv and gaps:
        with open(path.replace(".log", ".frames.csv"), "w", encoding="utf-8") as f:
            f.write("t_s,frame_ms\n")
            for t, g in zip(presents[1:], gaps):
                f.write(f"{t:.4f},{g:.3f}\n")
    if not world or not gaps:
        print(f"{path}: no world stats in {lo}-{hi} s ({len(stats)} stats lines); lost={lost[:2]}")
        continue
    fps = len(gaps) / (presents[-1] - presents[0])
    med = lambda i: st.median(s[i] for s in world)
    print(f"{path}: frames {len(gaps)} frame {st.median(gaps):.1f} p90 {pct(gaps, .9):.1f} "
          f"| fps {fps:.2f} shown {st.median(shown) if shown else float('nan'):.1f} 1%low {low(gaps, .01):.2f} 0.1%low {low(gaps, .001):.2f} "
          f"| stat lines {len(world)}/{len(stats)} ms {med(1):.1f} prep {med(2):.1f} copies {med(3):.1f} "
          f"tex {med(5):.1f} gpuwait {med(7):.1f} copyback {med(8):.1f} heap {med(12):.1f} ({med(11):.1f} passes) "
          f"draws {med(10):.0f} | card busy {st.median(busy) if busy else float('nan'):.0f}% "
          f"stood {st.median(stood) if stood else float('nan'):.1f} | pipelines made in window {made} | lost={lost[:1]}")
