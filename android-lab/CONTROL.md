# Android lab controls for agents

All controls target the isolated Docker Android service. Host ADB, BlueStacks,
its saves, and Windows pointer/keyboard automation are not used.

## Read state and observe

From the Instrumented checkout:

```powershell
python android-lab/control.py status
python android-lab/control.py screenshot local/android-lab/captures/current.png
```

Read the reported width/height before choosing coordinates. The default lab
uses720x1280. Original1080x1920 controller coordinates are not interchangeable.
Screenshots requested by the CLI are fresh captures, not the stream's cached
image. The CLI keeps screenshots under this checkout's ignored `local/` tree.

## Sequences

```powershell
python android-lab/control.py sequence android-lab/examples/home-check.json --wait
```

Without `--wait`, submission returns immediately with a job ID. Follow it with:

```powershell
python android-lab/control.py sequence-status JOB_ID
python android-lab/control.py cancel
```

MCP equivalents are `android_sequence`, `android_sequence_status`, and
`android_cancel_sequence`. Tools expose structured schemas. Python callers can
import `control.sequence(steps, wait=False)` or `control.call(name, arguments)`.

For the 720×1280 Linux Fishing lab, start on the idle Midgard Ice Fishing
Area shore, signed into the development guest with at least one bait and
the ordinary practice cast provider enabled. Verify the scene and owner
before running:

```sh
BLUSTONE_LAB_URL=http://127.0.0.1:18181 python3 android-lab/control.py sequence android-lab/examples/fishing-short-cast.json --wait
```

This casts once and waits for the float to submerge before pressing Pull.
It captures the hook and result and leaves the result for inspection.
A settled cast can consume bait. Check the result capture and replica
journal to confirm settlement. Pixel checks are calibrated for this
scene and display size.

Supported steps:

- `{"op":"tap","x":300,"y":440}`
- `{"op":"tap","x":300,"y":440,"repeat":12,"interval_ms":100}`
- `{"op":"swipe","x":300,"y":600,"x2":300,"y2":300,"duration":300}`
- `{"op":"key","key":"back"}`; keys also include `home` and `overview`.
- `{"op":"wait","ms":500}`
- `{"op":"wait_for","timeout_ms":10000,"poll_ms":200,"check":[...]}`
- `{"op":"capture","label":"after-navigation"}`

Coordinates above illustrate the schema, not a verified menu or battle target.
For repeated controls, `interval_ms` sets the minimum start-to-start interval;
slow operations do not trigger a burst of catch-up actions. A tap is a native
35ms down/up pair. Swipes deliver intermediate movement through the same socket.
No new ADB process is needed for each touch when the control socket is available.
For a drag that needs time at its destination, set optional swipe
`hold_ms` (0–1500). The lab keeps the same pointer down at the
endpoint before releasing it. A nonzero hold requires the video
control socket and counts toward the sequence time limit. Cancelling
during a hold releases the pointer, which the app can process as an
ordinary end to the gesture.

An optional `check` array on any step contains up to eight expected pixels:
`{"x":X,"y":Y,"rgb":[R,G,B],"tolerance":20}`. Derive those values from a fresh
verified screenshot. A mismatch cancels the sequence before its next input.
Checks repeat before every repeated action. They are visual guards, not proof
of native stage identity, eligibility or outcome.
`wait_for` polls those checks without input until they match, cancellation or
timeout. A failed checkpoint automatically saves the rejecting frame.

On the scrcpy bridge, set `check_source: "stream"` on a guarded
tap or `wait_for` to use new frames from the continuous MJPEG
stream. The sequence starts the stream early and keeps it open
while it owns input. A guarded tap waits up to its `timeout_ms`
and sends no input if the check times out. This mode ignores
`poll_ms` and uses the arriving frames. Calibrate RGB tolerances
on the stream because JPEG and PNG pixels can differ.

