# Full-resolution NVENC and playback optimization

Work in progress. The active conversation goal remains stable60fps at720x1280
and less than50ms input-to-visible-response latency. Neither requirement has
been qualified yet. Do not replace that objective with isolated encoder capacity.

## Working implementation

`nvenc.py` receives actual emulator framebuffer frames through token-authenticated
loopback gRPC. The emulator and bridge share only a private runtime volume and
network namespace;8554 is not published. WSL /dev/dxg and read-only driver
libraries permit actual h264_nvenc encoding. There is no guest software H.264
encoder in this path. PyAV publishes complete packets immediately, eliminating
the FFmpeg pipe's extra frame queue and Annex-B boundary wait. The normal browser
still uses framed H.264 bytes and WebCodecs. The delivered image orientation and
full720x1280 geometry were visually verified in the in-app browser.

The first synthetic NVENC test produced120 frames in1.27s, about94fps. This is
capacity on synthetic input, not gameplay throughput. Direct encoding samples
were4Ã¢â‚¬â€œ9ms initially, later10Ã¢â‚¬â€œ16ms under load. A repeated-snapshot comparison
measured RGBA mean5.88/p9510.59ms versus NV12 preparation+encode mean4.57/p955.76ms.
CPU BT709 NV12 preparation is now selected; no spatial resizing occurs. Those
numbers do not prove full-stream60fps or end-to-end response below50ms.

Frame metadata, encoded output, pixel-duplicate captures and native SurfaceFlinger
presentation are counted separately. Identical pixel captures are currently not
encoded except when needed for a new subscriber's keyframe. Do not inflate FPS
with padding or infer game animation rate from the encoder's nominal60fps setting.
The shared-memory emulator transport can theoretically tear; atomic capture
transport still needs qualification before a broad stability claim.

`/api/clock` and browser data attributes calibrate monotonic clocks and expose
source-to-canvas age/p95 plus clock uncertainty. This is video age to canvas
submission, not a measured input-to-visible-response result. A real interaction
probe with scene-specific pixel verification is still required.

Agent fresh PNGs now wait for a newly captured source frame and encode it on the
host, avoiding an additional GPU readback for each macro checkpoint. Fallback
ADB screenshots remain for disconnected/stalled capture. Pointer motion sends
at8ms with coalescing,250ms held-contact heartbeat, and a2s abandoned-pointer
release. Programmatic swipes use deadlines to absorb RPC overhead.

## User-approved fast playback and strict debugging

The user explicitly selected fast playback with strict debug mode available.
`graphics_mode.py fast` or `strict` changes only this lab's GPU-driver copy and
cold-restarts the lab, preserving Android/server volumes. It restores the app's
previous running state; `--launch` explicitly opens it. Each actual switch keeps
private before/after files and a manifest under local/android-lab/graphics-mode-*.
No APK is rebuilt or changed; no client GitHub release is owed for this tooling.

Supported API30 x86 libGLESv2_enc.so:

- Strict SHA256:18332344d6ab2edd2b7aa3fc10bd6d4961e1dbebfdae781491b03cabd5ae0ed5.
- Fast SHA256:3e7d5580d02bb798bace8ed4b97f0cf098c31c1af9953bb33eff348de122b65d.
- File offsets40bd0..40bd2 change from5589e5 to31c0c3. The generated host
  glGetError encoder returns GL_NO_ERROR without a VM transaction. Guest cached
  error handling remains; host error diagnostics are intentionally unavailable.
- GL_CURRENT_PROGRAM reads the stock encoder currentProgram field, which glUseProgram
  already maintains, avoiding repeated synchronous host queries. A hash-pinned
  entry hook at file336b0 uses a52-byte trampoline at40be0 in the disabled error
  query body. Other integer queries continue through the original implementation.
  A native GLES probe passed300 binding changes, two-context switching, viewport
  queries and RGBA readback. No fixed state values are substituted. This preset
  intentionally differs from strict graphics diagnostics.

The original common driver remains byte-exact SHA256
f61b97bc8616053c5fd9ad172095187faae32f0fcbc619fe8d73105e63cbfa8c.
Earlier constructor/prologue/error-wrapper experiments are superseded and their
helpers/binaries remain private. The mode converter recognizes and reverses the
known previous eight-byte trial before applying the canonical patch. Unknown
hashes are refused. Strict restoration reproduces every original byte.

