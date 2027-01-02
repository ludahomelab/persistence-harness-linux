# Set it up on Proxmox

This guide makes one Debian 13 VM with Persistence Harness in it. **One line does steps 1 to 5 for you** and takes 15 to 30
minutes. By hand they take about an hour. Steps 6 and 7 are yours in both cases. Nothing is installed on Proxmox itself.

## The short way: one line

1. In the Proxmox web page, click your **node** (not a VM), then **Shell**.
2. Paste this line and press Enter:

   ```
   bash -c "$(curl -fsSL https://raw.githubusercontent.com/ludahomelab/persistence-harness-linux/main/proxmox/harness-vm.sh)"
   ```

3. Answer the boxes. Arrow keys and Tab move, Enter takes, Esc stops, and nothing is made before the last one:

   | Box | What it is |
   |---|---|
   | What to make | The whole harness, or only Debian for the [tests with two VMs](TWO-VMS.md) |
   | Hostname | Also the VM's name in Proxmox, and in Tailscale |
   | Proxmox ID | The next free one is filled in. One that is taken is refused |
   | Network bridge, VLAN | Leave the VLAN empty for no tag. That network needs DHCP and internet |
   | Storage | Those that can hold a VM's disk, with their free space |
   | Your account, your password | For the text console and `sudo`. Never `user`, that is the AI's name |
   | Your own devices | The Tailscale account of your computers, when it is not the VM's. It can stay empty |
   | Is this right? | All of it on one page, with the values of step 2: memory, cores, processor type, disk. Choose a line to change it, or **Yes, make the VM now** |