One sequence owns input at a time. Other submissions and manual controls refuse
until it finishes or is cancelled. Stop input cancels the sequence and releases
held touches. It does not pause gameplay. Do not leave a live battle idle while
analysing; use a bounded controller with an observed HUD and stop on scene change.

Limits:100 steps,500 controls and120 seconds; each wait is at most10 seconds,
each swipe at most1500ms, each repeat at most200. The entire plan is validated
before any input. Resolution changes, disconnected Android, stopped input or a
failed visual checkpoint terminate it. There is no shell passthrough.

## Results and restart behavior

Status includes the current step, completed controls, elapsed time, terminal
state, error and capture URLs. Capture PNGs and the exact submitted plan/result
persist in the `blustone-android-lab_macro-data` volume. URLs are private loopback
paths served by the viewer, such as `/captures/JOB_ID/003-after-navigation.png`.
Per-control send/completion offsets and the submitted display geometry are
recorded. `completed` means the planned inputs were sent, not that the game
accepted them or reached the intended scene. Inspect captures and verify the
application's postcondition. Capture labels are caller descriptions, not claims
made by the controller.

Bridge restart never resumes a macro. Unfinished jobs become `interrupted`;
the precise in-flight input count is unknown. Query the original ID and inspect
the current screen before submitting a new sequence. Do not automatically retry
an uncertain tap. The viewer renews its session only after an explicit403,
which proves that the rejected request did not inject input.

## Stream metrics

The default browser viewer consumes NVENC H.264 packets from the emulator framebuffer and
decodes them locally using WebCodecs. There is no server-side image decode or
JPEG re-encode in that path. `/video` is a framed encoded stream, not a sequence
of screenshots. A compatibility MJPEG encoder runs only while a compatibility
viewer requests it. Agent screenshots remain a separate on-demand PNG path.

`video.fps` measures encoded packets, not new game simulation frames.
`renderFps` samples the game's SurfaceFlinger presentation history separately.
The browser's displayed FPS counts decoded frames. A60-fps cap is not evidence
that the game actually rendered60 distinct frames; use all three measures and
record the observed scene. Static screens may legitimately emit no new frames.

On a VP8 Linux bridge, record a short clip alongside a sequence when
you need frames during a gesture. Start the recorder before submitting
the sequence. It writes a new private IVF file and keeps the relative
frame timestamps from the stream. Use `--timing` to keep a companion
`.timing.csv` with clip PTS, source PTS and host monotonic receipt
time in microseconds. On a Linux bridge sharing the host time
namespace, compare frame receipt to `startedMonotonicUs + atMs * 1000`
in the sequence results. Receipt time includes transport and buffering,
and the source PTS may use a different clock. These fields help align
footage and control delivery and do not identify the native touch
dispatch time.

```sh
BLUSTONE_LAB_URL=http://127.0.0.1:18181 python3 android-lab/record_vp8.py local/gesture.ivf --seconds 15
```


## Live pointer and video geometry

The sidebar sends `android_input` with `action: "touch"`, `phase: "down"`,
`"move"` or `"up"`, and integer x/y coordinates in the reported Android screenshot
size. Moves require a held pointer. One pointer is supported. The browser
coalesces motion, sends heartbeats while held, and releases on pointer-up,
window blur or cancellation. A two-second server timeout releases an abandoned
contact. A held manual pointer excludes macros and other input. Agent plans
should continue using bounded tap/swipe steps instead of holding a pointer
across model turns.

Default video, screenshots and coordinates are720x1280. The
bridge scales touch packets to the encoded stream geometry before scrcpy maps
them to Android. `video.width/height` report encoded geometry; top-level width/
height report the screenshot/control geometry. Agent PNG captures are fresh
and on demand. A stream connection is not proof of a particular game scene.

## Persistent viewer controls and response qualification

