# 2.8.0.1+16: Fishing receipts, Search defeat motion and chest rewards

- Fishing uses the selected fish’s grade for sale quotes. A sale updates the owned stack once. Keeping a fish clears stale sale proceeds and hides the sold text and coin amount.
- Hunter Search plays the defeat motion on the affected result paths.
- Opening a chest from a zero gold balance applies the updated gold amount to the client display.

Install the signed APK over the existing Instrumented package with `adb install -r BLUSTONE-Instrumented.apk`. The side-by-side package name and release signing certificate match +15. The game’s Android manifest version is preserved; +16 identifies this Instrumented release.

The release APK passed signature, alignment and package checks. Its ARM game library contains the selected fixes, and every other application payload matches +15 byte for byte. A fresh install, in-place upgrade and playthrough of this exact combined APK still need verification on Android.