A standalone GLES probe confirmed strict errors0/1280/1281/1282. Fast mode drops
host-only errors as an explicit tradeoff. An early unconditional function-entry
bypass skipped initialization and was rejected. Do not use that old9-byte patch.

The installed APK's default native debug level0 emits enormous RANN resource
chatter. Periodic in-app memory scans and log processing also consume CPU.
`NativeLogLevel.java` only clears the instrumentation loop's installed flag after
initialization. It uses no breakpoint, native invocation or VM suspend and
always detaches. The separate native_logging.py validates the exact package,
getter code, relocation and writable mapping before changing only the diagnostic
verbosity scalar from0 to2. Six tests cover rejection and exact-byte mutation.
The bridge configures each app PID; inspect nativeDiagnostics before benchmarks.
Strict mode cold-restarts into the APK's original full diagnostics.

## Experiments and preservation

Normal host rendering is Mesa26 D3D12 on RTX4060. Host ANGLE overrides failed
shader compatibility; explicit angle mode fell back to SwiftShader on this Linux
emulator. Both were reverted. Headless/no-window did not establish a win and was
reverted. A bounded1500MHz clock request was rejected by NVML; no clock change
was accepted. No Windows driver install, device reset or PC reboot occurred.

A raw screenrecord experiment ignored its time limit. The test consumer stopped
reading after terminating the parent docker client, but an orphan docker-compose
plugin retained the pipes and the guest recorder blocked. Owned Android PID7661
and Windows compose PID22568 were stopped, followed by a clean VM boot. The
estimated contaminated interval is UTC18:38:05..19:00:42; see private
raw-capture-contamination.json. Overlapping performance measurements are invalid
for conclusions. No screenrecord process should remain. A future raw-frame test
must own its guest PID, drain both outputs and enforce shutdown independently of
screenrecord's raw-mode time-limit behavior.

A zygote-only restart caused Android SystemServer failure; full cold boot recovered.
Do not repeat that shortcut. `-no-snapshot` prevents old driver/process state from
being resumed during mode changes. Guest currently has3GiB/six CPUs; Android
container cap8GiB/eight CPUs. Stable long-run memory use is not yet proven.

BlueStacks and phone were not operated. Original Server save remains SHA256
d8c7c860c83823c26c31d896072990a1c067d779a6e5dd766cce905e41f7c95d.
The copied main account still displays132 stars. Lab AP was68 in the latest native
view after normal logins/dialogs. Compare actual wallet/claims with private
pre-nvenc-state.json before claiming the lab save is unchanged; do not roll back
normal rewards to hide them. No battle or purchase has been started this turn.

Private timing, GPU profiles, strict/fast driver backups, raw frames and native
captures are under local/android-lab/qualification/ and named lab volumes. Keep
all of them and build cache. No candidate is promoted to stable/LTS.

Latest full-resolution village sample after cached-program optimization: native
presentation approximately33fps, encoded changing frames approximately28fps.
These are incomplete results; the60fps/under50ms goal remains active. A subsequent
bounded GLAsyncSwap-off experiment is pending qualification; fence correctness
must not be inferred from throughput alone. All36 Python tests pass.

## Shared-video candidate (latest)

Disabling capture briefly while leaving fast native playback configured produced
native presentation samples53.60/64.06/56.22/52.69fps. The gRPC screenshot stream
therefore imposes a material readback cost. Pipe transport with normal fences
produced approximately34-40 native fps and30-35 changing encoded fps with gRPC.
The GLAsyncSwap-off trial did not establish60fps and was reverted.

The current candidate uses the emulator console's existing screenrecord webrtc
shared-memory feed, not guest screenrecord. The native VideoInfo header is
width/height/fps/frameNumber (four uint32) and tsUs (uint64),24 bytes followed by
full-resolution BGRA. The emulator and bridge alone share an IPC namespace;
private console authentication is copied into the private runtime directory.
The feed survives bridge restart. gRPC is retained only for controls. The NVENC
path accepts BGRA directly; PNG snapshots decode it correctly. New tests reject
unexpected geometry and verify original colors. All39 Python tests pass.

