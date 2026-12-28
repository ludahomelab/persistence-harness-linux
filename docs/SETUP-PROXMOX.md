# Set it up on Proxmox

This guide makes one Debian 13 VM with Persistence Harness in it. It takes about an hour, most of it waiting.
Everything that can be done in the Proxmox web page is done there. Nothing is installed on Proxmox itself.

How to read it:

- **Click** or **choose** means the Proxmox web page.
- A grey box is typed in the VM's **text console**, one line at a time, with Enter after each line. Nothing in
  this guide goes into a file.
- Words in `<angle brackets>` are yours to replace, without the brackets.

**Tested?** The program was tested in a real Debian 13 VM with the same screen, serial port and disk type that
Proxmox uses, but not on Proxmox itself. The last page of this guide's sister,
[CHECKLIST.md](CHECKLIST.md), is how you find out whether it is right on yours.

## What you need

- Proxmox VE 9, with 40 GB of free space for the VM's disk on thin storage (after the installation, about 4 GB of it are really used).
- A computer or a cloud provider that runs the model. The VM does not run one.
- A Tailscale account (free for personal use). It is the only way to the page from your other computers.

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
- **Minimum memory the same as Memory** keeps the memory fixed. The harness plans with all of it.
- **8 GB** gives the AI's computer about 4.5 GB and the harness 3.5 GB. With 12 GB the AI's Firefox has more
  room. With 6 GB it works, but is tight.
- **CPU type host** is what was tested. If your cluster mixes Intel and AMD machines and you want to move the
  VM between them while it runs, choose `x86-64-v3` instead. Proxmox does not promise that such moves work.
- **40 GB** is enough: the AI's own disk can never grow past 24 GB.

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
  utilities**. You do not need an SSH server.
- **GRUB:** Yes, on `/dev/sda`.

Let it restart. You see a black screen with `login:`.

## 4. Open the text console

Click the **little arrow** beside **Console** at the top right of the VM, and choose **xterm.js**. Press Enter
once. It may stay empty until step 5 is done, because Debian does not use the serial port yet. In that case
choose **noVNC** there for this one step.

Sign in with your account. In xterm.js you can copy and paste.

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

1. In the text console, install Tailscale with its own official script:

   ```
   curl -fsSL https://tailscale.com/install.sh | sh
   ```

   ```
   sudo tailscale up
   ```

   Open the address that it shows on your computer and sign in.
2. On Tailscale's website, open **DNS** and check that **MagicDNS** and **HTTPS Certificates** are on.
3. Still there, open **Machines**, click the three dots beside `persistence-harness` and choose **Disable key
   expiry**. Otherwise the VM is signed out after some months (180 days, unless you changed it).
4. In the text console:

   ```
   sudo persistence-harness connect
   ```

   It shows an address and a code. The code works once, for some minutes. If Tailscale wants your agreement
   first, it shows a link for that.
5. On your Mac or PC, with Tailscale on, open the address and type the code. A new address can take a minute
   the first time.

The name of the VM and of your Tailscale network go into a public list of certificates. That is how HTTPS works.
Nobody can open the page because of it.

Type `sudo persistence-harness connect` again for each further device, or click **Allow** on a device that is in.

## 7. Add the model

On the page, click **Run Management**, **Models**.

- **A computer in your network:** **Add by address**, for example `http://192.168.1.20:8080/v1`. Its server has to
  listen on the network, not only on itself, and its firewall has to let the VM in.
- **The cloud:** **Add a cloud model**, with your key. The daily limit is on from the start. Look at it before you
  start a run.

It is tested once. Then make a run under **New run** and press **Start**.

## 8. Look at the AI's desktop

You see it on the page under **Screen**. You can also open the VM's real screen, in three ways. The screen is black
with a login while no run works, because the AI's computer is off then.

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

**Snapshots.** Before an update, click **Snapshots**, **Take Snapshot**. Shut the VM down first, or leave **Include RAM**
unticked. RAM would add up to 8 GB to the snapshot, and going back to it would wake a run in the middle of a sentence it
finished long ago. Delete the snapshot when all is well: while it is there, every changed block is kept twice. For the
AI's computer alone you do not need Proxmox's snapshots. The harness's own **checkpoints** do that and are much smaller.

**Going back or restoring** takes the archive back too. The harness then honestly does not know what came after. If the run
was at work at that moment, it goes on by itself when the VM starts. To look first, type
`sudo persistence-harness continue off` before you take the snapshot, or press Stop on the page before.

**Never run two copies at once.** A restored copy or a clone has the same name in Tailscale and the same run in it. Shut the
first one down, or both answer at the same address and both let their AI work.

**Moving the VM's disk** to other storage or to another node works like for any VM.

## 11. Updates

Debian, now and then, in the text console, with the run stopped:

```
sudo apt update
```

```
sudo apt full-upgrade
```

Then **Reboot** in Proxmox. **Do this at least monthly.** The kernel is the wall between the AI and the harness, and its
repairs come this way.

Persistence Harness: take a snapshot, stop the run, then in the text console:

```
cd ~/persistence-harness-linux
```

```
git pull
```

```
sudo ./install.sh
```

Runs, models and settings stay. The Debian in the AI's own computer is a separate one. An existing run keeps its own copy; the
AI can update it itself.

## 12. If something is wrong

- **The page does not open:** is Tailscale on, on the device? Then `sudo persistence-harness status`.
- **"The model does not answer":** the run waits and goes on by itself. Look at the model's computer.
- **xterm.js stays black:** press Enter. Is there a **Serial Port (serial0)** under **Hardware**? A new serial port needs a
  full shutdown and start, not only a reboot.
- **SPICE says it cannot connect:** use a fresh `.vv` file. They are good for one short moment.
- **Console opens xterm.js though you want the desktop:** use the little arrow beside **Console**. With a serial port, Proxmox
  can choose the text console by itself.
- **The disk is full:** delete old checkpoints and runs on the page. Or make it bigger: **Hardware**, **Hard Disk**, **Disk
  Action**, **Resize**. Debian has to be told to use the new space, which is a job of its own, so start with 40 GB.
- **To take it all away:** delete the VM.

## Where this comes from

Read in December 2026:

- [Proxmox VE 9.3: virtual machines](https://pve.proxmox.com/pve-docs/qm.1.html), its
  [settings](https://pve.proxmox.com/wiki/Manual:_qm.conf), [backup](https://pve.proxmox.com/pve-docs/chapter-vzdump.html) and
  [storage](https://pve.proxmox.com/pve-docs/chapter-pvesm.html)
- [Proxmox: serial terminal](https://pve.proxmox.com/wiki/Serial_Terminal), [SPICE](https://pve.proxmox.com/wiki/SPICE) (this page is
  older, from 2019) and [backup consistency](https://pve.proxmox.com/wiki/VM_Backup_Consistency)
- [Debian 13 installer](https://www.debian.org/releases/trixie/debian-installer/)
- [virt-viewer](https://virt-manager.org/download), [aSPICE Pro](https://apps.apple.com/app/id1560593107)
- Tailscale: [Linux](https://tailscale.com/docs/install/linux), [Serve](https://tailscale.com/docs/reference/tailscale-cli/serve),
  [key expiry](https://tailscale.com/docs/features/access-control/key-expiry)
