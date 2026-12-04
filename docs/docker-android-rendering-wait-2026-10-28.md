# ASG rendering-state notification candidate

The60fps/<50ms goal remains unmet. This experiment changes the Android guest
graphics transport in the isolated copied-account lab, without rebuilding the
instrumented APK. Full720x1280 NVENC/shared-video capture is retained.

A5-second guest graphics/scheduler trace captured162 swaps, with30.795ms mean
swap-start interval. Swap itself averaged6.701ms, queueBuffer1.204ms and
dequeueBuffer0.413ms. The GL owner was scheduled for4.743 of5.001 seconds.
Guest scheduled time includes synchronous device/VM-exit work; it does not prove
equivalent physical CPU utilization. There were no overwritten trace entries.
Android gfxinfo measures only the Java view in this app and is not a valid game
frame-rate counter.

An accompanying4-second GL-owner profile had17,079 samples and0.117% failed
callchains. Address-space ioctl accounted for26.54% self sampled time. This is
a CPU sample share, not a causal wall-time percentage. The upstream kernel
[goldfish address-space driver](https://android.googlesource.com/kernel/goldfish-modules/+/430d447afb2f5b5b4013ecace9f6f150f50b4fad/goldfish_address_space.c)
implements host notifications through a device-register write inside ioctl.

The old32-bit guest transport recognizes CAN_CONSUME(1), but not RENDERING(4),
in several notification loops. Modern Mesa26.2.3's
GoldfishAddressSpace/AddressSpaceStream.cpp recognizes both states in
ensureConsumerFinishing, ensureType3Finished and type1Write backpressure.
The prepared candidate extends the earlier type1 progress candidate with that
check at five sites. Small helpers use only NOP padding introduced by the
earlier candidate. Progress loops, error checks, descriptors, large-transfer
drains and render-control presentation fences remain.

Input common-library SHA256:
`42c5589cb2c7b33a51020f82704a47f4b0a4aaebff80269190e4dcd8e4e5cb63`.
Candidate:
`2130c795068f24a17b2ce991bdaf2c611faaf14e54025ec4331d9db7ad120f61`.
The converter refuses other files and validates exact instruction windows,
output hash and helper-cave contents. It only prepares a copy; no installation.

Three host tests passed without skips using test-only Unicorn2.1.4. The exact
x86 instructions were executed at every site for states0,1,2,3,4,5,ffffffff;
branch targets, caller register effects, stack balance and state preservation
were checked. Only the five checks and padding may differ from the input.

Native strict-GL fixtures then passed in the actual ASG guest:51,200 queued
draws,600 exact RGBA readbacks and200 bulk16KiB texture uploads. The lab game
was stopped on its visually verified village popup before switching drivers.
The Android framework was fully stopped/restarted to unload libraries; the
QEMU instance and account volumes were retained. Fast playback was restored
after the strict fixtures. Runtime Houdini was independently verified through
the app's mapped file inode, not the loader-alias property.

The first7x10-second sample run returned35.9..37.3 native fps (mean36.586),
36.8..39.1 encoded fps (mean38.029), anonymous memory3,809,099,776..
3,809,378,304 bytes and QEMU swap0. A subsequent same-VM switch back to the
previous common library returned32.6..33.8 native fps (mean33.129),
31.8..34.9 encoded fps (mean34.100) over another7x10-second run. These are
short village-popup results, not sustained combat or browser qualification.
A repeat candidate run averaged37.029 native and35.843 encoded fps. It included
a browser-control reconnection/initialization interval, with a32.1 native /
25.8 encoded sample. That dip remains included; it is not a stable-frame-rate
pass. Anonymous memory remained bounded; framework restarts added some retained
process/cache memory, so separate boots' absolute memory totals are not a leak
comparison.

The candidate's follow-up GL-owner profile contained15,618 samples,0.141%
failed callchains and17.15% self samples in address-space ioctl, compared with
26.54% before. Profiles were outside the bounded frame-rate sampling windows.

Windows Balanced AC CPU boost was verified Disabled; DC remained Aggressive(2).
The user explicitly approved one60-second Efficient Enabled(3) test with
automatic restoration. A private test process enabled it for55.141 seconds,
with a separate hidden60-second rollback watchdog. Both processes completed;
AC was independently verified Disabled again and DC unchanged at2. No ongoing
boost permission is implied by that completed experiment.

The nine post-warm-up samples returned54.2..62.1 native fps (mean57.989),
57.0..62.0 encoded fps (mean59.311). The browser visibly reported59fps, with
source-to-canvas age12.99ms and recent p95 age15.61ms at one observation.
Windows processor-performance counters rose from96.45% before to about188%
during boost. This is strong evidence of a CPU-frequency constraint, but does
not establish a sustained60fps combat result. Source-to-canvas age excludes
input delivery and Android's response production, so it is not an end-to-end
latency pass. No input-to-visible sample was completed during this boost run.
The temporary show_touches setting was restored to null without test contacts.

After restoring Disabled, three valid browser touch-marker samples on the
candidate returned147.9/80.3/65.8ms to the matching decoded canvas; corresponding
server-to-source times129.98/64.95/46.98ms and source-to-canvas17.35/14.90/18.15ms.
All fail the50ms end-to-end requirement. Contacts were held until the marker,
and show_touches was restored to null afterward. These few phase-dependent
samples do not establish a statistically significant latency improvement.

## Write-step batching follow-up

A private, per-GL-thread ftrace instance measured18,287 address-space ping
ioctls and117 native-fence queue calls in3.017 seconds at the standard4KiB
write step. The ping durations totaled553.574ms (mean0.0303ms). The trace
instance was removed after capture; no global tracing state was reset.

An opt-in32KiB write-step profile then retained the1MiB shared write buffer,
32KiB descriptor ring, SDK36 host and current native drivers. The hardware
configuration was verified after cold boot. Strict native fixtures passed
51,200 draws,600 exact readbacks and200 uploads; mixed uploads were enlarged
to64KiB so they cross both4KiB and32KiB transfer boundaries. The build used
NDK29's i686 API30 compiler with-O2/-Wall/-Wextra and emitted no warnings.

The actual copied-account village13x10-second run returned25.1..42.5 native
fps (mean35.477), encoded mean32.800, anonymous memory3,813,109,760..
3,813,261,312 bytes and QEMU swap0. Dips remain included. A separate3.012-second
trace counted14,144 pings and107 native-fence queue calls, with452.285ms total
ping time. This modest reduction did not establish a throughput improvement.
The32KiB runtime profile was therefore removed; actual4KiB hardware settings,
fast driver, rendering-state common candidate and volatile Houdini bindings
were verified restored. Account volumes were retained, never rolled back.
All three copied game states were exactly identical before the experiment and
after restoration, with no active battles; a private field-by-field audit
recorded zero changed paths.

Cold boot made vendor read-only again; the recovery remounted it before the
fast-driver restore. The bridge initially cached strict mode from fixture
startup; restarting only the bridge refreshed the verified fast mode. An app
restart then reached the village normally. The private framework-start helper
now clears stale sys.boot_completed before start, so boot waits require a fresh
completion signal. These startup intervals are outside the village benchmark.

## Readback latency candidate preparation

The SDK36 host backend's exact doNextReadback instructions select the previous
PBO for mapping when no copy is in progress, consistent with upstream's stated
+1-frame latency tradeoff. A separate converter prepares a25-byte replacement
of only that no-copy branch. It selects the newly issued readback buffer;
existing in-flight copying exclusion, locks, allocation, GL readback/map calls
and callbacks remain. This can trade a frame of delay for a GPU map wait.
It is not yet established to preserve native GPU ordering or improve latency.

Pinned original backend SHA256:
`837c636fe4afe0b4c022a7a94896efef595399d65f7ea00a55af619b2abe40cd`.
Prepared candidate:
`a878a7dd2c50903960ecf076aab7c1363fc256282b1dd1c8e8e0ee4d2762755c`.
Three exact-instruction tests passed without skips, covering both copying
states, all three mapped buffers and seven readback counts. They verify the
selected PBO, exclusion of a buffer being copied, counter updates and branch
boundaries. They intercept the external GPU call and are explicitly not native
GPU synchronization tests. A patterned live-frame/copy-overlap fixture is
required before any game qualification. The SDK original remains untouched.

## Native readback trial: rejected and restored

The standalone `experiments/LabFramePattern.java` probe creates a temporary
SurfaceControl layer inside Android through app_process. It installs no APK,
uses no game APIs/data, and removes its layer when finished. Each frame encodes
a16-bit ID and its complement in full-height black/white stripes. The sampler
checks six separated rows for valid colors, matching complements, consistent
IDs and nondecreasing order. These generated test frames are never counted as
Blustone performance. The latest probe also has a45-second self-only watchdog;
its rebuilt two-frame lifecycle smoke test exited0 normally.

The original backend passed129/129 sampled patterned frames, with129 unique
IDs and zero mixed/backward IDs. The candidate passed94/94, also all unique
and consistent. Both600-frame producers exited0. These are finite basic
ordering checks, not exhaustive GPU conformance or a forced copy-overlap test.
The42 exact-instruction cases separately cover in-flight copying exclusion.

The candidate was mounted read-only over the lab backend through a separate
Compose overlay. QEMU's mapped inode and candidate code bytes were independently
verified. A version-guarded, read-only inspection found the expected readback
worker vtable and display0 counter increasing28,441→28,528 over two seconds.
Thus the tested patch was on an active code path. No process-memory writes or
persistent debug permissions were used.

With the copied account back on its village Day10 popup, ten valid touch-marker
samples returned88.5..175.8ms (mean114.75, median98.8) to the matching decoded
canvas. All failed50ms. The SDK original was then restored by removing only
the candidate bind, cold-starting the same trial volumes, checking the original
backend hash and reactivating the verified volatile Houdini bindings. One
normal Retry resolved the usual startup PV_INVALID_RESPONSE; no account reset.

Ten subsequent original-backend control samples returned49.9..149.2ms
(mean84.67, median75.0). Only one decoded-canvas value was below50ms; its
two-requestAnimationFrame checkpoint was61.0ms. This is not stable sub50ms
interactivity, gameplay response or physical-display scanout proof. The
candidate did not establish a latency improvement and remains rejected.
All samples, including cold/slow ones, are retained privately. Host CPU boost
remained Disabled, and show_touches was restored to null after both tests.

All three copied game states were exactly identical before and after the
readback trial/restoration, with zero changed paths and no active battles.
BlueStacks, its saves, the canonical Server save and phone remained untouched.
No new image or instrumented APK was built, and no release/stable promotion is
owed. The standalone D8 JAR stays in ignored local storage. Build it with
`python android-lab/experiments/build_frame_pattern.py --sdk <SDK> --java-home <JDK>`;
building alone neither installs nor runs it. Any live invocation must select
the Docker-contained emulator explicitly and first verify no active battle.

## Three-minute permission: completed, full qualification unsuccessful

The user separately approved one3-minute Efficient Enabled(3) qualification.
That permission was consumed. The main helper restored AC boost to Disabled(0)
after175.172 seconds; an independent hidden180-second watchdog also completed.
DC remained2. Before/enabled/after settings, watchdog output and the full run
are private under `boost-qualification-*`. No further power test is authorized.

The village segment after the first10-second warm-up encoded59.9065 distinct
frames/s from counter differences. Its11 reported native samples ranged57.0..
68.7fps and encoded samples56.4..62.3fps. Full-resolution NVENC and CRC duplicate
suppression remained active. Native SurfaceFlinger timestamp snapshots were
also collected, but their1.57-second mean sampling interval overran the finite
ring at several points. Coverage holes included274.34 and222.01ms; union gaps
and low per-second bins must not be labeled game stutters. Continuous native
pacing remains unverified. Within observed windows the interval p95 was20.89ms
and p99 was34.62ms; that finite evidence does not establish a stable60fps pass.

Two browser reads yielded7,820 decoded frames over134.0965 seconds,58.316fps.
Their old page-relative clocks were not epoch-correlated, and the interval
included the marker phase. This is not a pure steady boosted-game gate. New
`data-video-stats` now publishes received and decoded counters together with
page/epoch timestamps, preventing that ambiguity in later qualifications.
A protocol test verifies chunk accounting and excludes configuration packets.

The marker attempt timed out, and combat was not reached within the power
window. No boosted input-latency or combat60fps result is claimed. The sequence
was not kept tight enough; any later timed qualification needs autonomous
phase scheduling prepared and tested before another power change, rather than
manual agent round trips. The power window must not be repeated automatically.

## Actual game taps, marker calibration and off-boost battle

A new diagnostic tap probe selects its observed region independently from the
touch target. It requires an explicit expected baseline color, refuses stale
screens, excludes overlapping manual input and attempts release after failure.
Press-to-frame and release-to-frame times are separate. The touch indicator
must be off in both Settings and the live input runtime.

Daily Supply dismissal observed at the footer took718.2ms from press /
652.4ms from release; Event close-button region change took576.7/511.6ms.
Both actual dismissals were visually confirmed. The first ROI measured a later
part of the closing transition, and the128-pixel threshold can miss subtler
feedback. These values do not isolate transport latency or prove earliest UI
response. The three copied game states remained exact after the first dismissal.

An explicit held-touch capture later showed the indicator at the requested
point(400,136), while the old32px corner check rejected it. The64px surround
recognizes that same retained image without lowering the center/contrast
thresholds; uniform-brightness rejection remains tested. Four off-boost live
validations then returned100.7..170.5ms to decoded canvas, all above50ms.
Some two-rAF checkpoints were delayed during automated observation and do not
prove physical display timing. Settings and InputReader agree the indicator is
off again. The failed boosted marker attempt remains failed, not retroactively
reclassified using later captures.

After automatic CPU restoration, one First Expedition battle was admitted.
The initial controller stopped on eight black loading frames without contacts;
the same already-admitted battle was resumed, with no second Begin/AP charge.
The guarded controller delivered six ordinary attacks, last contact complete
at329.093ms; its job stopped at568ms on a changed visual checkpoint. A subsequent
job refused all input. Native Victory was visually verified in
`local/android-lab/native-bridge/offboost-battle-outcome.png`; no exit-door or
forfeit input was used. Sampled combat rates were24.3..28.8 native and24.7..27.1
encoded fps, outside the boost window and not a sustained combat qualification.

The cloned account retained the earned result: AP67→66, item6 quantity66→67,
and10EXP for each of the four party members. Only those fields and AP/BP clocks
changed; the other two copied game states were exact. The client returned Home
to the village with no active battle. BlueStacks, its saves, the canonical
Server hash and phone remain untouched.81 Python tests and the three Node
control/protocol test scripts pass. No image/APK build or stable promotion.

The original Server state hash remained
`D8C7C860C83823C26C31D896072990A1C067D779A6E5DD766CCE905E41F7C95D`.
No supply reward, battle or account migration was performed. BlueStacks, its
saves and the phone were untouched. Four Android image versions were retained;
no image was built or promoted to stable/LTS. Raw profiles, screenshots,
before/after libraries and timing evidence remain ignored under
`local/android-lab/native-bridge/`.