This feed timestamps its readback callback, not the original game presentation.
Video-to-canvas age consequently excludes any internal asynchronous readback
queue; it is never evidence of input-to-visible delay. Before/after header checks
reject frames changed during copying but cannot prove that producer writes are
atomic. Further temporal/visual qualification is required. The first isolated
feed test was approximately51fps, still short of a stable60fps claim.

Browser clocks now recalibrate on reconnect and every10 seconds; negative ages
are marked uncalibrated and excluded from percentiles. They must never count as
low latency. Original Server save SHA256 remains d8c7c860...f7c95d. Lab-only state
audit against pre-NVENC shows AP58->68, gold18700->18800, VIP100->120, day9 login
claim, fuel-claim-day and tutorial34 plus clocks. Other gameplay fields match;
original roster, decks and campaign progress are preserved. No rollback was used
to hide ordinary reward bookkeeping.

Shared-video village six-sample qualification: native42.0/43.8/41.6/41.8/42.3/40.2,
encoded36.5/32.7/38.7/39.9/40.7/38.6fps. Encode preparation+packet9.84-12.41ms.
The startup had PV_INVALID_RESPONSE once; a single visible Try Again reached
Event, then one Back returned to village. Startup reliability remains unfinished.
Retained image family: nvenc candidate e959e3d0a78f, previous stream2bf8ce955f9b,
GPU/audio baseline d73345f79240, plus upstream pinned base. No stable promotion,
no task-owned obsolete tagged versions found; other project images untouched.

