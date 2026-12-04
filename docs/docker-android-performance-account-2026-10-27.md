# Docker performance and existing-account copy

This supersedes the fresh-guest status in the earlier Android lab reports.
BlueStacks was closed throughout; its app, disk and saves were never operated
or modified. No phone, collector, inference service, original retained workspace,
APK, Server source or public deployment was changed.

## Existing account

The authoritative `Blustone-Server/var/state.json` was copied byte-for-byte into
the stopped isolated replica. The preserved BlueStacks instrumented-client
`cloud/v2pv.acct` snapshot was copied into the stopped Docker app, after its pvid
and vs_token were proved to match that authoritative state. This used the
existing identity, not a fresh registration or a new account with copied stats.
The entire relational server snapshot was retained, including its three accounts;
only the existing pvid1000001 has logged in in the lab.

Private rollback and provenance are in
`local/android-lab/account-import-1793093660029631900/`: the previous lab server
state and client account, exact source copies, verified imported state and a
hash manifest. These files contain credentials and remain ignored/local.
The source save SHA256 remains
`d8c7c860c83823c26c31d896072990a1c067d779a6e5dd766cce905e41f7c95d`.

Native village shows132 stars. Source/copy verification found52 cleared stages,
11 hunters and18700gold. After login, all stages/stars/roster/wallet/decks remain
unchanged. Only normal AP/BP timestamps, login-bonus bookkeeping and fuel/BP shop
bookkeeping changed in the Docker copy. The other two account games remained
identical. No battle, reward claim or purchase was performed this turn.

The source needs material-card references and captured Mirage resources. The
lab therefore uses the existing `current-e6-mirage` profile (140 packages,
stamp1634687) plus `BLUSTONE_CARD_REFERENCE_PROFILE=materials`. The missing
MIRAGE.jet was hash-verified and created without overwriting any resource; all
140 files were verified. Server startup initially refused missing card/reference
and Mirage compatibility rather than overwriting ownership. Those guards were
preserved and the matching configuration was supplied.

This is an independent snapshot copy. Future Docker progress is not synchronized
back to BlueStacks. For rollback, stop the lab game and replica, restore BOTH
`lab-state-before.json` to the lab server volume and `lab-account-before.acct`
to the Docker app's `files/cloud/v2pv.acct`, then restart the replica/app. Preserve
the imported state before rollback; never replace the original Server save.

## Frame delivery and remaining limit

The display and encoder ceiling are120Hz/fps. Actual throughput is lower. The
720x1280 village stream delivered1212 encoded frames over30.024s, about40.37fps.
With the same village/account and settings, scaling only video to540x960 gave
1605 frames over35.030s, about45.82fps; sampled stream windows were44–48fps.
Native Android presentation samples in the scaled window were40.5–47.8fps.
These are sequential scene comparisons, not a repeated randomized benchmark
or a guarantee of a30/60/120fps floor. The final post-restart village check delivered1080 encoded frames in25.020s
(43.17fps), with sampled native presentation38.3–46.1fps. It confirms some
run-to-run variation. The login/calendar overlay was slower,
roughly24–28fps. A larger-ASG-buffer trial failed to improve this and was reverted.

Android still renders at720x1280. Agent PNG captures and API coordinates retain
that geometry; video touch packets scale to the encoded resolution. The viewer
already scales video to its available sidebar area. Set LAB_VIDEO_MAX_SIZE to
1280 for full video,960 for the default, or640 for360x640, then recreate bridge.

The path remains scrcpy Android H.264 -> framed bytes -> browser WebCodecs.
There is no normal-path server transcode or JPEG polling. PNG captures are now
fresh/on-demand, removing periodic synchronous readbacks while video is active.
Codec options request low latency/complexity, no B frames and a120fps operating
rate; they do not prove hardware encoding or120fps delivery.

RTX4060 is confirmed as the accelerated Mesa26 D3D12 renderer. However, scrcpy
lists only OMX.google.h264.encoder for AVC in this guest, not NVIDIA NVENC.
The app's ARMv7 code also runs through libndk_translation. A three-second CPU
profile found30.48% inclusive sampled app CPU in glGetError encoder round trips,
mostly AddressSpaceStream commit/read waits; error checks were not suppressed.
With streaming stopped, native presentation still sampled31–35fps in the same
calendar scene after an initial21.5fps window. Thus eliminating browser/video
work alone cannot make that scene120fps. Raising the60Hz ceiling did not by
itself deliver120fps. AsyncComposeSupport and host vblank override are enabled;
their independent speedup is not claimed.

Raw measurements/profiles are private in `local/android-lab/qualification/`,
including final-village-120.json, village-scaled960.json, native-without-stream.json
and async120 profiler data in the guest. These new stream measurements count
encoded output, not browser-decoded frames. The in-app browser CDP connection
timed out during this turn, so the modified viewer was syntax/mock-event tested;
a new end-to-end browser frame count is not claimed. Reload the viewer to load
its new gesture code. Android screenshots/control and stream output were live
verified through the dedicated local bridge.

## Native-feeling controls and reliability

The old viewer waited for pointer-up and replayed the complete gesture. It now
sends down immediately, coalesces live motion under backpressure, and sends up
on release/blur/cancellation. A two-second heartbeat watchdog releases abandoned
contacts. Macros and other inputs are excluded while a manual pointer is held.
Stop input cancels macros and releases contacts immediately. Delivery means
sent to Android, not proof of a game-level outcome.

The live test delivered separate down/up to close the calendar; the resulting
village was visually verified. A separate harmless held contact was released by
the watchdog without an explicit up. Unit tests verify native packet geometry,
release, stale/invalid input, ownership and fresh agent screenshots. A Node mock
viewer test proves down is sent before pointer-up and that movement maps into
full screenshot coordinates. Seventeen Python checks and the viewer test pass.

At initial inspection the emulator had been OOM-killed under its6GiB cap.
The lab cap is now8GiB; Android retains3GiB guest RAM. This does not establish
indefinite stability. Memory events are monitored during qualification.

Upstream Docker Android change_permission() also ran `sudo sed -i '1d'
/etc/passwd` at every startup. That removed root and broke a subsequent
same-container restart. prepare-runtime.py preserves the upstream source and
replaces that narrow method with an access check: Compose's existing group
already permits KVM use. No passwd edit or device-node ownership change occurs.
The patch is confined to the lab volume, validates the known upstream method,
and is idempotent. A subsequent same-container restart preserved root and
reconnected the emulator; the standard ASG buffer sizes were verified restored.
Original source/config backups and all data volumes remain.

No new Docker image was built. Retained Android family: stream-candidate
2bf8ce955f9b, previous GPU/audio baseline d73345f79240, pinned upstream ee03fa21a88e.
Server lab image ea9d302bbdaa remains. No image was promoted to stable/LTS; no
cache, volume or unrelated image was removed.

References: [emulator hardware options](https://android.googlesource.com/platform/prebuilts/android-emulator/+/master/linux-x86_64/lib/hardware-properties.ini),
[asynchronous composition option](https://android.googlesource.com/platform/prebuilts/android-emulator/+/master/linux-x86_64/lib/advancedFeatures.ini),
[ASG design](https://android.googlesource.com/platform/hardware/google/aemu/+/refs/tags/aml_mpr_341111020/host-common/include/host-common/address_space_graphics_types.h).