The browser's live pointer uses a same-origin authenticated WebSocket on the
existing viewer port. Native event order is preserved; release does not wait for
the previous ACK. An uncertain input is never automatically retried. Disconnect
and Stop input release held touches. Stationary contacts heartbeat at250ms;
movement coalesces under backpressure. MCP/CLI sequences retain the existing API
and direct native RPC calls inside the bridge.

For opt-in response qualification, open
http://127.0.0.1:18081/?diagnostics=1&probeX=62&probeY=1182 and arm the observer.
Choose a static32x32 pixel region, then click or drag a control whose real response
changes that region. The observer reads existing CPU pixels, matches source PTS
to browser decode, and rejects motion before contact. It adds no GPU readback.
It reports pointer-down, release and first-motion timing separately. Native menu
construction/animation is included; control ACK and capture age are not substitutes
for input-to-visible delay. Two animation frames are not physical scanout proof.
The probe times out after12 seconds. Do not treat a moving-region rejection or a
browser getImageData experiment as a latency pass.

## Saved test accounts (Linux lab)

The bottom-bar **Accounts** button lists named local accounts with their level
and cleared-stage count. **Create account** registers a fresh local guest and
opens it; **Switch account** saves the current client profile and reloads the
selected identity. **Sign out** saves the profile and reloads the login screen.
These are lab profiles, not external email/SNS registrations. Each profile has
its own server progress and client account databases/preferences. Art and
reference resources are shared. First use can require native resource validation.
Finish active battles and release pointers/sequences before switching.

AI MCP tools: `android_accounts`, `android_account_create({name})`,
`android_account_switch({account_id})`, `android_account_logout({})`.
Mutations return asynchronous operation IDs. Poll `android_accounts` until
`busy` is false and inspect `operation.state` / `operation.error`. Completion
means the native activity was launched; native loading remains visible in video.
The same tools are available through `control.py accounts`,
`account-create NAME`, `account-switch ID`, and `account-logout`.
Use `BLUSTONE_LAB_URL=http://127.0.0.1:18181` on Linux.

Credentials never appear in the account API. Private hash-checked profile
archives, registry and transition journal persist under `/lab-data/accounts`
in `blustone-linux-macros`; do not prune this volume. Interrupted transitions
restore the previous saved profile on the next account-manager load. The
replica remains the sole game-state writer; the bridge reads its save through
a read-only mount. Existing recovered accounts are excluded from the registry.

Account commands accept `--wait` to wait for the profile transaction and native
activity launch (up to 120 seconds), for example `control.py account-switch ID
--wait`. Normal game startup follows. Names are profile labels; fresh native
captains retain the Server's generated nickname. Existing shortcut presets can
still target the selected account's `pvid` through `linux.py shortcut`.

The vault keeps SDK/WebView/cache backups for recovery, but those process caches
are cold-created rather than replayed during switching: replaying an Ads SDK
initialization cache was observed to stall before the login handshake. Native
cloud identity, USER.db and ETC.db (including game options) are restored. The
native on-disk SNS ID object shape is distinct from the Server's wire strings;
the switcher converts it explicitly. A fresh profile may prompt to initialize
its local resource catalogue from the replica; subsequent qualified switches
reuse the existing downloaded art. Use the switcher's Create/Switch controls
for managed profiles; an unknown manual native login is refused rather than
silently overwriting a saved profile.

Live qualification (2026-11-18): fresh Captain1000007 reached Village at level1 /
0 cleared stages; Development Captain1000004 returned to Village at level100 /
50 stages. Sign-out reached the native Start as Guest / Sign In screen. Final
Development viewer showed 60fps. No battle was started. All three recovered
original accounts/game records and the source save remained exact. 96 Python
checks (6 skips) plus Node account UI, pointer/viewer and stream/codec checks pass.
Native startup is observed for 15 seconds and retried once if the process exits.
A transient native reference-loading PV_UNKNOWN connection screen was also seen
and resolved with its **Try Again** button; this is not automatically dismissed
by the account manager. This qualification does not claim every native startup
or gameplay scene is failure-free.