Primary protocol/layout source: [VideoShareCapturer](https://android.googlesource.com/platform/external/qemu/+/emu-master-dev/android/android-webrtc/videobridge/emulator/webrtc/capture/VideoShareCapturer.h).

## Persistent controls and qualification (2026-10-28)

The viewer now sends live touches over one same-origin, token-authenticated
WebSocket on the existing loopback port. It preserves event order without
waiting for the prior ACK before sending release. It never retries an uncertain
input. Per-connection ownership prevents another viewer from moving/releasing a
held pointer; disconnect releases only its own contact. The HTTP/MCP macro APIs
remain available. TCP_NODELAY removes small-message buffering; live touch checks
no longer wait behind the PNG status lock. A missed last-sent update that flooded
stationary holds is fixed. The heartbeat remains250ms. Actual native retry-button
samples: down6.9ms/up5.3ms, both client queue0. These are ACK times, not visual delay.

The optional ?diagnostics=1&probeX=62&probeY=1182 viewer observes a static32x32 CPU
pixel region already available to NVENC. It rejects movement before contact and
matches the first changed source timestamp to decoded browser frame timestamps.
No extra browser GPU readback is used. Browser getImageData probes were rejected
because they perturb the measurement. CPU-observer menu sample before the new
control channel:302.5ms down-to-canvas/295.7ms release-to-canvas, including native
menu work/animation. It does not establish transport-only latency. Two browser
animation frames provide a scheduling observation, not physical scanout proof.

The60Hz trial produced about34-39native/32-37encoded fps early, not a qualification
win;120Hz is restored. Later, QEMU reached8GiB resident anonymous memory and2.8GiB
swap with cgroup max events. Contaminated measurements are invalid. Evidence is
60hz-emulator-memory-pressure.txt. No PC reboot or driver operation occurred.

An app-scoped GLES viewport-cache prototype under experiments/viewport_layer.c
passed300 native state comparisons with zero mismatches, context switch, invalid
viewport forwarding and RGBA checks. The game's loader requires ARM, despite the
x86 guest. It caused approximately14fps and extra translation/syscall overhead;
it is REJECTED and disabled, with original GPU-layer settings restored from the
private viewport-layer-install.json. Do not enable it by default. Strict graphics
mode also removes this lab-owned layer configuration if found. No APK was changed.
The host emulator later exited139 during app shutdown, with lost-context/null GL
context errors; root cause is unproved. Full lab recovery preserved all volumes.

Fifty-one Python tests and Node tests cover protocol/authentication, masked-frame
bounds, native pointer ownership/disconnect release, HTTP fallback, stationary
heartbeat and release before prior ACK. None substitute for60fps/under50ms proof.

An official SDK-only comparison is being prepared with Google's archived stable
36.5.11 (emulator-linux_x64-15261927.zip), also listed by Google's container tooling.
Current37.2.12 is stable, not canary. experiments/compose-sdk36.yaml is opt-in;
no promotion has occurred. Check the current runtime version before benchmarking.

SDK36 archive verified: SHA256faec087d7c23d5b7dee18b505f59e0f4e3dc23dfba4c7eb3551e79ade0bb2406,
331.6MB, full ZIP CRC pass/source.properties36.5.11. Candidate image9ad46c68c6e4
built successfully and reports36.5.11. It retains SDK37 in a separate directory.
Opt-in Compose now launches this candidate against the same lab volumes. Neither
SDK image is qualified stable60fps. Original Server save still byte-identical.

## Validated marker and current memory ablation

Android show_touches was enabled only for measurement; original value null was
recorded and restored. A heartbeat-held touch proved pointerCount1 at(634.966,
354.961) and the actual circular marker in BOTH native screencap and captured PNG.
The same center pixel was(182,205,219,255). The probe now recognizes a circular
partial-opacity onset, rejects uniform background brightening, requires active
contact, maintains its own250ms heartbeat, and has700ms between runs for fadeout.
The first automated8-second sample was INVALID because its contact expired under
the safety timeout. Do not use it. A status overlay no longer shifts video bounds.
Marker mode refuses to inject unless the Android indicator setting is enabled.

SDK36.5.11, synchronous composition (AsyncComposeSupport off), full720x1280:
validated input-to-decoded-canvas146.6/101.6/128.8ms. Controller receipt to capture
125.74/83.40/111.65ms; capture to canvas19.65/16.71/16.54ms. ACK6.2/5.5/10.2ms.
These FAIL under50ms; physical scanout is not established. Indicator frames are
excluded from game FPS. Settled Village trial: native~34-41/encoded~33-38fps.
PTY getevent confirms down/up SYN_REPORT528.286ms apart. Non-PTY timeout discarded
buffered event output; absolute guest clock correlation is unqualified.

SDK36 also reached8GiB anonymous memory and hung/exited; older SDK did NOT solve
memory growth. The current runtime adds experiments/compose-grpc-capture.yaml to
the SDK36 and synchronous-composition overrides, changing ONLY capture to gRPC
RGBA MMAP for a memory comparison. /dev/shm is empty: legacy webrtc is not started.
Default source image/capture remains unchanged until qualification. A bounded
read-only qualify_memory.py sampler is running; evidence
local/android-lab/qualification/grpc-capture-memory-20261028.ndjson. Do not mistake
file cache/current cgroup usage for anonymous leakage; compare anon/RSS/swap.
Read actual process/session state before deciding that any observation timed out.

Image retention: SDK36 candidate9ad46c68c6e4, previous SDK37 NVENC e959e3d0a78f,
legacy stream build base2bf8ce955f9b and GPU/audio baseline d73345f79240. Four useful
project versions retained; upstream digest remains pinned; no stable60 promotion.
Fifty-four Python tests plus Node tests pass after liveness and marker corrections.

## Allocation-owner trace checkpoint

Capture-only isolation did not fix growth: windowed gRPC anon3.63->6.03GiB/10min;
headless hardware D3D12 gRPC3.44->7.07GiB/8min. Both preserve the original account.
Synchronous native swapping (GLAsyncSwap off) first two files are invalid because
the app crashed during startup. No-JDWP launches subsequently stayed alive but
also leaked, so neither flat idle memory nor disabling fences establishes a fix.
Java instrumentation remains default in the no-JDWP trial; no client rebuild.

An opt-in LD_PRELOAD host probe uses documented gperftools C APIs. LIVE allocated
bytes rose from~0.4GB to4.9GB, with only few MB free. Allocator-cache trimming is not
an established remedy. The v3 probe records bounded sampled outstanding alloc/free
call stacks (small1/1024, >=1MiB all). Weighted values are estimates, no payloads
are read. The SDK's caller-stack API returned zero; v2 empty traces were invalid.
Prewarmed libc backtrace fallback passes real alloc/free selftest new1/delete1.
The diagnostic's frame rates are not throughput qualification. Current log is in
private runtime boot.qKTCp1; preserve it before switching runtime. Helper binaries
remain private; source under experiments. No extra Docker image or APK was built.

Input indicator restored to prior null. Four useful project images retained;
original Server save hash still unchanged. Fifty-five Python and Node tests pass.
