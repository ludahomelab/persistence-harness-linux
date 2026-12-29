# Test it on your own hardware with two VMs

Two Debian VMs on your Proxmox. Claude Code works in the second one and tests the first one from there. Most of the
[checklist](CHECKLIST.md) needs nobody that way. What is left for you fits into one sitting at the end.

| VM | What it is |
|---|---|
| **harness-one** | The one that is tested, restarted and cut off. In the end it goes back to an empty Debian, and you set it up for real. |
| **harness-two** | Claude Code works here. It also plays the relay, the made-up model server and the other harness. In the end you delete it, or empty it too. |

**Why one Claude Code session and not two.** A test that restarts a VM would end a session that runs in it. From
harness-two, harness-one can restart as often as it likes. One session also means that nobody else changes the same
thing at the same time. And harness-one, where your AI will live, never holds a sign-in to Claude.

**Until the end, no real model and no real run in either VM.** Claude Code has administrator rights without a password
there. A made-up model is enough for its tests.

## 1. Make both VMs

1. Do steps 1 to 3 of [the guide](SETUP-PROXMOX.md) twice. Two things differ:
   - **Name** in Proxmox and **Host name** in Debian's installer: `harness-one` and `harness-two`. With the same name twice, the two
     would get in each other's way in Tailscale.
   - Use the same user name in both, if you like. Never `user`.

   Leave Debian's own desktop unticked in both, as the guide says. In harness-one the harness brings the AI's desktop with it.
   Claude Code in harness-two needs none: you talk to it in your browser or in the Claude app. When it installs the harness there too, for
   the tests of Link, harness-two gets an AI's desktop of the same kind. Until then both show a black login.
2. **Leave both out of your backup job until the end.** Click **Datacenter**, **Backup**, open the job and look at its selection. A job
   for **All** VMs takes new ones by itself. A backup made now would hold Claude Code's sign-in and an open door.
3. With both VMs shut down: click each one, **Snapshots**, **Take Snapshot**, name `clean`. Do this **before you sign Claude Code
   in**. It is the way back to a VM that never knew of these tests. Take no other snapshot of them until then.

**Is Claude Code in one of them already?** The program alone does no harm. If you have signed in, type `claude auth logout` first, then
`rm -rf ~/.claude ~/.claude.json`, and then take the snapshot.

## 2. Open the text console

Start both. The text console stays empty in a new Debian. For each VM, choose the arrow beside **Console**, **noVNC**, sign in
and type this one line by hand:

```
sudo systemctl enable --now serial-getty@ttyS0
```

**`ttyS0` ends in a capital S and a zero.** In noVNC they look like 5 and 0. If the command hangs, press Ctrl+C and check that. Did you
type `tty50`? Then turn that one off, or each start of the VM may wait for it: `sudo systemctl disable serial-getty@tty50`. Then type
the right line.

From now on use **xterm.js**, where you can copy and paste. Press Enter once if it is empty.

## 3. The way from the second VM to the first

**In both VMs:**

```
sudo apt update
```

```
sudo apt install -y git curl
```

```
git clone https://github.com/ludahomelab/persistence-harness-linux
```

```
cd persistence-harness-linux
```

**In harness-two:**

```
sudo ./tests/two_vms/access.sh second
```

It shows two things to copy: a line for harness-one, and a key for GitHub.

**In harness-one:** paste the line. It shows a line for harness-two.

**In harness-two:** paste that one. It says "The way to the first VM is open."

**On GitHub,** on the page of `persistence-harness-linux`: **Settings**, **Deploy keys**, **Add deploy key**. Title `harness-two`, paste
the key, tick **Allow write access**, click **Add key**. With it Claude Code can save repairs in this one repository, and
nowhere else.

**What this does.** It makes a key with which harness-two may sign in to harness-one, and lets your account use `sudo` in both
VMs without a password. So you never have to give Claude Code a password, and you never should. The SSH server in
harness-one takes that key and no password.

## 4. Start Claude Code in harness-two

Not in harness-one.

```
curl -fsSL https://claude.ai/install.sh | bash
```

```
exec bash -l
```

```
claude auth login
```

Copy the address that it shows into your browser, sign in, and paste the code back.

```
tmux new -s claude
```

```
claude remote-control --name harness-two --permission-mode auto
```

