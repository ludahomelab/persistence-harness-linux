# Decisions

Every choice that was made while building the Linux version, and why. Nobody was asked on the way; this
is the place to disagree with one.

## One VM or two

**Built: one VM, with the AI's computer as a closed box in it.** The first idea, to run the AI as just
another account on the same Debian, was tested on paper and dropped. An account without `sudo` cannot
have "a computer of its own" (it could not install a program), and an account with `sudo` could simply
stop the harness. A box with its own list of accounts solves both: the AI is root in there and nobody
out here.

**Two VMs would be the stronger wall**, and this is the honest difference:

| | One VM (built) | Two VMs |
|---|---|---|
| Between the AI and the harness | One shared Linux kernel, with a box around the AI | Two kernels, with Proxmox between them |
| A bug in the kernel, used on purpose | Could reach the harness, its archive and the stop buttons | Stays in the AI's own VM |
| What the AI may do on its computer | sudo, but no kernel, no network settings, no Docker | Everything |
| Emergency stop | From the page, the console, or by stopping the VM in Proxmox | The same, but the harness would need a key to Proxmox to do it itself |
| Snapshots of the AI's computer | The harness makes them itself, with the run's own state | They belong to Proxmox, and would need the same key |
| Memory and disk | One Debian and a small second file system | Two whole machines |

The last three rows decide it for normal use. With two VMs the harness could only switch, freeze, look at
and take back the AI's computer through Proxmox, with a password for Proxmox stored next to the AI. That
is a new risk that one VM does not have. If the wall between the AI and the archive matters more to you
than all of that, two VMs are better.

## The box

- **systemd-nspawn, not Docker, LXC or Podman.** The AI's computer must start like a computer, with its
  own services and logins. nspawn is made for that, is part of Debian and needs no daemon of its own.
- **Unprivileged, with a fixed range of account numbers** (720896000 to 720961535). systemd's own
  automatic choice could change between starts, and files would belong to the wrong account.
- **The AI keeps `sudo` in its box.** On Windows it has it, and most of what it does with a computer
  (installing programs) needs it. `install.sh --ai-without-admin` makes a box without it, for a smaller
  surface towards the kernel.
- **No network card in the box**, not even a filtered one. A firewall that is right today can be undone by
  the next rule somebody adds. A card that is not there cannot be misconfigured. This also means that no
  firewall rule is needed on the VM, and none is made.
- **Kernel calls that are not needed are off** (`bpf`, `io_uring`, `perf`, `userfaultfd`, keyrings). They
  are where many of the kernel's past holes were. Making new user namespaces stays allowed, because
  Firefox's own sandbox needs it.
- **The disk of the AI is a qcow2 file with snapshots in it**, as on Windows. So checkpoints, "back to
  this point" and "from a clean machine" work with the harness's own code.
- **24 GB is the most that the AI's disk can grow to.** The file only takes what is really used.

- **The box's memory has one hard limit and no "slow down first" limit.** With the second one
  (`MemoryHigh`), one greedy program made the whole box crawl for minutes in the test. With the hard limit
  the kernel ends that one program and the rest goes on.
- **The AI's disk is made in a private corner of the installer** (a mount namespace of its own), and read
  back afterwards. In the test, another service held on to the half-made disk, and its last files were
  lost without an error.

## Two models in one run

Version 1.3.0 can put two models into one run, which write to each other. On Windows each of them can have a virtual machine.

- **Each of the two gets a computer of its own**, a second box in the same VM, and not a second account in the first one. An AI has
  `sudo` in its box, so with one box for both, each could read and change all that the other has. The Windows version promises that
  neither sees the other's notes, files or screen. Two boxes keep that promise.
- **The two boxes share nothing with each other:** accounts (the second has the next 65536 numbers), disk, screen, door, web filter, log,
  marks and stop counts. Only the harness reaches both. What one wants to tell the other goes through the harness's own tool.
