# Direct video, shared-memory graphics and agent controls

This supersedes the initial lab qualification in
`docker-android-lab-2026-10-27.md`. Only the isolated Docker lab was operated.
BlueStacks, its saves, the phone, original workspace and DataDump were not
modified or selected as input targets. The original Server save retained SHA256
`d8c7c860c83823c26c31d896072990a1c067d779a6e5dd766cce905e41f7c95d`.

## Rendering and stream

The normal path is Android's H.264 encoder, a framed byte stream, and browser
WebCodecs decoding directly into the viewer canvas. No server-side decoder or
JPEG encoder runs in this path. The compatibility MJPEG path is demand-driven;
agent PNG screenshots are independent fresh captures. Browser decoding, frame
counts and zero-drop observations were checked on the actual page. Reading
browser globals through the restricted read-only evaluation API was misleading;
actual page-script diagnostics confirmed WebCodecs support.

GPU selection alone did not solve low frame rates. The guest reported NVIDIA
through Mesa/D3D12, but a five-second simpleperf sample found70.79% of sampled
app CPU in `goldfish_pipe_read_write` and5.03% in `get_user_pages_fast`.
The guest's supported `hw.gltransport=asg` setting changes graphics transport to
shared memory through its existing goldfish address-space device. It preserves
graphics error checking and needs no APK patch, custom kernel or driver install.
`ro.kernel.qemu.gltransport=asg` was verified in the running guest.

After that switch, observed native presentation samples included33.12fps
(median32.42ms/frame), a35.0fps status sample, and28.61fps during another window.
Encoded samples were about32fps; actual browser Airport observations reached
37-40fps. Some map/other windows dipped below30. These are scene observations,
not a matched-fixture speedup claim or a guarantee of a30fps floor. The60fps
encoder cap is configured; stable60fps has NOT been qualified. No interpolation
was introduced to claim a higher game frame rate.
The final direct-browser village window delivered5534 decoded frames in
172.266seconds:32.1247fps average. This proves delivered stream throughput for
that window, not a strict floor in every scene or that every encoded frame has
distinct pixel content. The raw performance summary is retained privately.

The physical display now matches720x1280/density320, rather than rendering a
1440x3040 panel with a smaller logical override. Host renderer verbose tracing
is filtered from the upstream launch command; normal warnings/errors remain.
The clocked null audio sink stays inside Docker. Full headless host graphics
failed without the virtual X display; the retained configuration keeps that
display inside the container and exposes no noVNC port. The public viewer is
the direct Android screen, not the Linux desktop.

An official checksum-pinned Emulator35.6.11 comparison did not establish an
improvement. Its unreferenced trial image was removed; the Dockerfile and notes
were archived privately. The runtime remains Emulator37.2.12/API30 revision16.
No original or instrumented APK was rebuilt; released+15 remains unchanged.

## Startup

The runtime takes an exclusive kernel lock on the lab AVD. With no live emulator
process, stale instance PID markers are archived before boot, avoiding false
"multiple emulators" errors when container PIDs are reused. Existing AVD config
is backed up before hardware-option changes. `init:true` and a longer stop grace
period support child reaping. No userdata volume is cleared.
ADB daemon ownership is explicitly in the Android container. Bridge clients
first require its socket and never spawn their own daemon. Before this fix a
bridge-owned daemon could die during stream restart and lose emulator discovery.
The live restart check preserved both the device connection and game PID5358.

Bridge readiness waits for Android boot, the display profile, and a valid warmed
139-package/stamp1634683 resource snapshot. Game launch refuses before readiness.
The lab-only server launcher retains the current-e6 profile and adds40ms existing
diagnostic response spacing. It does not edit Server source or the original
profile/save. Create-only resource preseed still verifies all139 original files.

Two recorded relaunch trials reached the verified village in26.95 and18.75seconds
without a retry after the GPU/audio/readiness changes. Later final ASG boots
also reached the village. Earlier SIGSEGV and connection-error observations are
retained as history; no universal crash-free or long-run reliability claim is
made. Guest uptime advanced with host wall time in the clock check.

## Agent controls

Read `android-lab/CONTROL.md`. MCP now exposes asynchronous sequences, status and
cancellation alongside individual input/status/screenshot tools. The local CLI
is `android-lab/control.py`. Sequences support timed repeats, swipes, waits,
pixel-conditioned `wait_for`, capture checkpoints, progress and persistent
results. An entire plan validates before execution. One sequence owns inputs;
stop/cancel prevents subsequent steps and releases held touch contacts.

Plans, geometry and per-control send/completion offsets persist in the private
macro-data volume. Interrupted jobs do not resume after restart. Failed visual
checks save the rejecting frame. Fourteen boundary/timing/cancellation/checkpoint
tests pass, plus real sequences and captures through the live MCP bridge.
`completed` means inputs were sent, not that their game-level goal succeeded.
Visual guards are not synchronous native-scene or eligibility proofs.

## Native battle and settlement

The fresh lab guest entered Snowfield First Expedition with two level1 allies
and one displayed level1 enemy. The conservative legacy campaign HUD worker
declined the tutorial overlay and sent zero taps; its source/output is archived
privately and it is not shipped as a qualified controller for this appearance.

A macro guarded by an observed enemy-bar pixel sent two ordinary taps, then
cancelled the remaining planned inputs when that visual checkpoint changed.
A native three-star Victory panel was observed in the browser. The replica
received `/mission/Complete`; `n_01_01` persisted cleared with three stars and
the10-gold reward. This is the verified combat win. No save edit, forced clear,
memory write, skill/stat change or exit-door input produced it.

By the next state/capture check, `n_01_02` had been admitted and its tutorial
battle was displayed. Whether that came from client auto-flow or another input
during the result transition is not established. It was normally paused, then
Forfeit Game was selected. The replica subsequently credited `n_01_02` with two
stars and another10gold; that is NOT claimed as a second combat victory. This
forfeit/settlement ambiguity remains a gameplay defect to investigate separately.
No rollback, manual refund or correction was applied to hide it.

The app was returned through normal Back navigation to the Snowfield map with
5/30 displayed stars. No attack worker/macro is running and no native battle is
live. The server still holds the next `n_01_03` admission with `state:active` even
though the client is at the map; do not confuse admission state with live combat.
The lab ended at AP47/gold10020. These changes affect the fresh lab guest only.

Private evidence: `local/android-lab/qualification/`, the macro-data volume,
server request logs, state snapshots, profiler outputs, controller refusal,
guarded-macro results and final map PNG. A capture originally named victory.png
was taken after progression and actually depicts the follow-up battle; it is
renamed followup-battle.png. The actual Victory panel was observed in the browser
tool output; do not use the follow-up image as a victory screenshot.

Retained images are the current runtime, previous GPU/audio baseline, pinned
upstream Android base, and server lab image. None is promoted to stable/LTS.
Build cache, volumes, configuration backups and all unrelated projects remain.

Final lifecycle checks: the live cancel test stopped its queued key with zero
controls sent. Per-control offsets, geometry and checkpoint-failure images are
persisted. After those checks the same guest is safely at the village, with
no live native combat or running macro. The server retains the documented
next-stage admission; cleanup values above are snapshot values, not a claim
that resource-regeneration clocks stop advancing.
