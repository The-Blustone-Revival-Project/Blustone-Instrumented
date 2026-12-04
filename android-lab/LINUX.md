# Linux lab

The Fedora launcher uses rootless Podman and `/dev/kvm`. The Windows Compose
configuration remains available for its original WSL graphics environment.
Linux uses separate named volumes and loopback ports 18180 (replica) and 18181
(viewer); River's existing 18080–18082 listeners remain in place.

From the Instrumented checkout:

```sh
python3 android-lab/linux.py build
python3 android-lab/linux.py start
python3 android-lab/linux.py status
```

On restart, the container launcher moves stale display :0 lock and socket
files into a private temporary directory. It checks for a running display
server and a listening socket before moving either file.
The regular lab cold-restart check on 2026-11-20 exercised this path
with real stale markers. Android completed boot and the viewer returned
to ready with the game stopped.

Open <http://127.0.0.1:18181/> for Android video and controls. For the existing
CLI and stdio MCP transport, set `BLUSTONE_LAB_URL=http://127.0.0.1:18181`.

```sh
BLUSTONE_LAB_URL=http://127.0.0.1:18181 python3 android-lab/control.py status
BLUSTONE_LAB_URL=http://127.0.0.1:18181 python3 android-lab/control.py screenshot local/android-lab/linux-current.png
python3 android-lab/linux.py stop
```

`stop` retains all volumes. Do not prune or remove the `blustone-linux-*`
volumes. The first start copies the recovered `Blustone-Server/var/state.json`
into the lab server volume with exclusive creation. Later starts retain the
lab's own state. The source save is mounted read-only only during this copy;
the running replica has its own writable volume.

`python3 android-lab/linux.py install` checks the preserved release +15 APK's
SHA-256 and installs it only if that package is absent. It never reinstalls,
clears, or launches an existing installation. Installing the APK does not
recover the Android account file or native cache.

For a first installation, run `python3 android-lab/linux.py seed` with the app
stopped. It verifies and creates the 280 selected resource files, refusing
conflicts. Apply the existing reversible guest graphics preset with:

```sh
python3 android-lab/linux.py graphics fast
# Restore full GL error diagnostics when needed:
python3 android-lab/linux.py graphics strict
```

This reuses the previously qualified byte/hash guards, preserves driver backups,
flushes the guest overlay and verifies it after a cold emulator restart. It
does not modify the APK or native game library. The current Linux lab volume
has `fast` selected. Its native logging helper is compiled into the Linux image.

The Linux configuration passes Intel Arc's `/dev/dri/renderD128` to the
emulator and uses Mesa EGL at 720×1280, without using the host desktop's X11
socket. The SDK's EGL/GLES backend library names point to system Mesa/GLVND;
the original CPU libraries and SDK remain alongside them in the image.
`-gpu swiftshader_indirect` selects the SDK's GLES-compatible compositor path;
it does not describe the actual renderer after this explicit library binding.
Verify the renderer with `dumpsys SurfaceFlinger`: it reports Mesa Intel Arc,
rather than SwiftShader or llvmpipe. The RTX 4060 is also present at
`renderD129` but is not the selected emulator renderer. A desktop-context
adapter experiment passed a standalone shader/pixel test but failed emulator
initialization; it was rejected and is retained privately, not activated.

The browser receives scrcpy VP8 directly. This Linux WebView exposes
WebCodecs but rejects the AVC configuration, so merely testing for
`VideoDecoder` was insufficient. Configuration support is checked, and the
existing MJPEG path remains a fallback. Windows NVENC/WSL performance
qualification does not establish Linux performance or 120 fps.

November 18 village qualification after the fast preset: 45 status samples
reported native 59.6–60.0 fps (median 60.0), with 59.1 encoded frames/second
over the measured interval. An independent browser counter interval measured
58.3 decoded frames/second over 102.8 seconds with no additional decoder drops.
These observations are at 720×1280 on Intel Arc; they do not qualify every
scene or 120 fps. The current virtual display is configured for 60 Hz.

## Instant development presets

The Linux launcher uses the Server's installed `config/game-data.json`. This
revision selects 777 packages at stamp 1634804. Named guest shortcuts below
apply only to the selected development account.

After logging into the local guest account:

```sh
python3 android-lab/linux.py shortcut all
python3 android-lab/linux.py shortcut unlock
python3 android-lab/linux.py shortcut wallet
python3 android-lab/linux.py shortcut team
```

`all` combines the three presets. `unlock` supplies all published campaign
stage flags and Episode progress; `wallet` sets one million gold, 100,000 free
Manda and 10,000 AP/BP; `team` sets team level 100 and existing ordinary Hunters
to their local level-30 threshold, retaining ranks, ownership and locks.
These are authored fixture grants, never earned progress or recovered balance.
Missing original gameplay features/rewards remain missing.