4. Leave the window open until it says that the VM is ready. Then go on with [step 6](#6-let-your-other-computers-in).

**A new VM in place of one that you have?** Both can be there at the same time. Give the new one another hostname, which also keeps the two
apart in Tailscale and in your router. It gets its own ID by itself. Look whether all is well in the new one, and only then delete the old
one in Proxmox (**More**, **Remove**) and take it out of Tailscale's **Machines**. The script never touches an older VM. Runs, models and
connections to other AIs stay in the old VM and are not carried over.

Run the same line again for each further VM. Each one is new, with an ID, a network card and an identity of its own. Nothing is cloned.

**What it does.** It takes Debian's own ready image, checks it against Debian's checksum, makes the VM with the settings of step 2, brings
Debian up to date, runs the same installer as step 5, and puts Tailscale in, without signing it in. **The text console (xterm.js) works from the first start,** so nothing is typed
into noVNC.

- **On Proxmox** it only makes this one VM. It changes no other VM, no storage, no network and no program there, and leaves no file behind.
- **If it fails or you stop it** (Ctrl+C, or the window is closed), it takes the VM away again. Only while the harness itself installs does a closed
  window do no harm: that goes on inside the VM.
- **Your password** goes into the VM through Proxmox's guest agent, scrambled as Linux keeps it. It is on no command line, in no file and in no
  setting of Proxmox.
- **Differences to a Debian that you install by hand:** the network is set up by netplan, and after you make the disk bigger in Proxmox
  (**Hardware**, **Hard Disk**, **Disk Action**, **Resize**) a restart of the VM is enough to use the new space.

You can [read the script](../proxmox/harness-vm.sh) first. It is tried on a real Proxmox VE 9.3 with each change
([the tests](https://github.com/ludahomelab/persistence-harness-linux/actions/workflows/proxmox.yml)), which itself runs in a VM there.

---

# The same by hand

Skip to [step 6](#6-let-your-other-computers-in) if you took the short way.

How to read it:

- **Click** or **choose** means the Proxmox web page.
- A grey box is typed in the VM's **text console**, one line at a time, with Enter after each line. Nothing in
  this guide goes into a file.
- Words in `<angle brackets>` are yours to replace, without the brackets.

**Tested?** The program was tested in a real Debian 13 VM with the same screen, serial port and disk type that
Proxmox uses, and the short way also on a Proxmox. Your own machine is another matter. The last page of this guide's sister,
[CHECKLIST.md](CHECKLIST.md), is how you find out whether it is right on yours.

**Do you want Claude Code to do most of that checklist?** Then make two VMs, as in [TWO-VMS.md](TWO-VMS.md), before you set up
the one you keep.

## What you need

- Proxmox VE 9, with 40 GB of free space for the VM's disk on thin storage (after the installation, about 4 GB of it are really used).
- A computer or a cloud provider that runs the model. The VM does not run one.
- A Tailscale account for the VM (free for personal use), beside your own. It is the only way to the page from your other computers.

## 1. Put Debian's installer into Proxmox

1. Open https://www.debian.org/releases/trixie/debian-installer/ and copy the address of the **amd64** image
   under "netinst CD image". It ends in `-amd64-netinst.iso`.
2. In Proxmox, click a storage that holds ISO images (usually **local**), then **ISO Images**, then
   **Download from URL**.
3. Paste the address, click **Query URL**, then **Download**. Wait for "TASK OK".

## 2. Make the VM

Click **Create VM** at the top right. Tick **Advanced** at the bottom of the window. What is not named here
stays as it is.

| Tab | Setting | Value |
|---|---|---|
| General | Name | `persistence-harness` |
| General | Start at boot | ticked |
| OS | ISO image | the one from step 1 |
| System | Graphic card | **SPICE (qxl)** |
| System | SCSI Controller | VirtIO SCSI single |
| System | QEMU Agent | ticked |
| Disks | Bus | SCSI |
| Disks | Disk size | **40** |
| Disks | Discard | **ticked** |
| Disks | SSD emulation | **ticked** |
| Disks | IO thread | ticked |
| CPU | Cores | **4** |
| CPU | Type | **host** |
| Memory | Memory (MiB) | **8192** |
| Memory | Minimum memory (MiB) | **8192** (the same number) |
| Memory | Ballooning Device | ticked |
| Network | Bridge, Model | your usual bridge, VirtIO |

On the last tab, leave **Start after created** unticked and click **Finish**.

**Why these:**

- **SPICE (qxl)** is the VM's screen. noVNC works on it too.
- **Discard** lets the space of deleted files go back to your storage. Without it the disk only ever grows.
- **SSD emulation** tells Debian that the disk is an SSD and not a spinning one, so it does not treat it as one. Giving space back (Discard)
  works the same with it. For a VM that you have already: shut it down, **Hardware**, double-click the hard disk, tick it, and start the VM.
- **Minimum memory the same as Memory** keeps the memory fixed. The harness plans with all of it.
- **8 GB** gives the AI's computer about 4.5 GB and the harness 3.5 GB. With 12 GB the AI's Firefox has more
  room. With 6 GB it works, but is tight.
- **CPU type host** is what was tested. If your cluster mixes Intel and AMD machines and you want to move the
  VM between them while it runs, choose `x86-64-v3` instead. Proxmox does not promise that such moves work.
- **40 GB** is enough: the AI's own disk can never grow past 24 GB.
- **Two models in one run** come with version 1.3.0 of the harness, which is not out yet. Each AI then has a computer and a disk of its own. For that, give the VM
  **12288 MiB** or more and **64 GB**: with 8 GB of memory each AI's computer gets only 2 GB, with 12 GB it gets 4, with 16 GB it gets 6. The cores stay as they are.
  For one model at a time nothing changes.

Now add the serial port. Click the new VM, **Hardware**, **Add**, **Serial Port**, leave **0**, click **Add**.
**Leave Display on SPICE.** "Serial terminal" there would turn the graphics off.

Then set how long Proxmox waits when it shuts the VM down. Click **Options**, double-click **Start/Shutdown
order**, and type **300** at **Shutdown timeout**. Stopping a run properly can take some minutes, and Proxmox's
own 180 seconds could cut it short.

Under **Options**, leave **SPICE Enhancements** as it is: folder sharing off.

## 3. Install Debian

Click **Start**, then **Console** (this opens the normal screen). Choose **Graphical install** and answer:

- **Language, location, keyboard:** yours.
- **Host name:** `persistence-harness`. **Domain name:** empty.
- **Root password:** leave both boxes **empty**. Your own account then gets administrator rights.
- **Full name and user name:** yours, for example your first name. **This is the admin account for the
  consoles. Never call it `user`:** that is the name of the AI's account.
- **Password:** a good one that you use nowhere else. The serial console asks for it.
- **Partition disks:** "Guided - use entire disk", "All files in one partition", "Finish", then **Yes**.
- **Software selection:** untick **Debian desktop environment** and **GNOME**. Tick only **standard system
  utilities**. You do not need an SSH server. **The VM still gets a desktop:** see below.
- **GRUB:** Yes, on `/dev/sda`.

Let it restart. You see a black screen with `login:`. That is right for now.

**Where is the desktop?** Step 5 installs it by itself: Xfce with Firefox, in the AI's own computer. It fills the VM's real screen, in
noVNC and in SPICE, for as long as the AI's computer is on (step 8). Before step 5, and whenever the run is stopped, there is only
the black login.

**Why not Debian's own desktop?** It would belong to your account and not to the AI, and the two cannot have the VM's one screen at the
same time. When the AI's screen starts, it stops the graphical login of Debian's desktop, and whatever is open there closes. It
would also take some GB of disk.

## 4. Open the text console

Click the **little arrow** beside **Console** at the top right of the VM, and choose **xterm.js**. Press Enter
once. It stays empty in a new Debian, which does not use the serial port yet. Then choose **noVNC** there, sign in, and
type this one line by hand. The installer in step 5 sets it up for good.

```
sudo systemctl enable --now serial-getty@ttyS0
```

**`ttyS0` ends in a capital S and a zero.** In noVNC they look like 5 and 0. If the command hangs, press Ctrl+C and check that. Did you
type `tty50`? Then turn that one off, or each start of the VM may wait for it: `sudo systemctl disable serial-getty@tty50`. Then type
the right line.

Now choose **xterm.js** and sign in with your account. There you can copy and paste.

## 5. Install Persistence Harness

```
sudo apt update
```

```
sudo apt install -y git qemu-guest-agent
```

```
git clone https://github.com/ludahomelab/persistence-harness-linux
```

```
cd persistence-harness-linux
```

```
sudo ./install.sh
```

It says what it does. It loads about 2.5 GB and takes 5 to 20 minutes. At the end it says **Done**. If it stops
with "Not finished", it says why. Put that right and type the last line again: it goes on.

Then restart the VM once, so that the serial console is there from the start: click **Reboot** in Proxmox.
From now on **xterm.js** shows a login.

If you want the AI to have **no** administrator rights in its own computer, type
`sudo ./install.sh --ai-without-admin` instead. It then cannot install programs.

## 6. Let your other computers in

The page is not on your home network and never on the internet. Tailscale makes a private way to it.

**The VM gets a Tailscale account of its own.** Your computers stay signed in to yours, and you let your account in here. Then the
VM sees nothing of your other machines, even if something in it went wrong. (Want the VM in the same account as your computers? That works
too: leave the box for your devices' account empty, and do not share the VM.)

One command in the VM's text console does it with you. Two things come first, and only if you made the VM by hand (the one line did both):

- Put Tailscale in, with its own official script: `curl -fsSL https://tailscale.com/install.sh | sh`
- Let your own account in, as Tailscale shows it: `sudo persistence-harness account you@example.com`

**A. Type this in the VM's text console:**

```
sudo persistence-harness connect
```

**B. Sign the VM in, to its own account.** It shows an address. Open that on your computer and sign in **with the VM's account**. A private
window of your browser keeps your own sign-in out of the way.

**C. On Tailscale's website, in that same window,** once for this VM. The console lists these too, and waits for Enter:

1. Open **DNS** and check that **MagicDNS** and **HTTPS Certificates** are on.
2. Open **Machines**, click the three dots beside the VM and choose **Disable key expiry**. Otherwise the VM is signed out after some
   months (180 days, unless you changed it).
3. **Share the VM with your account.** Click the same three dots, **Share**, then **Copy invite link**, **Copy share link**. Open that link
   in your usual window, where you are signed in to Tailscale with **your** account, and accept it. The VM then shows up among your own
   machines, marked as shared.

- Your account sees this one VM and nothing else of the VM's account. The VM cannot start a connection to your machines.
- You need to be Owner, Admin or IT admin on both sides, which you are in accounts that you made yourself.
- **MagicDNS** has to be on in your account too. The VM is only found under its full name, the one that ends in `.ts.net`.

**D. Press Enter in the console.** It says which accounts may use the code, and shows an address and the code. The code works once, for some
minutes. If Tailscale wants your agreement first, it shows a link for that: open it with the VM's account.

**E. On your Mac or PC,** with Tailscale on, open the address and type the code. A new address can take a minute the first time.

**Which accounts may come in** is said only in this console: `sudo persistence-harness account you@example.com`. No page and no device that
is already in can do that.

**"This Tailscale account is not let in"?** Then the device is signed in with an account that is neither the VM's nor the one that you let in.
Type `sudo persistence-harness account` with the account that the device uses, then `connect` for a new code, and load the page again.

The name of the VM and of its Tailscale network go into a public list of certificates. That is how HTTPS works.
Nobody can open the page because of it.

Type `sudo persistence-harness connect` again for each further device, or click **Allow** on a device that is in. One account beside the
VM's own can be let in. Another name after `account` takes its place, and `sudo persistence-harness account --none` takes it away.

## 7. Add the model

On the page, click **Run Management**, **Models**.

- **A computer in your network:** **Add by address**, for example `http://192.168.1.20:8080/v1`. Its server has to
  listen on the network, not only on itself, and its firewall has to let the VM in.
- **The cloud:** **Add a cloud model**, with your key. The daily limit is on from the start. Look at it before you
  start a run.

It is tested once. Then make a run under **New run** and press **Start**.

## 8. Look at the AI's desktop

It is Xfce with Firefox, and step 5 installed it. You see it on the page under **Screen**. You can also open the VM's real screen, in
three ways. The screen is black with a login while no run works, because the AI's computer is off then.

**noVNC (in the browser, nothing to install):** the arrow beside **Console**, then **noVNC**.

**On your Mac, with aSPICE Pro:**

1. In Proxmox, click the arrow beside **Console**, then **SPICE**. Your browser downloads a small file whose name
   ends in `.vv`.
2. Open it at once: right-click it in Downloads, **Open With**, **aSPICE Pro**. To make that the usual way, click
   **Get Info** on such a file, choose aSPICE Pro at **Open with** and click **Change All**.
3. The file works once and only for a short time. For the next look, click **SPICE** again.

aSPICE Pro can also keep a connection of its own: add one, choose **Proxmox** as its type, and give Proxmox's
address, your user with its realm (such as `root@pam`) and the VM's number. The names of the fields can differ
between versions, so go by the app's own Help. Turn off its clipboard and file sharing if it offers them: the VM has
no program for that, and should not have one.

**On Windows, with virt-viewer:**

1. Open https://virt-manager.org/download and get **virt-viewer 11.0** for Windows, the **x64 MSI**. Proxmox's own
   pages name virt-viewer as the program for Windows. Install it with its usual settings. Nothing needs setting up.
2. In Proxmox, click the arrow beside **Console**, then **SPICE**, and open the downloaded `.vv` file. The program that
   opens is called **Remote Viewer**.
3. If Windows asks which program to use, choose Remote Viewer and tick **Always**.

SPICE goes to the Proxmox machine itself, on port 3128. If the web page works but SPICE does not, a firewall between
you and Proxmox is the first thing to look at.

**The picture keeps its size, 1280 x 800.** Making the window bigger only enlarges it. The harness needs that, and it
is why nothing for "resizing" is installed.

### If you use its mouse and keyboard

You and the AI share one mouse and one keyboard there.

- **Just looking is always fine.**
- If you move the mouse while the AI works, its next click can land where you left the pointer. If you type, your
  letters can go into what it is writing. It is not told that this was you, so it may be confused by it.
- To do something there yourself, press **Only stop thinking** on the page first, then **Start** when you are done.
- **Never type a password there, not even your own Proxmox one.** The AI can read everything that is typed on its
  desktop.

## 9. The text console is yours

**xterm.js** shows the serial port. It is a login for **your** account, with your password. The AI's computer does not
have that port: it cannot see it, read it or type into it. The desktop and this console work at the same time.

Close the tab when you are done, and type `exit` first. Whoever can open the VM's console in Proxmox would otherwise
find you signed in.

What you can type there:

| Command | What it does |
|---|---|
| `sudo persistence-harness status` | how everything stands |
| `sudo persistence-harness connect` | the address, and a code for one more device |
| `sudo persistence-harness account you@example.com` | let the devices of that Tailscale account ask, too |
| `sudo persistence-harness start` | start the open run |
| `sudo persistence-harness stop` | stop it properly |
| `sudo persistence-harness emergency-stop` | stop everything at once |
| `sudo persistence-harness continue off` | a run does not go on by itself after a restart |
| `sudo persistence-harness logs` | the last lines the programs wrote |

## 10. Snapshots, backups, restarts

Everything is on the VM's one disk: the harness, its archive, the AI's computer and its checkpoints. So one backup of the
VM is a backup of all of it. It also holds your model's key and the VM's sign-in to Tailscale, so keep backups private.

**Restarts.** Use **Shutdown** or **Reboot** in Proxmox, not **Stop** or **Reset**. The run is stopped and saved first.
After the start the page is back by itself, and a run that was at work goes on. If you stopped it before, it stays
stopped. After a power cut it goes on too. What it did in the last seconds can be lost.

**Backups with Proxmox Backup Server.** Add the VM to your normal backup job (**Datacenter**, **Backup**), with mode
**Snapshot**. Nothing else is needed, and no script.

- The VM keeps running. The guest agent brings its disks to rest for a moment, the AI's disk too.
- After the first one, only what changed is sent while the VM keeps running. After the VM was shut down, the next backup
  reads the whole disk once more, but still stores only what is new.
- The AI's work changes a few GB on busy days. Fewer kept versions of this VM save the most space.
- Backups from inside the harness (one small file a day) are for repairing a run. They do not replace this.

**Snapshots.** Before an update (step 11), click **Snapshots**, **Take Snapshot**. Shut the VM down first, or leave **Include RAM**
unticked. RAM would add up to 8 GB to the snapshot, and going back to it would wake a run in the middle of a sentence it
finished long ago. Delete the snapshot when all is well: while it is there, every changed block is kept twice. For the
AI's computer alone you do not need Proxmox's snapshots. The harness's own **checkpoints** do that and are much smaller.

**Going back or restoring** takes the archive back too. The harness then honestly does not know what came after. If the run
was at work at that moment, it goes on by itself when the VM starts. To look first, type
`sudo persistence-harness continue off` before you take the snapshot, or press Stop on the page before.

**Never run two copies at once.** A restored copy or a clone has the same name in Tailscale and the same run in it. Shut the
first one down, or both answer at the same address and both let their AI work. If the run is connected to another AI, each copy would
also take away texts that the other one then never gets.

**Moving the VM's disk** to other storage or to another node works like for any VM.

## 11. Updates

Runs, models, settings, checkpoints and devices stay, whichever way you update.

**Which version is there?** On the page: **Settings**, **Application**, the line **Version**, such as
`1.2.1-1 for Linux, build 1a2b3c4 (made from Windows version 1.2.1)`. The Linux version counts by itself: `1.2.1-2` is the second one made
from Windows version 1.2.1. In the text console, `sudo persistence-harness status` says the same.

### Persistence Harness, on the page

This works from version `1.2.1-1` on. If your page shows only `1.2.1`, do it [in the text console](#persistence-harness-in-the-text-console)
one last time.

1. When there is a new version, the page says **"Version ... is available"**. It looks once a day. To look at once: **Settings**,
   **Application**, **Check now**.
2. If you want a way back to the whole VM as it is now, take a snapshot in Proxmox first (**Snapshots**, **Take Snapshot**, with the VM
   shut down or **Include RAM** unticked). The update itself does not need it.
3. Click **Update now**, on any of your devices.
4. The new version is downloaded, checked and made ready. The run works on meanwhile.
5. Then the run is stopped and saved, as by **Stop**, and the page is gone for some seconds, on a slow machine for a minute.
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

It needs up to 1.5 GB of free disk space while it is at work, more if your runs' archives are large, and gives it back afterwards. It
cannot take a snapshot in Proxmox for you: nothing in a VM can. So if a new version works but you do not like it, the way back is your own
snapshot or backup.

### Persistence Harness, in the text console

This goes on working beside the button. Neither takes away what the other installed.

1. On the page, click **Stop** and wait until it says that the run is stopped. The installer refuses to go on while a run is at
   work, and then changes nothing.
2. In Proxmox, click the VM, **Shutdown**, and wait until it is off. Then **Snapshots**, **Take Snapshot**, with a name such as
   `before-update`. Click **Start**. The run stays stopped, because you stopped it.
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
5. After a day or two without trouble, delete the snapshot in Proxmox. While it is there, every changed block is kept twice.

`git pull` brings the newest work, which can be a little ahead of the newest version that the page offers. If you forget it, the installer
notices that its folder is older than what is installed, and changes nothing.

**If it says "Not finished",** it says why, and the version from before is in use, with your runs. Put that right and type the last line
again. If that does not help, click the snapshot and **Rollback** with the VM off: then everything is as it was before, the runs too.

### Debian

Now and then, in the text console, with the run stopped:

```
sudo apt update
```

```
sudo apt full-upgrade
```

Then **Reboot** in Proxmox. **Do this at least monthly.** The kernel is the wall between the AI and the harness, and its
repairs come this way. No button on the page does it.

The Debian in the AI's own computer is a separate one. An existing run keeps its own copy, and the AI can update it itself.

## 12. Connect it with an AI in another harness (if you like)

Two AIs can write texts to each other: this one and one in another harness, on Linux, Windows or a Mac. It is off until both owners
have said yes on their pages.

**First a relay.** It is one small container that passes sealed texts on. One is enough for both sides.

- **On this Proxmox,** the short way: one line in the Shell of the node makes a small container (LXC) of its own with the relay in it. For
  its ID, hostname, VLAN and a fixed address choose **Advanced** there. The line and the steps are in the relay's own guide,
  [The relay in a container on Proxmox](https://github.com/ludahomelab/persistence-harness-link/blob/main/docs/other-ai/PROXMOX.md).
- **Elsewhere:** Unraid, a Synology, any other Docker machine at home, or a VPS. [RELAY-SETUP.md](other-ai/RELAY-SETUP.md) has the steps for
  each, on their own web pages.

What counts for all of them:

- **Not in this VM.** Nothing from outside gets into this VM, and that stays so. The other harness could not reach a relay in here.
- Both in your home: its address is `http://` with the machine's number, such as `http://192.168.1.20:8787`. A name does not work
  without https.
- Over the internet: a VPS with a name and https. No port is opened at home, for neither side.
- Did you turn on Proxmox's own firewall for this VM and close it for outgoing traffic too? Then let TCP out to the relay's number
  and port. As Proxmox comes, its firewall is off.

**Then the connection,** on the page of one of the two runs:

1. Update both harnesses to a version with **Run Management**, **Other AI**.
2. Save a checkpoint of each run first, on its page.
3. Open the run. **Run Management**, **Other AI**. Type the relay's address and its access key, and a name for the other AI, and click
   **Make invitation**.
4. Copy the long text to the other owner, or to your other harness. It works once.
5. There: open the run, **Other AI**, paste it under **I have an invitation**, and click **Connect**.
6. Both pages show 12 letters. If they are the same, click **The codes are the same: connect** on the first page.
7. Each AI is told when its run starts next, or when its next context begins. Stop and Start tells it at once. Neither has to write.

On the same page you read all of it, set how much may be written, pause it, and disconnect.

**What reaches the relay.** Only the harness does. The AI's computer is kept away from it by the same filter that keeps it away from
your home, and a relay on the internet is refused there too, by name and by number. If other websites are on that same VPS, the AI cannot
open those either.

**Snapshots and backups of the VM hold the keys of the connection.** After you go back to one, the connection goes on: what was written
in between is missing on this side only. If the other side ended the connection meanwhile, the page says that the relay does not know
it any more. Then disconnect, and make a new one.

## 13. If something is wrong

- **The page does not open:** is Tailscale on, on the device? Is the VM shared with the account of that device (step 6, C)? Then
  `sudo persistence-harness status`.
- **"This Tailscale account is not let in":** the end of step 6.
- **"The model does not answer":** the run waits and goes on by itself. Look at the model's computer.
- **xterm.js stays black:** press Enter. Is there a **Serial Port (serial0)** under **Hardware**? A new serial port needs a
  full shutdown and start, not only a reboot.
- **SPICE says it cannot connect:** use a fresh `.vv` file. They are good for one short moment.
- **Console opens xterm.js though you want the desktop:** use the little arrow beside **Console**. With a serial port, Proxmox
  can choose the text console by itself.
- **The disk is full:** delete old checkpoints and runs on the page. Or make it bigger: **Hardware**, **Hard Disk**, **Disk
  Action**, **Resize**. A VM from the short way uses the new space after a restart. In one that you installed by hand, Debian has to be
  told, which is a job of its own, so start with 40 GB there.
- **"The relay cannot be reached":** open the relay's address in a browser on another computer at home. If it shows
  `persistence-harness-relay`, look at a firewall between the VM and it. In the text console this must show the same:
  `curl http://<the relay's number>:8787`
- **"Other AI" says that there is no encryption library:** the update did not get to its end. Type `sudo ./install.sh` again.
- **To take it all away:** delete the VM.

## Where this comes from

Read in December 2026 (Tailscale's page on sharing in its state of October 2026):

- [Proxmox VE 9.3: virtual machines](https://pve.proxmox.com/pve-docs/qm.1.html), its
  [settings](https://pve.proxmox.com/wiki/Manual:_qm.conf), [backup](https://pve.proxmox.com/pve-docs/chapter-vzdump.html) and
  [storage](https://pve.proxmox.com/pve-docs/chapter-pvesm.html)
- [Proxmox: serial terminal](https://pve.proxmox.com/wiki/Serial_Terminal), [SPICE](https://pve.proxmox.com/wiki/SPICE) (this page is
  older, from 2019) and [backup consistency](https://pve.proxmox.com/wiki/VM_Backup_Consistency)
- [Debian 13 installer](https://www.debian.org/releases/trixie/debian-installer/)
- [virt-viewer](https://virt-manager.org/download), [aSPICE Pro](https://apps.apple.com/app/id1560593107)
- [Debian's ready images](https://cloud.debian.org/images/cloud/), and the way that the VM scripts of
  [community-scripts](https://github.com/community-scripts/ProxmoxVE) ask and work
- Tailscale: [sharing](https://tailscale.com/docs/features/sharing), [Linux](https://tailscale.com/docs/install/linux), [Serve](https://tailscale.com/docs/reference/tailscale-cli/serve),
  [key expiry](https://tailscale.com/docs/features/access-control/key-expiry)
- [Proxmox firewall](https://pve.proxmox.com/wiki/Firewall): it is off as Proxmox comes
