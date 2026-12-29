# Updates of Persistence Harness

How a new version comes into a VM that is set up already. Runs, models, settings, checkpoints and devices stay, whichever way.

**Which version is there?** On the page: **Settings**, **Application**, the line **Version**. It looks like this:
`1.2.1-1 for Linux, build 1a2b3c4 (made from Windows version 1.2.1)`. The Linux version counts by itself: `1.2.1-2` is the second one
that was made from Windows version 1.2.1. In the text console, `sudo persistence-harness status` says the same.

## On the page

This works from version `1.2.1-1` on. A VM that was set up before needs [the three lines](#in-the-console) once more, a last time.

1. When there is a new version, the page says so by itself: **"Version ... is available"**. It looks once a day. To look at once:
   **Settings**, **Application**, **Check now**.
2. If you want a way back to the whole VM as it is now, take a snapshot in Proxmox first. It is not needed for the update itself.
3. Click **Update now**, on any of your devices.
4. The new version is downloaded, checked and made ready. The run works on meanwhile.
5. Then the run is stopped and saved, as by **Stop**. The page is gone for about a minute.
6. The page says **"Version ... is installed"**. Load it again. If a run was at work, it goes on by itself. One that was stopped stays
   stopped.

Nothing is ever installed without that click. **Look for new versions**, in the same place, switches the looking off.

**If something goes wrong,** the page says what, and the version you had is in use:

| What | What happens |
|---|---|
| No connection, a damaged download, too little free space | Nothing was changed, and the run never noticed. |
| The run does not end within 15 minutes after it was asked to | It is not cut. Nothing was changed. |
| The new version does not show its page within 4 minutes | The one before comes back, with its databases and settings, and the run goes on. |
| The VM is restarted or loses its power in the middle | The same, at the next start of the VM. |

What the harness cannot do is make a snapshot in Proxmox: a VM cannot reach it. So if a new version works, but you do not like it, the way
back is your own snapshot or backup of the VM.

It needs about 1.5 GB of free disk space while it is at work, more if your runs' archives are large, and gives it back afterwards.

## In the console

This goes on working beside the button. Neither takes away what the other installed.

1. On the page, click **Stop** and wait until it says that the run is stopped. The installer refuses to go on while a run is at
   work, and then changes nothing.
2. If you want a way back to the whole VM: in Proxmox, **Shutdown**, then **Snapshots**, **Take Snapshot**, then **Start**.
3. Open the text console (arrow beside **Console**, **xterm.js**), sign in, and type these three lines:

```
cd ~/persistence-harness-linux
```

```
git pull
```

```
sudo ./install.sh
```

4. At the end it says **Done**. Load the page again on each device and click **Start**.

`git pull` brings the newest work, which can be a little ahead of the newest version on the page. The page then offers the next version that
is newer than yours. If you forget `git pull`, the installer notices that its folder is older than what is installed, and changes nothing.

**If it says "Not finished",** it says why, and the version from before is in use again.

## Debian's own updates

They are another matter, and no button does them: see step 11 of the [guide](SETUP-PROXMOX.md#11-updates). Do them at least monthly.
The kernel is the wall between the AI and the harness, and its repairs come that way.
