# Retail Game on a Radeon RX 9070 XT + Ryzen 7 9800X3D: the balcony benchmark

Measured on 2026-11-29 on the runtime in `fork/` (this repository at `09de567`), on one PC (below), at one fixed
place in the game. The machine is a 16 GB RDNA 4 card. **The runtime as it stood could not be fully warmed on
it:** after `victory warm` made every pipeline, every start crashed inside AMD's shader compiler. Two shader fixes
from sibling forks, now in `fork/` on this branch, make it run (see [The tweaks it needs](#the-tweaks-it-needs)).

## Results at a glance

Median of 5 timed runs each, every one fully warmed. All use the fixed runtime, Series S, display mode 1280x720,
and the 100 s window described under [How it was measured](#how-it-was-measured).

| mode | FPS rendered | FPS shown | 1% low | 0.1% low | frame time (median) | p90 | GPU busy |
|---|---|---|---|---|---|---|---|
| no FSR, no ray tracing | 17.30 | – | 9.90 | 5.99 | 56.4 ms | 64.2 ms | 38 % |
| **FSR 4.1.2 + frame generation** ("Optimized") | **19.14** | **36.2** | 9.55 | 5.26 | **51.2 ms** | 63.2 ms | 45 % |
| FSR + frame generation + ray tracing | 16.92 | 30.7 | 9.05 | 5.23 | 57.8 ms | 72.1 ms | 79 % |
| ray tracing, no FSR | 14.29 | – | 7.87 | 4.95 | 68.3 ms | 83.9 ms | 63 % |

- The frame is limited by the CPU in every mode but the last. The submitting thread spends 41-51 ms of each frame
  preparing work and never waits for the card.
- With ray tracing and no FSR, the thread waits for the card 8.8 ms a frame (the median).
- FPS shown is not twice FPS rendered: the title's own 30 FPS frame interval paces the generated frames.

Per-run numbers, CPU-side breakdowns and how the modes compare: [Results](#results).

## The PC

| | |
|---|---|
| CPU | AMD Ryzen 7 9800X3D, 8 cores, **SMT off** (Windows sees 8 logical processors) |
| GPU | AMD Radeon RX 9070 XT, 16 GB (RDNA 4); the CPU's integrated Radeon graphics is also present |
| GPU driver | 32.0.32029.2010 |
| Resizable BAR | on (the log says `card memory the CPU maps supported=true`; the windows of title memory go to the card, `windows_bar_mb=4096`) |
| RAM | 32 GB (2 × 16 GB), 5200 MT/s |
| Motherboard | Gigabyte B850 EAGLE WIFI6E, BIOS F6 |
| OS | Windows 11 Pro 10.0.26300 |
| Page file | 7 GB on `C:` (commit limit 39 GB) |
| Display | the presented picture is 1920x1080 (two planes composed) |
| Toolchain | Rust 1.98.1 (pinned in `fork/rust-toolchain.toml`), MSVC build tools |

## Where in the game

All runs use one save and one spot, so every run sees the same scene.

- **The save:** the morning save at the lead's house, slot file `SARC0015`. The title has no Continue/Load menu; it
  boots into the newest save. The save is restored from a backup before every run, so each run starts identically.
- **The route:** two scripted presses, `VICTORY_KEYS=20:Enter,26:Enter` (Enter at 20 s and at 26 s after launch).
  No other input follows.
- **The spot:** the lead stands on **the house's wooden balcony, looking out over the sea and the islands**, in
  the open world. The world appears 55-85 s after launch. After about a minute the title's idle camera starts
  slowly moving around the house. No cutscene comes in 4 minutes. See [`screenshots/`](screenshots/).
- **The measured window:** 120-220 s after launch, world frames only.

| no FSR | FSR | FSR + ray tracing | ray tracing, no FSR |
|---|---|---|---|
| ![](screenshots/fixed-noFSR-frame2500.png) | ![](screenshots/fixed-FSR-frame3000.png) | ![](screenshots/fixed-FSR-RT-frame3000.png) | ![](screenshots/fixed-RT-noFSR-frame2500.png) |

The frames differ because the idle camera moves. With ray tracing, the house and the deck get the title's own
indirect light; without it they are flat (`VICTORY_AMBIENT=constant:0.4` stands in).

## The tweaks it needs

### 1. Two shader fixes for RDNA 4 (in `fork/` on this branch)

**The problem.** On this card the driver's shader compiler (`amdxc64.dll`) crashes with an access violation at
`amdxc64.dll+0x861b9f` ("read 0x8") on some compute pipelines. In stock `fork/`:
- `victory warm` made 81,734 of 81,804 pipelines; **70 of its child processes ended with `0xc0000005`**
  ([`results/00-build-shaders-warm/warm-bad-stock.txt`](results/00-build-shaders-warm/warm-bad-stock.txt)).
- After that warm, **every start of the title crashed within 2-3 s** (5 of 5 tries), while the pipelines it
  starts early were being made.
- Before any full warm, 1 run in 6 crashed the same way, mid-run.

Both fixes address size queries (`getDimensions`) of buffers, which this compiler crashes on:

| patch | from | what it does |
|---|---|---|
| [`0001-size-query-not-reused`](patches/0001-size-query-not-reused-a-publier-f962387.patch) | Belobug/VIctory-Belobug-AMD `a-publier` **f962387** (PR #324, alexdeliu) | The translator's clean-up pass (REUSE) no longer lets one `getDimensions` stand in for an equal one below it. One line in `crates/victory-shader/src/emit/bitcode/opt.rs`. |
| [`0002-slot-record-counts`](patches/0002-slot-record-counts-port-of-linux-perf-5ebb36c.patch) | zocram4cc/victory-linux-perf **5ebb36c** (tightfall, after Belobug 1503444b) | Shaders read a heap-picked buffer's record count from the runtime's table by heap slot instead of a size query. `VICTORY_SLOT_COUNTS=0` turns it off. |

What each fix changed on this machine:

| runtime | `victory warm` | start after the full warm |
|---|---|---|
| stock | 70 compiler crashes | crashes in 2-3 s, every time |
| + 0001 only | 4 compiler crashes | still crashes in about 2 s |
| + 0001 + 0002 | **0 crashes, 83,577 made** | **runs: 0 crashes in 30 runs since** (20 timed, 10 warm-up) |

How 0002 was ported:
- Its `lower.rs` part applied with offsets. Upstream's first hunk was left out: it pastes stray code into the
  module's doc comment.
- This tree's stride table has no view-address half, unlike linux-perf's, so the record counts start right after
  the strides: `SLOT_COUNTS_AT = SLOT_STRIDES_COUNT`, and the table doubles to `SLOT_STRIDES_BYTES`.
- Every writer of a slot writes its count: the put, `make_at`, `make_listed`, and `raw_at`/`raw_uav_at`
  (`elements × 4`); clears write 0.
- The switch is part of the shader cache key (through `host_settings()`), as in linux-perf.
- Upstream's two test hunks (`size_tests.rs`, `waterfall_tests.rs`, which feed the console's counts into the
  test harness) are ported too.

**Tests on this machine** (`cargo test --locked --release -p victory-shader --lib`; the suite runs shaders on the
real card):

| tree | result |
|---|---|
| stock `fork/` at 09de567 | **the test process dies** with `0xc0000005` at `size_tests::the_record_count_of_a_structured_buffer_read_by_index`: the same compiler crash, in the case 5ebb36c is about |
| with 0001 + 0002 | **280 passed, 1 failed**, 4 ignored |

**The one failure is a real side effect**, not only a test to update.
- Which test: `valu_tests::typed_d16_table_uav_roundtrip_uint_sint_and_float` asserts that "table-only shader
  must not trigger the bindless SLOT_STRIDES sweep".
- What happens: with 0002, a buffer picked from a descriptor table reads its record count from the `SLOT_STRIDES`
  table. So a table-only shader now binds it, and this tree then runs its full heap buffer sweep for it.
- In the logs: the fixed runs show `heap buffers 2.0 passes` a frame against `1.0` on stock, and heap time
  14.3 ms against 12.8 ms, inside the noise; the whole frame is unchanged.
- Fixing it properly: give the table path its own counts beside `SLOT_TABLE_STRIDES`, or keep tables on the size
  query. The second risks the compiler crash coming back for buffers picked from tables. Left open.

### 2. Warm everything, then check

A pipeline made during play costs a long frame, and a draw whose pipeline is still being made is left out of the
frame. In the stock runs before the full warm, the window still saw 2-28 pipelines made, and the 1% lows of those
runs ranged from 6.1 to 11.1 FPS. The loop that gets to zero:

```powershell
cd _gl79
cargo build --locked --profile diag -p victory --features diagnostics
target\diag\victory.exe shaders                 # 25,782 translated; 203 do not translate (a translator limit)
target\diag\victory.exe warm                    # every pipeline the title ever created: ~83,600, 7-16 min here
scripts\play-rx6600.ps1 -Exe <game.exe> -Record # one session at the place you will measure
target\diag\victory.exe warm --used             # what that session met that warm did not know (222 here)
```

Then run once more without `-Record` and check that no pipeline is made in the window. The runtime's
`host pipeline library saved ... made=N` line counts them.

- The shader translation depends on the build: any change to `victory-shader` translates everything again.
- After a crashed warm, `warm-bad.txt` in the cache's `pipelines\` folder lists the pipelines `warm` skips. Move
  it aside to retry them after a fix.

### 3. Settings

- **The repo's own profile, `scripts\play-rx6600.ps1`, unchanged.** That covers relay 2, card buffers auto (2 GiB on
  16 GB), windows in BAR auto (4 GiB), the 4096 KiB window grid, a 24 ms pipeline wait, constant ambient 0.4,
  DRED `light`, and display mode 1280x720.
- **Series S** (`-SeriesS`).
  - Without the FidelityFX folder the script falls back to Series X and warns that Series S "draws a black world".
    On this route the world was drawn fine with `-SeriesS` forced.
  - With `-FidelityFxDir` it is the default, and frame generation comes with it (`VICTORY_FRAMEGEN=1`), plus real
    lists (`VICTORY_THIN=0`).
- **FSR:** AMD FidelityFX SDK v2.4.0 `Kits/FidelityFX/signedbin`, from AMD's GitHub as `launcher/vendor.ps1` names
  it. The upscaler is 4.1.2, signed by AMD. The log confirms it:
  `upscaler context on the host provider="4.1.2" render=[1280, 720] output=[1920, 1080]`.
- **Ray tracing:** `-RayTracing` (`VICTORY_BVH_BUILDER=1`). The log confirms it: `the ray-tracing structure
  builder runs: all of its programs have host pipelines pipelines=53`.
- **Resizable BAR on in the firmware.**

### 4. Memory headroom on 32 GB

A run holds 20.7-21.6 GB private. With the 7 GB page file, the runtime's memory line showed 0.7-1.4 GB left to
commit. That headroom did not turn out to be the crash cause (the fixes were), but it is thin. The fork's README
suggests a fixed 16-32 GB page file on 32 GB machines. It was not changed here.

## How it was measured

- **Build:** `cargo build --locked --profile diag -p victory --features diagnostics` (release code plus
  diagnostics; the scripted keys need the diagnostics).
- **Runner:** [`scripts/run-bench.ps1`](scripts/run-bench.ps1).
  1. Restores the save.
  2. Clears `VICTORY_*` and sets the cache and data folders.
  3. Starts the repo's own `play-rx6600.ps1 -Build diag -Stats` with the mode's switches.
  4. Adds only `VICTORY_KEYS` and a log filter that prints one line per presented frame
     (`VICTORY_LOG=info,victory_gpu::frame=debug`).
  5. After 240 s stops the victory.exe it started, and only that one.
  - Its paths are this machine's: edit them at the top.
- **Summary:** [`scripts/summ.py`](scripts/summ.py) `[--csv] <run>.log ...`, over 120-220 s after launch.
  - Frame time: the gaps between presented frames (real frames; generated frames are not presents of the title).
  - Average FPS: frames ÷ seconds.
  - 1% / 0.1% low: frames ÷ seconds of the slowest 1% / 0.1% of frames.
  - Prep, copies, heap, copy-back and the card's wait: medians of the runtime's own 1-s statistics line
    (`... ms/frame (... preparing: copies ...; ... on the GPU; ... copying back ...) ... heap buffers ...`).
  - GPU busy: the `card's clock` line.
  - FPS shown: the frame generation line's `presented=`.
  - Pipelines made in the window: from `made=` in the pipeline library lines.
- **Runs:** each mode had one untimed recorded warm-up with screenshots, `warm --used`, a check run (0-1
  pipelines made in the window), then 5 timed runs back to back. No screenshots were taken in timed runs.
- **Caches:** separate shader, pipeline and data folders for these runs. The AMD driver's own cache
  (`%LOCALAPPDATA%\AMD\DxcCache`) was left as it was.

## Results

### Per run

<details><summary>no FSR, no ray tracing (fixed runtime)</summary>

| run | FPS | 1% low | 0.1% low | median ms | p90 ms | prep | copies | heap | copy-back | busy | made in window |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed-1 | 17.30 | 10.71 | 7.02 | 56.4 | 64.2 | 48.7 | 15.3 | 14.3 | 10.9 | 38 % | 1 |
| fixed-2 | 17.18 | 9.90 | 5.73 | 57.1 | 64.0 | 48.8 | 14.5 | 13.5 | 11.0 | 38 % | 0 |
| fixed-3 | 17.43 | 10.72 | 7.62 | 56.1 | 63.8 | 48.5 | 13.9 | 15.3 | 12.1 | 39 % | 4 |
| fixed-4 | 16.74 | 9.03 | 4.94 | 58.9 | 65.9 | 48.9 | 15.6 | 8.2 | 11.6 | 38 % | 0 |
| fixed-5 | 17.34 | 9.71 | 5.99 | 56.3 | 64.3 | 48.0 | 14.5 | 15.2 | 11.0 | 38 % | 0 |
| **median** | **17.30** | **9.90** | **5.99** | **56.4** | **64.2** | **48.7** | **14.5** | **14.3** | **11.0** | **38 %** | |
</details>

<details><summary>FSR + frame generation</summary>

| run | FPS | shown | 1% low | 0.1% low | median ms | p90 ms | prep | copies | heap | copy-back | busy |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fsr-1 | 19.14 | 36.8 | 9.88 | 5.26 | 50.8 | 63.2 | 40.6 | 15.1 | 3.4 | 11.5 | 45 % |
| fsr-2 | 19.57 | 37.0 | 9.55 | 5.50 | 49.8 | 62.0 | 40.0 | 14.2 | 2.9 | 10.6 | 46 % |
| fsr-3 | 19.17 | 35.5 | 10.21 | 5.81 | 51.2 | 63.2 | 40.7 | 14.3 | 1.6 | 11.1 | 44 % |
| fsr-4 | 17.97 | 35.3 | 7.84 | 5.06 | 54.7 | 65.5 | 44.6 | 16.0 | 1.8 | 12.8 | 46 % |
| fsr-5 | 18.69 | 36.2 | 8.55 | 3.65 | 52.4 | 64.0 | 41.5 | 15.1 | 3.0 | 12.0 | 45 % |
| **median** | **19.14** | **36.2** | **9.55** | **5.26** | **51.2** | **63.2** | **40.7** | **15.1** | **2.9** | **11.5** | **45 %** |
</details>

<details><summary>FSR + frame generation + ray tracing</summary>

| run | FPS | shown | 1% low | 0.1% low | median ms | p90 ms | prep | copies | heap | copy-back | waits for card | busy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fsrrt-1 | 15.59 | 30.5 | 7.71 | 3.43 | 63.7 | 73.9 | 49.9 | 18.7 | 0.3 | 17.7 | 0.0 | 67 % |
| fsrrt-2 | 16.92 | 30.7 | 9.48 | 6.73 | 56.8 | 72.1 | 41.3 | 16.9 | 0.2 | 14.6 | 0.0 | 79 % |
| fsrrt-3 | 15.71 | 29.0 | 7.92 | 5.23 | 62.1 | 76.5 | 45.6 | 16.8 | 0.6 | 15.6 | 1.1 | 82 % |
| fsrrt-4 | 17.01 | 32.0 | 9.05 | 4.51 | 57.8 | 67.3 | 44.8 | 17.2 | 0.8 | 15.1 | 0.0 | 72 % |
| fsrrt-5 | 17.03 | 30.9 | 9.46 | 6.56 | 56.7 | 70.5 | 42.1 | 16.5 | 0.5 | 14.7 | 0.0 | 79 % |
| **median** | **16.92** | **30.7** | **9.05** | **5.23** | **57.8** | **72.1** | **44.8** | **16.9** | **0.5** | **15.1** | **0.0** | **79 %** |
</details>

<details><summary>ray tracing, no FSR</summary>

| run | FPS | 1% low | 0.1% low | median ms | p90 ms | prep | copies | heap | copy-back | waits for card | busy |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rt-1 | 13.98 | 7.67 | 4.82 | 70.0 | 83.9 | 50.7 | 19.0 | 10.5 | 17.4 | 8.8 | 68 % |
| rt-2 | 12.68 | 7.04 | 5.19 | 78.9 | 91.3 | 39.6 | 15.9 | 11.3 | 17.0 | 24.3 | 72 % |
| rt-3 | 14.50 | 8.07 | 5.69 | 67.8 | 78.0 | 54.1 | 21.1 | 10.5 | 18.4 | 2.0 | 60 % |
| rt-4 | 14.44 | 7.87 | 4.95 | 65.7 | 85.3 | 50.7 | 17.2 | 10.5 | 17.6 | 5.3 | 63 % |
| rt-5 | 14.29 | 8.05 | 4.88 | 68.3 | 83.3 | 51.7 | 18.5 | 11.1 | 17.3 | 10.8 | 61 % |
| **median** | **14.29** | **7.87** | **4.95** | **68.3** | **83.9** | **50.7** | **18.5** | **10.5** | **17.4** | **8.8** | **63 %** |
</details>

<details><summary>stock runtime, before the full warm (not fully warm; for reference)</summary>

| run | FPS | 1% low | 0.1% low | median ms | p90 ms | prep | copies | heap | copy-back | busy | made in window |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base-1 | 16.58 | 6.06 | 2.18 | 58.9 | 66.5 | 48.2 | 15.3 | 11.9 | 11.6 | 39 % | 24 |
| base-2 | crashed at about 117 s (`amdxc64.dll+0x861b9f`) | | | | | | | | | | |
| base-3 | 16.97 | 7.39 | 3.57 | 58.0 | 64.9 | 47.7 | 16.0 | 12.4 | 11.3 | 40 % | 28 |
| base-4 | 17.57 | 10.96 | 7.86 | 55.7 | 62.5 | 48.3 | 14.8 | 14.5 | 10.9 | 38 % | 2 |
| base-5 | 17.19 | 11.10 | 7.08 | 57.0 | 64.8 | 47.8 | 13.6 | 13.2 | 11.7 | 38 % | 3 |
| **median** | **17.08** | **9.18** | **5.33** | **57.5** | **64.9** | **48.0** | **15.1** | **12.8** | **11.5** | **39 %** | |
</details>

Times are in ms. "prep" is the submitting thread's preparing. "copies" is title-memory copies. "heap" is the
heap buffer passes. "copy-back" is what shaders wrote, brought back. "waits for card" is the submitting thread
waiting for the GPU.

### What the numbers say

- **FSR is the fastest mode here.** It saves 5.2 ms a frame against no FSR (56.4 to 51.2), which is beyond the
  ~3 ms spread between runs.
  - The saving is CPU time: prep falls from 48.7 to 40.7 ms, mostly the heap buffer passes (14.3 to 2.9 ms).
  - That is likely because the FSR profile records into real lists (`VICTORY_THIN=0`); not isolated.
  - Rendering is 1280x720 in both modes.
- **Ray tracing costs about 6.6 ms with FSR** (51.2 to 57.8) **and about 12 ms without it** (56.4 to 68.3).
  - With FSR the card is 79 % busy and the frame is still CPU-bound.
  - Without FSR, the submitting thread waits for the card (8.8 ms median, 2-24 ms across runs). Those runs spread
    the most, 65.7-78.9 ms.
- **The two fixes do not change speed.** The fixed runtime without FSR measured 56.4 ms, the stock one before the
  full warm 57.5 ms: inside the noise. What they change is that the runtime can be fully warmed and run.
- **The 1% lows sit at 8-10 FPS in every mode.** Those are frames of about 100-130 ms, not pipeline
  compiles: the window had 0-4 pipeline makes in the fixed runs.

## Files

```
benchmarks/rx9070xt-9800x3d-balcony/
  README.md                this page
  patches/                 the two fixes as diffs against fork/ at 09de567 (already applied to fork/ on this branch)
  scripts/run-bench.ps1    one run of the route (paths are this machine's)
  scripts/summ.py          the summary of runs; --csv writes per-frame CSVs
  screenshots/             one frame per mode, taken by the runtime during a warm-up
  results/<test>/          per-frame CSVs of every timed run (t_s, frame_ms), summary.txt, summary-warmups.txt
  logs/<test>.zip          every run's full log (.log runtime, .log.out the script's output, .start launch time)
```

| test | what it is |
|---|---|
| `00-build-shaders-warm` | build log, every shader translation and `warm` log, and the lists of pipelines that crashed the compiler |
| `01-stock-noFSR-before-full-warm` | the stock runtime: a warm-up, then 5 timed runs (one crashed) |
| `02-stock-after-full-warm-crashes` | the stock runtime after a full `warm`: 5 starts, all crash in 2-3 s |
| `03-fix324-only-crashes` | with patch 0001 alone: still crashes at start |
| `04-fixed-noFSR-noRT` | both patches: 4 warm-ups, then 5 timed runs |
| `05-fixed-FSR` | both patches, FSR + frame generation: 2 warm-ups, 5 timed runs |
| `06-fixed-FSR-RT` | both patches, FSR + frame generation + ray tracing: 2 warm-ups, 5 timed runs |
| `07-fixed-RT-noFSR` | both patches, ray tracing without FSR: 2 warm-ups, 5 timed runs |

In the logs this machine's network name is replaced by `<pc-name>`; nothing else was edited.

## Credits

- **alexdeliu:** the size-query fix, Belobug/VIctory-Belobug-AMD f962387 (PR #324).
- **tightfall:** the slot record counts, zocram4cc/victory-linux-perf 5ebb36c, after Belobug 1503444b.
- The runtime is the work of everyone credited in [`fork/README.md`](../../fork/README.md).