- **The second box begins from the same clean system as the first**, by its name, without a copy. So a second computer takes no space until a run has
  one. A second name for the same file (a hard link) was tried and dropped: the harness refuses such a file on purpose, also in the
  older version that an update that failed goes back to.
- **It is there without a question.** On Windows a second machine has to be loaded and built, with an administrator's yes. Here it is a
  few folders and keys, made when the program starts.
- **Its screen is drawn in memory** (Xvfb) and seen on the page. The VM has one screen card, and it shows the first AI's desktop, so that
  the screen in Proxmox stays what it was. A second card would have to be added to every VM by hand.
- **Memory: 12 GB or more for a VM that is to have a pair.** The harness keeps 3.5 GB for itself and the system and shares the rest. A
  computer for an AI gets 2 GB with 8 GB in the VM, which is the least, 4 GB with 12 GB, and 6 GB with 16 GB. If both would not fit, the page says so before the run is made.
- **Disk: each of the two can grow to 24 GB.** They only take what they use. 64 GB for the VM leaves room for both and for the archive.
- **The emergency stop takes both**, one after the other, and a stop of one side only its own. After a restart of the VM each side goes on
  only if it was at work.

## The harness

- **The layer under the harness was swapped, not the harness.** `linux/guest.py` speaks QEMU's language on
  QEMU's sockets. More than 95 % of the program is the code that runs on the PC today, so its fixes and
  its tests stay valid.
- **The Mac port's way (an account in a sandbox, without a machine) was not used** for the AI's commands.
  It has no desktop and no admin rights, and its wall is thinner. Its idea of one file per system
  (`unix_runtime`, `sys.platform` seams) was used.
- **Python 3.13 from Debian**, not 3.14 as in the Windows installer. It comes with Debian's security
  updates. One file needed a line for it.
- **One small program with root's rights** (`linux/rootd.py`) instead of `sudo` rules. It knows eight
  orders without free text. A `sudo` rule for `systemd-nspawn` would have been the same as giving root
  away.
- **Two services for one harness.** The web filter may not reach the home network, the model connection
  must. Splitting them lets the kernel enforce it.
- **The search memory is downloaded by the installer** (1.3 GB, the same model and the same check of its
  content as on Windows). A run cannot start without it.
- **After a restart, a run that was at work goes on by itself.** On a PC the owner is there to press
  Start; a VM restarts at night, after a backup or a power cut. What was stopped on purpose stays
  stopped. There is a switch for it.

## Screen and consoles

- **Xorg runs in the VM, not in the box**, and without root. The harness keeps its eyes and hands even if
  the AI breaks its desktop, and the owner sees the screen in Proxmox.
- **1280 x 800, fixed.** It is the size of the Windows version, and the models were prompted for it.
- **No `spice-vdagent`**, no clipboard, no shared folder. Asked for. Debian's installer can add
  that package by itself when it sees a SPICE screen, so the installer of the harness takes it out again.
- **The AI's desktop cannot switch to the text consoles** (`-novtswitch`). Otherwise its keys could.
- **The owner's account is the one made in Debian's own installer.** The installer of the harness makes
  no account and asks for no password; it only checks that there is one with `sudo` and a password.

## The network

- **Public name servers (1.1.1.1 and 9.9.9.9) for the AI**, asked by the filter. The home's name server
  would tell the AI the names of the machines at home.
- **Remote access is Tailscale only**, the harness's existing way. Opening a port at home, even with a
  password, would be a second way with its own mistakes.

## The connection to an AI in another harness

- **Link was merged, not rebuilt.** The same files as on Windows, so both sides stay able to speak with each other, and a repair on one side is
  a repair on the other. What is different here is in the Linux files.