It asks whether you trust the folder, and the first time perhaps whether to turn on Remote Control. Say yes. (If it wants to be set up first, type
`claude`, answer its questions, leave with `/exit` and type the line again.) Then it shows an address. Open it on your computer, or look for `harness-two` on
[claude.ai/code](https://claude.ai/code) or in the Claude app. **Paste the prompt there,** and not into xterm.js: a long text can lose
letters on its way through a serial port.

Now you can close the console. Claude Code goes on in harness-two for as long as that VM is on. To look at it there again:
`tmux attach -t claude`.

**Auto mode** means that it works without asking you, and that a second look stops what seems dangerous. If it stops a step that the prompt
allows, it says so in the session. Then answer there what it may do, in your own words. **If harness-two was
restarted,** type the last two lines once more, after `cd persistence-harness-linux`, and paste the prompt again. It finds its own notes and goes on from there.

## 5. It works alone

The table at the end says what it does. It writes what it found into [REAL-HARDWARE.md](REAL-HARDWARE.md) and ends with "Ready for
you". You are needed before that only if both VMs are off or it says that it is stuck.

**Before or after the next Windows version is merged?** Both, and it does that by itself. The first round tests this version as it
is, because a fault found now costs less. When the Windows version with the repairs of Link is there, Claude Code merges it, updates
harness-one from the one to the other, which is a real update, and does the round again. Your own sitting comes after that, so you do it once.

## 6. Your sitting

Do this when it says "Ready for you".

**Make harness-one real:**

1. Click harness-one, **Shutdown**, then **Snapshots**, `clean`, **Rollback**. Then remove that snapshot. Everything of the tests is gone
   with it: the key, the rule for `sudo`, the SSH server, the made-up runs.
2. Start it and go through [the guide](SETUP-PROXMOX.md) from step 4 to step 8: the program, your Tailscale, your own model.
3. **Look whether the VM is really clean.** In xterm.js, in the folder `persistence-harness-linux`:

   ```
   sudo ./tests/two_vms/access.sh check
   ```

   It must say **"Nothing of the tests is left in this VM."** Otherwise it names each thing that is there. Do this before you start a run.
4. Do these steps of the [checklist](CHECKLIST.md), in this order: **2 to 5, 9 to 15, 21 to 23, 29 to 32**, and **33** a day later.
5. Put harness-one into your backup job.

If a step fails, write its number and what you saw into the session on harness-two. It repairs it in the repository, and you update
harness-one with step 11 of the guide.

**Then close harness-two:**

1. Write "Close" in the session. It saves its last notes and says when it is done.
2. In its console, press Ctrl+C in tmux, then type `claude auth logout`.
3. On GitHub, **Settings**, **Deploy keys**: delete `harness-two`.
4. **Delete the VM in Proxmox.** Or keep it as a second harness: shut it down, **Rollback** to `clean`, remove that snapshot, and set it
   up from step 4 of the guide. Then type the same `check` there.

**If you want to be sure about the sign-in:** on claude.ai, **Settings**, **Account**, there is **Log out of all devices**. It signs you out
everywhere, so you sign in again on your own computers.

**If you cannot go back to `clean`** (no snapshot, or one that was taken too late): type
`sudo ./tests/two_vms/access.sh close` in both VMs. In harness-two also `claude auth logout`, then `rm -rf ~/.claude ~/.claude.json ~/.local/bin/claude ~/.local/share/claude`. Then
`check`. Snapshots and backups that you took meanwhile still hold all of it: delete them.

## Who does which step of the checklist

| Steps | Who | How, or what is needed |
|---|---|---|
| 1, 6, 7, 8 | Claude Code | Looks at the same things from inside the VM |
| **2, 3, 4, 5** | **You** | On the way through the guide |
| **9 to 14** | **You** | The screens on your Mac and PC, and the clipboard |
| **15, 22** | **You** | With your own model. A made-up one cannot answer that |
| 16 to 20 | Claude Code | |
| **21** | **You** | A download on your own computer, through Tailscale. Claude Code tries it inside the VM |
| **23** | **You** | Only you know Proxmox's address. Claude Code tries the router, harness-two and harness-one itself |
| 24 to 28 | Claude Code | 26 from harness-two, which is another computer in your network |
| **29 to 33** | **You** | Buttons of Proxmox, your backup server, and a day of time |
| 34 to 38 | Claude Code | From the version before Link to this one, then to the newest |
| 39 to 44, 46 to 52, 54 | Claude Code | With a relay of its own in harness-two, and a real harness in each VM |
| 45, 53, 55 | Later, if you connect two for good | 45 needs a real model on both sides, 53 a snapshot in between, 55 a VPS |

That is 33 steps for Claude Code, 19 for you, and 3 for later. In the first sitting (parts 1 to 4 above) you do none of them.

It also does what the checklist does not have: a run that goes on for a night, a power cut, the space that deleted files give back to your
storage, and the walls with an SSH server and a relay right beside the AI's computer.

## Where this comes from

Read in December 2026: Claude Code's pages on [setting up](https://code.claude.com/docs/en/setup),
[signing in and out](https://code.claude.com/docs/en/authentication), [Remote Control](https://code.claude.com/docs/en/remote-control) and
[auto mode](https://code.claude.com/docs/en/auto-mode-config), and GitHub's on
[deploy keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys). The way in and out was
tried with two Debian 13 containers ([the workflow's page](https://github.com/ludahomelab/persistence-harness-linux/actions/workflows/two-vms.yml)), not on Proxmox.
