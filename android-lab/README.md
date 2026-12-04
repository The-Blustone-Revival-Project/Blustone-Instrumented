# Docker Android lab

An isolated Android11 device, replica server, direct video viewer and agent
control API. BlueStacks and host ADB are never operated. The lab now uses a verified copy
of the existing account and authoritative server save, with a rollback backup. The APK and source resources are read-only mounts. Android accounts,
server state and macro evidence use separate persistent lab volumes.

## Start and stop

From the Instrumented checkout with Docker Desktop running:

```powershell
./android-lab/start.ps1 -Install -Launch
```

This loads the installed KVM module, verifies the released +15 APK, builds the
server/runtime images, starts Compose and waits for Android plus the warmed
resource snapshot before launching. An existing installation is preserved.
A first installation also verifies and creates only missing profile resources;
`-PreseedResources` explicitly rechecks them while the lab game is stopped.
Conflicting files refuse to overwrite. Creation inventories remain private under
`local/android-lab/`.

```powershell
docker compose -f android-lab/compose.yaml down
```

Normal shutdown preserves all volumes. Do not use `down -v` or volume pruning.
No APK rebuild or release is required for changes to this Docker tooling.

## Viewer and controls

Open `http://127.0.0.1:18081/` in the ChatGPT/Codex browser sidebar. The normal
path is emulator BGRA shared-memory video -> NVENC H.264 -> framed byte stream -> browser
WebCodecs at full720x1280. See [NVENC qualification](../docs/docker-android-nvenc-2026-10-27.md)
for current measurements and limits; stable60fps and under50ms remain unverified.
Android renders the game once; there is no server-side decode or JPEG re-encode
in this path. Fresh PNG screenshots for agents are separate from video.
A compatibility MJPEG encoder runs only when a browser without WebCodecs requests
it. The old noVNC endpoint is no longer exposed.

Live pointer input uses a persistent authenticated connection on the same port;
release does not wait for the preceding acknowledgement. The viewer supports
taps, held touches/swipes, Back/Home/Apps, Open game and Stop
input. Stop input cancels a running macro and releases its held touches; it does
not pause gameplay. Reconnection renews rejected sessions without retrying an
uncertain input. A decoder that falls behind reconnects to a fresh key frame.

Agent usage, schemas, cancellation, checkpoints and examples are documented in
[CONTROL.md](CONTROL.md). For example:

```powershell
python android-lab/control.py status
python android-lab/control.py screenshot local/android-lab/captures/current.png
python android-lab/control.py sequence android-lab/examples/home-check.json --wait
```

The registered local MCP server `blustone-android` exposes status, screenshots,
bounded input, sequences, sequence status and cancellation. Normal tool refresh
may be needed after tool changes. MCP Apps UI rendering is separate from the
verified browser-sidebar route; it uses host-mediated screenshot fallback.
No public endpoint, tunnel, external account or OpenAI API key is needed.

## Rendering configuration

This host uses Docker Desktop/WSL2 with `/dev/kvm`, `/dev/dxg` and read-only WSL
D3D12 libraries. Mesa selects the NVIDIA GPU. The emulator's physical display
and app profile are720x1280 with density320. The current bounded candidate uses `hw.gltransport=pipe`; ASG remains selectable
through LAB_GL_TRANSPORT. Capture benchmarks and transport trials are documented
in the current NVENC qualification. Existing AVD
configuration and stale instance markers are preserved in backups inside the
lab Android volume before changes. A kernel lock prevents concurrent ownership.

A clocked virtual audio sink stays inside Docker; it does not use the host's
speakers or microphone. Emulator host per-frame verbose tracing is disabled;
normal warnings/errors remain. `LAB_EMULATOR_VERBOSE=1` restores verbose tracing.

Android is limited to8 GiB/eight host CPUs, the server to1 GiB and the bridge to
512 MiB. KVM accelerates the x86 guest; ARMv7 code still uses the guest's native
bridge. Read `renderFps` and the stream metrics separately. The120-Hz display/encoder ceiling
is not proof of120 distinct game frames; the viewer reports actual decoded FPS.

The replica shares Android's network namespace so the existing APK uses
`10.0.2.2:8080`. Host ports are loopback-only: viewer18081, replica18080. Host8080
and the BlueStacks bridge are untouched. The replica reads the installed Server game data, uses an
immutable resource snapshot and defaults to 40 ms diagnostic callback spacing.

Keep about3-4 useful task image versions when available, preserve build cache,
volumes and evidence, and never label an unqualified candidate stable/LTS.
## Current performance and copied account

Read [the current qualification](../docs/docker-android-performance-account-2026-10-27.md).
The default video is720x1280; Android, screenshots and input coordinates remain
720x1280. NVENC requires full resolution; the legacy guest encoder can be selected
explicitly for compatibility. Stream and native frame rates are measured separately.
Screenshots are captured on demand rather than polled during video playback.

Pointer down/move/up events now reach Android during the gesture. A two-second
heartbeat timeout releases an abandoned contact; Stop input releases immediately.
Macro plans retain their existing timed tap/swipe API and cannot start while a
manual pointer is held. The original account is a snapshot copy: Docker changes
do not synchronize back to BlueStacks. Do not run account import again casually.

NVENC macro checkpoints read fresh full-resolution CPU pixels directly. Matching
checks avoid PNG encoding; a failed check retains that exact frame for evidence.
Stale frames refuse input, and cancellation/manual ownership is checked again
after the frame wait. `LAB_RAW_PIXEL_CHECKPOINTS=0` restores the PNG path for
comparison. Twenty live no-input checks averaged0.631s versus3.189s through PNG
on2026-10-28; this measures checkpoint overhead, not input-to-visible latency.

The diagnostic `LAB_ASG_WRITE_STEP_SIZE` accepts4096(default),8192,16384,
32768 or65536 bytes, retaining the1MiB shared buffer and32KiB descriptor ring.
The32KiB follow-up did not establish a performance improvement and was rolled
back to4096. See [the transport qualification](../docs/docker-android-rendering-wait-2026-10-28.md)
for the measured limits and the separate, rejected readback experiment.

Opt-in `?diagnostics=1` also exposes a guarded tap probe. Supply `probeX`,
`probeY` for the observed32px region, explicit `tapX`, `tapY`, and `baselineRgb`
as a comma-separated RGB triplet matching that region's top-left pixel.
`baselineTolerance` defaults12 and `tapHoldMs` defaults40. It refuses a changed
baseline, checks the touch indicator is disabled in both Settings and the input
runtime, and records press/release timing separately. UI animations and the
128-pixel change threshold can delay the observed outcome; this is not a
general proof of earliest game feedback or physical scanout latency.

Marker probes now verify the live InputReader setting and use a64px surround
outside density320 touch discs. The requested touch center stays unchanged;
reported `roi` is the actual observation region. Normal macro pixel guards are
unchanged. Canvas `data-video-stats` publishes coherent received-frame/byte,
decoded-frame, drop and page/epoch-clock counters twice per second. Configuration
packets do not count as frames. These counters support delivery qualification
without adding duplicate frames or changing resolution.