- **The AI's computer is refused every relay, also one on the internet.** For one at home the walls were there already. A relay on a VPS is a
  public address, which the filter let through. Now the filter looks into the store of the connections before each request and refuses the
  relay by its name and by every address of that name. It reads the store itself, so nobody can forget to tell it. The addresses are
  what both public name servers say, asked again each minute. A name whose addresses change from one question to the next can have one that the
  filter has not been told. A relay of one's own has one address, so this leaves out only big websites, which are no relays.
- **The whole address is refused, not only the relay's port.** With a name and https all sites of a web server share one port, so the
  relay's port alone cannot be told apart. The price: other websites on that same VPS are closed to the AI too.
- **If the store cannot be read, the AI's internet is off,** as for every other question that the filter cannot answer. The reason is in the
  list of refused requests.
- **The server of the AI's own model is shut to its commands as well,** by its name and its addresses, also when it is a cloud service. So the AI
  cannot read other pages under that very name either. The filter reads the address in the run's settings before each connection, because
  Stop and Start know the filter by its exact arguments, and a new one would keep them from finding it.
- **The numbers of messages follow the clock.** A VM gets snapshots and restores, more than a PC does. After one the harness has forgotten which
  numbers it used, and the other side refuses a number that it saw. A number that is never below the time in milliseconds cannot come
  twice. The other side needs no change for it, so this also works with the Windows version as it is.
- **The relay does not belong in this VM.** Nothing from outside comes into the VM, only Tailscale. A relay here would need an open port.
- **After an update the page comes back even if the update broke off,** and new Python packages are loaded before the program is replaced.

## Updates from the page

- **A service of its own with root's rights, and `rootd` stays as it is.** The program belongs to root, so only root can replace it.
  `ph-update` is started by a connection to a socket, and that is all that anybody can say: no version, no address, no option. Its words
  are thrown away unread. What is loaded, and from where, is written in the program (`linux/releases.py`).
- **Who may press the button: every device that you let in.** Such a device has full control of the harness anyway. There is no window
  at the VM that could be kept for it, and you open the page only from other computers. The worst that a stolen device could do with it is
  to install the newest release of your own repository. The AI has no way to the page, to the socket, or to root's answers, and what it
  writes is shown as text.
- **A new version is a release, not a commit on main.** Work in progress is pushed to main. A release is made by GitHub's test machines
  alone (`.github/workflows/release.yml`), when `linux/release.json` got a new number and every test passed on exactly that commit.
- **Numbers of its own:** `1.2.1-3` is the third Linux version made from Windows version 1.2.1. The page also shows the build. Only the
  page reads this number. Whether a run may be started by an older program, checkpoints and Link go by the build and by forms of
  their own, and that was so before.
- **How the VM knows that it got the real thing:** it asks one fixed address over https, compares the SHA-256, and takes only a program whose
  own mark has the same commit and a later time than the installed one. That finds damage, mix-ups and old versions. It does **not** help
  against somebody who can make releases in the repository, which means your account at GitHub or GitHub itself. **A signature with a key that only you
  hold would close that**, as for the Windows installer: each release would then wait for you to sign it by hand. It is
  not built, because the key has to be made and kept by you, and because the three lines with `git pull` trust GitHub in the same way.
- **What the release says of itself is loaded by an account without rights** (`nobody`), and root only takes what comes out. Root writes nothing
  into the harness's own folders, where another account could have put a link.
- **Everything is made ready while the run works on**, also new Python packages. So a lost connection or a full disk never costs a run
  anything, and the page is gone for about a minute only.
- **The run is asked to stop, never made to.** The page's Stop ends a run by force when it has not ended after about three minutes. For an
  update nobody has to hurry: after 15 minutes the update is given up instead. The AI's computer is shut down as by Stop.
- **The run goes on afterwards only if it was at work**, and also when "Go on after a restart" is off: a click on "Update now" is no restart.
- **Old and new change places in one step of the kernel** (`renameat2`), so there is no moment without a program. A journal says that
  the change is not finished, and as long as it is there, everything ends in the version from before: after a fault, after the end of the
  updater, and after a power cut, at the next start of the VM.
