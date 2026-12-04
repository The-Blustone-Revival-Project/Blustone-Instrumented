# Docker Android and ChatGPT sidebar qualification

The isolated Docker Android lab reached the native Blustone village twice,
including after an app relaunch. The ChatGPT/Codex browser sidebar displays its
screen and sends Android input without operating the Windows pointer.
No battle was started. This is a working prototype, not full gameplay or
reliability qualification.

## Verified configuration

- Docker Desktop29.6.2, WSL2 kernel6.18.33.2, x86_64 host.
- KVM API12 and creation of an empty VM passed inside the container.
  `emulator -accel-check` reports KVM installed and usable.
- Android11/API30 Google APIs x86_64 revision16; emulator37.2.12.
- Android image pinned to
  `budtmo/docker-android:emulator_11.0@sha256:ee03fa21a88ea86fe5be803936391d82ee1a853cb19ac6a6e0800ebfcaaf6dc2`.
- Existing instrumented+15 APK, SHA-256
  `5d0d409ab148a2a74c6e075a28751895071ee671d4c97efbd1049c3221a3dd03`.
  Android selected `armeabi-v7a` through `libndk_translation.so`.
- Server source `25305819d3fb7773c8ee61e75ce4480bdab7fc33`, version1.2.0,
  image `blustone-server:android-lab-20261027` / `ea9d302bbdaa`.
- E6 profile:139 packages, resource stamp1634683.
- Software graphics,720x1280/density320; guest RAM3072 MiB/four guest cores.
  Container ceiling:6 GiB/eight host CPUs. Server1 GiB, bridge512 MiB.

## Isolation and persistence

Compose project `blustone-android-lab` owns Android, server and bridge services.
Android and server state use separate new named volumes. The server joins
Android's network namespace so the unmodified APK uses `10.0.2.2:8080`.
Resources and APK are mounted read-only. Host ports bind127.0.0.1 only:
viewer18081, server18080, noVNC16080. Host8080 and host ADB are unused.

Every Android command runs through Compose's Android service and explicitly
selects `emulator-5554`. No command selected BlueStacks, the original app or
the phone. No existing save was imported. The original workspace and DataDump
were not edited. Collector/inference were not started.

Existing Server `var/state.json` retained SHA-256
`d8c7c860c83823c26c31d896072990a1c067d779a6e5dd766cce905e41f7c95d`.
The lab created one guest and one game. After relaunch, both identities were
preserved; only AP/BP update clocks changed in the game. Native village returned
after one Try Again. Full Docker/host reboot was not tested; volume attachments
were inspected. Use `down` without `-v` to preserve them.

## Startup findings and limits

The first cold attempt repeatedly requested character packages. The existing
server path rebuilt the full resource inventory for every request across a
Windows mount; responses took several seconds, including one29-second reply.
The existing `--resource-snapshot` option reduced a warm manifest request to
about31ms client time /1ms server time. No Server source change was made.

A second attempt recorded SIGSEGV/null dereference on `Thread-9` in translated
anonymous code during loading. It is not attributed conclusively to audio,
ARM translation, graphics or game data. The tombstone is retained privately.

The successful attempt also preloaded139 profile-selected JET resources.
Every source matched `resources/manifests/imported-files.json`; all139 were
hash-verified inside Android. Only missing resource files were added; no save,
preferences, cache database or native code was changed. A complete pre-seed
local-directory backup remains in Android at
`/data/local/tmp/blustone-before-resource-preseed`. Creation inventory and
source/device hashes are retained privately. This combined experiment does
not establish which change prevented the crash, nor prove that cold downloading
alone now works reliably.

`seed_resources.py` makes bootstrap reproducible. It refuses a running app,
verifies sources before mutation, refuses differing existing files, adds only
missing files, retains an exact creation inventory and verifies all selected
files afterward. A repeat check added zero. `start.ps1 -Install -Launch` performs
bootstrap on a first install. Existing installations are preserved; explicit
`-PreseedResources` rechecks them while the lab game is stopped.

Combat, audio,1080x1920 pixel guards and long-running reliability remain
unqualified. Do not reuse historical1080 battle coordinates on this720 device.
The native SIGSEGV and later startup retry remain material limitations.
No rebuilt APK or release was produced or owed.

## Sidebar and tools

Viewer: `http://127.0.0.1:18081/`, retained in this chat's browser sidebar.
Actual screen rendering, guest/download clicks, input-stop/enable, Home to
Open game returning to the village, and a narrow sidebar layout were verified.

The viewer uses fresh PNG frames at diagnostic rates, not high-FPS video or
audio streaming. It supports taps, held touches/swipes, navigation and opening
the exact instrumented game. Stale frames refuse input. Stop input blocks
subsequent bridge inputs; it does not pause native gameplay or cancel a gesture
already running. Reload after a bridge restart to renew controls.

Local MCP server `blustone-android` is registered using `android-lab/mcp_stdio.py`.
Real initialize, discovery, status and screenshot calls passed through stdio.
An MCP Apps UI resource uses host-mediated calls; host rendering of that resource
was not tested. Browser-sidebar rendering is independently verified. Registration
does not inject tools into an already running model session; a normal tool/session
refresh may be needed for agent-side MCP access.

No public endpoint, tunnel, API key, hosted LLM or external account was required.
Bridge input needs an ephemeral session token, rejects foreign Host headers,
exposes no shell passthrough and never mounts the Docker socket. Six boundary
checks, Python/JS syntax and Compose configuration checks pass. Native/UI evidence
takes precedence over helper checks.

## Retention and evidence

Retained task versions: one pinned Android image and one server lab candidate.
Neither is labeled stable/LTS. No obsolete task trials needed removal. Both
existing collector images and all unrelated projects, build cache, volumes and
exports were preserved.

Private evidence in `local/android-lab/evidence/` includes KVM proof, baseline
hashes, server logs, crash/tombstone, resource creation/hash inventory, private
lab snapshots, persistence summary and village screenshot. Keep it ignored.
The previous Codex configuration is retained under `local/android-lab/`.
MCP registration preserved other settings; the CLI omitted an equivalent empty
`node_repl.args=[]` field. Remove only `blustone-android` with `codex mcp remove
blustone-android` if unwanted; do not overwrite later settings with the old file.