The default target is the account with the newest login timestamp; `--pvid ID`
selects one explicitly. Other games and accounts remain unchanged. Active
battles refuse a preset. The launcher stops the app and replica, validates the
edited save with the compiled Server, publishes it atomically, then restarts
the replica and any previously running app. Every operation prints a backup
filename retained in the lab server volume. Restore one with:

```sh
python3 android-lab/linux.py restore before-TIMESTAMP-PID.json
```

Restore creates another backup before replacing the lab state. This never
writes `Blustone-Server/var/state.json`. Presets and full backup restoration
are verified against a disposable save loaded by the compiled Server.

For an isolated Airport selection test, use
`python3 android-lab/linux.py shortcut selection-coupons --pvid GUEST_ID`.
This adds one GC9 and one GC12 when the guest lacks positive stock for
that reference. It requires an explicit guest ID and rejects IDs found
in the recovered source save, mounted read-only during this operation.
The normal backup and restore flow applies. The preset is independent
of `all` and supplies inventory only. To publish the inert item artwork
in the lab, start a current replica build with `LAB_DEV_SHORTCUTS=1`
and `LAB_EPISODE_COUPON_DISPLAY=1`. Before stopping the app or editing
the save, the launcher checks that the running replica returns both
references from `/reference/GetItem`. With the later-episodes profile,
`LAB_SELECTION_PVID=GUEST_ID` on a newly created lab replica also
publishes Hermes in that guest's three-star picker and Windblade in
its four-star picker. These single-row fixtures exercise selection
rendering. Add `LAB_SELECTION_REDEEM=1` at lab replica creation to test
the success response. This consumes one matching owned coupon and
recruits the fixed Hunter with a local initial rank of 3 or 4.
The fixture leaves mileage and currencies alone.

## Saved data recovery

The November 18 migration recovered all three accounts' Server snapshot, the
released APK and all 968 resources. The source snapshot hash matches the
October 28 account-qualification record. The former Android Docker volume
was inside the Docker Desktop disk deleted during the November cleanup;
older emulator archives were also deleted in the earlier pruning work.
No Android `v2pv.acct` or AVD backup was found in the remaining accessible
Windows and shared-disk files. The lab must not be described as the restored
October emulator. Recovering its client identity remains separate from
preserving the Server snapshot. Avoid registering a replacement identity
under the assumption it restores the saved game.

### Fight Club weekly reward preview

For a newly created development replica built from current Server source,
`LAB_ARENA_WEEKLY_PREVIEW=1` enables the archived currency previews in
`/reference/GetBattle`. Container startup inherits this setting at creation.
The preview uses the existing art and resource stamp. Weekly claim availability
stays zero. Use a disposable guest for Android rendering checks.

For Previous Ranking, pass `LAB_ARENA_PREVIOUS_STANDINGS_JSON` at
replica container creation. Use `server_id`, the closing `season_no`,
and `rows` in closing rank order. Each row supplies `pvid`, `point`,
`country`, `nick`, `msg` and `img`. The selected realm advertises
the next season to the client, which then fetches the supplied standings
when its season cache key changes. Use disposable lab guest IDs.
An existing container retains the configuration it was created with.

### Saved account profiles

The viewer bottom bar now includes **Accounts** for named fresh guest creation,
switch/reload and sign-out. Each profile keeps separate native user state and
Server progression. The manager is Linux-lab-only (`LAB_ACCOUNTS=1`), reads the
lab save through `/lab-server:ro`, and stores private profiles in the existing
macros volume. The bridge runs as root **inside rootless Podman**, with all
capabilities dropped, to read the lab save's existing private owner permissions;
no host root access or save permission relaxation is needed.
See [CONTROL.md](CONTROL.md#saved-test-accounts-linux-lab) for AI tools and CLI.

To test a specific Episode gate, use a managed lab guest with no progress
at or beyond the selected story. For example:

```sh
python3 android-lab/linux.py shortcut episode-gate --pvid GUEST_PVID --episode-gate E06_S04
```

This fixture marks the recovered catalogue prefix read and cleared up to
the preceding story. The selected story, later stories and all chapter
reward claims are left for gameplay. Add `--campaign-through n_02_03`
when the guest also needs the Expedition prerequisite for Airport Missions.
This marks the Expedition prefix with authored three-star clears. The command
refuses recovered identities and active combat and keeps a private rollback copy.

For an Episode combat replay, `python3 android-lab/linux.py shortcut
team-rank-five --pvid GUEST_PVID` authors rank five and at least 2,900 EXP
on existing ordinary Hunters. It also updates their Hunter Book maxima.
Use an explicit isolated guest with no active combat. The fixture preserves
awake Hunters, ownership, wallets, clears and rewards.

The `genovia-replay` shortcut takes an explicit isolated guest PVID and
adds missing rank-five Gullveig and Vincent at 2,900 EXP. It uses the compiled Hunter factory and refuses active combat
or a profile without the required rank-five rows. The fixture adds no
chapter progress or rewards and keeps a rollback copy.