- **The new version has to show its page before it counts.** Until then it lets no run go on. If the page does not come within four
  minutes, the version from before is put back, with a copy of the databases and settings from the moment before. The copy is made first and deleted
  afterwards. If there is no room for it, nothing is updated. A run's disks and checkpoints are not in it: no version touches
  them before a run starts.
- **After the page is there, there is no way back by itself.** A fault that shows only later would have to be undone with the AI's work of
  that time. That is for a snapshot in Proxmox, which nothing in the VM can make: it would need a password for Proxmox beside the AI.
- **The three lines use the same way**, so a fault there ends in the version from before too. A clone that is behind
  does not take a newer version away. `sudo ./install.sh --older` does it on purpose.
- **Debian's updates stay yours.** An update of the harness installs a Debian package only if one is missing.

- **What has to be known before the click stands beside the button.** A line of the notes that begins with "IMPORTANT:" is shown openly, the others
  behind "What is new". Pages older than 1.3.0 show all of it there only, so such a line comes first.
- **While a release is tested, the branch `being-released` stays on its commit.** GitHub's own programs may make a release of a commit with other
  workflow files than `main` only if a branch or a tag points to it. Without that, a push to `main` in the meantime stopped `1.2.1-2` at the last step.

## Testing on real hardware with two VMs

- **One Claude Code session, in the VM that is not restarted.** With one in each VM, every restart would end the one that tests it, and two
  would change the same program at once.
- **Never signed in where the AI will live.** Claude Code reaches that VM by SSH, with a key that only the tests know. Signing out leaves
  copies in transcripts, and in snapshots and backups. A VM that never held the sign-in has nothing to forget.
- **Back to an empty Debian in the end,** by a snapshot from before the tests. That is surer than any cleaning up. `access.sh close` is for when
  there is no such snapshot, and `access.sh check` shows in both cases what is left.
- **`sudo` without a password, only for the tests.** The other way would be a password in a chat.
- **A deploy key for GitHub,** because it works for one repository and can be deleted with one click. A GitHub sign-in would open all of them.
- **The first round before the next Windows version is merged, the second after it.** A fault that belongs to the hardware is easier to find
  while nothing else changes, and the step between the two is a real update.

## Which run is which, after a restart too

- **A run is known by its path, by the number of each of its files, and by the moment each of them was made** (`disk()` and `made()` in
  `harness/place.py`). All three lie on the disk with it. They stay through a restart, a new place of the disk, a bigger disk, and a
  restored backup or a clone of the whole VM. A copied folder has other ones, so a run whose folder or archive is a copy is refused as before.
- **The number of the disk is not written down any more.** The system gives it anew at each start, in the order in which the disks answer. With one
  disk it is always the same. With a second one, or on Btrfs or ZFS, it may change at any restart, and the page then opened no run:
  "The registered storage roots have changed". Windows keeps its own number of a disk, and there nothing was changed.
- **Not the file system's own name (UUID) in its place.** It would also tell a copy of the whole disk from the disk, but some file systems have none,
  and it is changed on purpose for a second copy of a disk. The page would then refuse runs that are all right.
- **Runs from before come along once, at the first start of the new version.** What they were registered with is a sum over the old form. So the program
  makes that form again with every number that a disk can have (about 16,000, in 0.03 seconds) and compares. Only the number may differ. A
  run that differs in anything else is refused as ever. One whose disk is not connected at that start comes along when it is.
- **The same for planned messages, the plan of backup checks, and the record of commands,** which were bound to that number too. Without it a planned
  message would have been held as another run's.
- **The way back** is the copy of the databases that an update keeps: the version from before finds what it wrote itself. A version before `1.2.1-2`
  that is put in by hand later opens no run that a newer one has opened. Use the snapshot from before the update then.

## Backups on a second disk

