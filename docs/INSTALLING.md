# Installing and updating Solitaire+

**Who this is for:** New users (Part I) and anyone helping a friend install the game (Part II). Windows 10 or
11, 64-bit. You do not need Python or administrator rights.

Your saves are never stored in the game folder. They live in your user folder:

| What | Where |
|---|---|
| Profiles, career, settings | `%LOCALAPPDATA%\SimpleSolitaire` (profiles in its `saves` folder) |
| Multiplayer name, avatar, options | `%LOCALAPPDATA%\SolitaireMultiplayer` |

(Paste either path into File Explorer's address bar to open it.) Installing, updating and uninstalling leave
these folders alone, unless you tell the uninstaller to delete them.

---

## Part I: New Players

1. Open the [latest release](https://github.com/jtlyons499/SolitairePlus/releases/latest) and download
   `SolitairePlus-Setup-<version>.exe`.
2. Double-click it. A self-signed certificate does not give Windows a trusted publisher or SmartScreen
   reputation. If Windows warns, confirm you downloaded from this official GitHub repository and compare
   the download with the published SHA-256 checksum before deciding whether to run it. Never ignore
   an antivirus threat detection.
3. Click through the installer:
   - **Shortcuts:** tick "Create a desktop shortcut" if you want one. The game is always in the Start Menu.
   - **Saves from an older copy:** leave the box unticked (see Part II if you played before October 2026).
4. Click **Install**, then **Finish** with "Play Solitaire+ now" ticked.

The game is installed for your Windows account only, in `%LOCALAPPDATA%\Programs\SolitairePlus`.

The installer does **not** add a certificate to Windows Trusted Root or Trusted Publishers.
Official signed releases include `SolitairePlus-Publisher.cer`, which you can inspect and compare
with the published thumbprint in the [README](../README.md). The updater checks signatures against
its built-in publisher thumbprint, whether or not Windows trusts that certificate.

If you previously imported a Solitaire+ test certificate into Windows manually or through an earlier
test installer, you can review and remove that specific certificate with `certmgr.msc` under the
current user's **Trusted Root Certification Authorities** and **Trusted Publishers** stores.
Check its thumbprint before removing anything; do not remove unrelated certificates.

---

## Part II: Returning Players

### You installed version 0.0.7 or later

The game updates itself. Nothing to download by hand.

- **Automatic:** when the game starts, it checks for a new version in the background. If there is one, the main
  menu shows an **Update to X.Y.Z** button. Click it: the game saves, closes, downloads only the files that
  changed, and opens again.
- **By hand:** **Options → Updates → Check now** (then **Update now**), or run **Solitaire+ Updater** from the
  Start Menu while the game is closed.
- **Turning the automatic check off:** **Options → Updates → Auto check: Off**. You can still check by hand.

Every update is checked for the developers' signature. If it cannot be verified, the updater shows **"This
update could not be verified"** and then **"Are you sure?"**. Click **Cancel** unless the game's creator told you
the certificate changed. If an update is interrupted (power cut, crash), the game undoes it automatically the
next time it starts.

### You play an unzipped copy of 0.0.6 or 0.0.6b

Your saves are already in `%LOCALAPPDATA%\SimpleSolitaire\saves`, outside the game folder.

1. **Back up first:** copy the folders `%LOCALAPPDATA%\SimpleSolitaire` and `%LOCALAPPDATA%\SolitaireMultiplayer`
   somewhere safe (for example your Desktop).
2. Install the game (Part I). Leave "Saves from an older copy" unticked.
3. Start the game and check that your profiles are there.
4. Delete the old unzipped game folder. From now on, use the Start Menu shortcut.

### You play a copy from before October 2026

Those versions kept saves inside the game folder (a `saves` folder next to the game).

1. **Back up first:** copy the whole old game folder somewhere safe.
2. Run the installer. On **"Saves from an older copy"**, tick **Import saves from an older Solitaire+ folder**,
   click **Next**, and choose the old game folder (or its `saves` folder). Saves that already exist in your
   user folder are never overwritten; the installer tells you how many it copied.
3. Start the game and check your profiles. Then you can delete the old folder.

**By hand instead:** copy the `profile_*.json` files from the old `saves` folder into
`%LOCALAPPDATA%\SimpleSolitaire\saves` (create the folder if it does not exist), with the game closed.

### The ZIP instead of the installer

Each release also has `Solitaire-Windows.zip`: extract it to a folder and run `SolitairePlus.exe`. It uses the
same saves and can update itself the same way, but it has no Start Menu entry or uninstaller. The installer is recommended.

---

## Uninstalling

**Settings → Apps → Installed apps → Solitaire+ → Uninstall.** The uninstaller then asks:

- **"Also delete your Solitaire+ saves and settings?"** The default is **No** (keep them). Choose Yes only if you
  will never play again.

If Solitaire+ is not in the list but the folder `%LOCALAPPDATA%\Programs\SolitairePlus` exists (an early test
copy), run the installer once (it installs over it), then uninstall normally.

## When something goes wrong

| Problem | What to do |
|---|---|
| "Windows protected your PC" | Check the download source and published SHA-256 checksum; self-signed releases are not automatically trusted by Windows. |
| An antivirus removes or blocks a file | Do not bypass the detection. Report it with the antivirus name and detection details on the project's Issues page. |
| An update failed or the game won't start after one | Start the game again: it undoes the interrupted update. If that does not help, run `SolitaireUpdater.exe --recover` from the game folder, or reinstall (saves are kept). |
| The update check says it could not check | You are offline, or GitHub is not reachable. Try **Check now** later. |
| You need the updater's log | `%LOCALAPPDATA%\SimpleSolitaire\logs\updater.log` |
| Questions about anything specific | Just ask me (jtlyons499)