- **A folder that the harness may not write to is refused when it is chosen,** with the one line that allows it. Otherwise the first sign of
  it would be a failed backup, ten minutes into a run. The harness does not change the rights of a disk by itself.
- **A disk that is not connected is no reason to write elsewhere.** A run that had its backups there says that they are gone, and makes no new folder
  of that name on the VM's own disk.

## The installer for Proxmox

- **One script in the style of the VM installers of community-scripts, but none of their code.** Theirs installs programs on the Proxmox machine
  to change Debian's image there, and loads its parts from their servers while it runs. This one may leave nothing on Proxmox, and is one
  file that can be read before it is used.
- **Debian's ready image `generic`,** and not Debian's installer run by a script: it is one download with a checksum, and there is no installer that
  could stop with a question. Not `genericcloud`, whose kernel lacks the driver of the SPICE screen (qxl), and not `nocloud`, which starts
  with a root account without a password.
- **The password goes through Proxmox's guest agent,** by standard input and already scrambled. Proxmox's own cloud-init field would keep it in
  the VM's settings and on a small disk for good. The small disk for the first start is this script's own, holds no secret, and is deleted
  after the first start.
- **What is special to that image is taken out again:** cloud-init, the SSH server, and automatic updates, which could restart programs under a
  run. What stays different is netplan for the network, and that the file system grows with the disk after a restart, which is useful.
- **The VM is made without a disk first.** From then on it carries a mark of this script, and only a VM with that mark is ever taken away again.
  A number that has an old disk lying on a storage is refused, so nothing of somebody else's can be deleted.
- **The snapshot `clean` only for the plain Debian.** For the whole harness it would keep every changed block twice from the first day.
- **SSD emulation is on** (asked for). Discard and the weekly trim do not depend on it, and nothing in the harness asks what kind of disk it has.
- **DHCP only.** The address of a VM is better fixed in the router, where the other addresses are. The script shows it at the end.
- **The VM's Tailscale account is another one than that of the owner's devices** in the guide's main way (asked for). `connect` says before it
  shows a code which accounts can use it. Letting an account in stays with the VM's console.
  The page that a device with another account gets names the two lines to type there, and with them the program. On Windows it does not name
  it. Here the other account is most often the owner's own, and only somebody whom Tailscale lets reach the VM sees that page.
- **The script puts Tailscale into the VM and lets the devices' account in, but signs nothing in.** The sign-in belongs to the VM's own account and
  to a person, so it is the one line that is left: `connect`, which takes the owner through it. Tailscale comes by its own script, as in the
  guide. If it cannot be loaded, the VM is ready all the same.
- **When Proxmox refuses a question of the script, its own words are shown.** The first version took a missing answer for "there is no network
  bridge", while it had asked for a node in small letters whose name has capitals.
- **Its tests run on a real Proxmox VE,** installed from Proxmox's own ISO in a VM of GitHub's machines.

## Left out

Night mode (asked for), models that run in the VM itself (the model runs elsewhere), dictation (it is a
Windows program), signing in with a ChatGPT plan or Claude Code (they need a browser on the same
machine; a cloud model with a key works).

## The tests

- **A real Debian 13 VM on GitHub's test machines**, made with Debian's own installer, with the same
  screen card (qxl), serial port and disk controller that Proxmox gives. They have KVM. My own work place
  has not, and there is no Proxmox to test on.
- **An update is tried from the last version before,** with a run, a checkpoint and a file in the AI's computer, because somebody may
  have set up that version.
- **The relays of the tests are the ones of the guide:** the two files of `relay/` in containers beside the VM, the one with https with a
  certificate that the test vouches for.
- **Windows and Linux meet on one Windows PC of GitHub's.** The VM runs beside the Windows program, in Windows' own Linux part. Two PCs of
  GitHub's cannot reach each other, and a relay on the open internet only for a test was not wanted.
- **A made-up model server** that speaks the same language as the real ones, outside the
  VM, so that "the model is in the network" is tested too.
