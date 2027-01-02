"""The page's words, for a program that lives in a VM and not on the PC in front of its owner.

The page itself (ui/static, app/static) stays one and the same file for Windows and Linux, so that a fix made
in one is a fix in both. What it says of Windows, of the PC and of the icon beside the clock is put right here,
as it is handed out. Only the program's own words go through this: never a message, a thought or a file."""

import re

# Whole sentences first. Each stands somewhere in the page now: tests/test_linux_words.py looks.
SENTENCES = (
    # the application's own settings
    ('["Start with Windows", "Opens the program when you sign in. A run is never started by itself."]',
     '["Go on after a restart", "The page always starts with the VM. When this is on, a run that was at work when the VM was '
     'shut down or restarted goes on by itself. One that you stopped stays stopped."]'),
    ('toggle("keep_awake"), ', ""),
    ("`Quit the program? A working run is stopped, with its computer.${S.info.afar ? \" You cannot open it again from here.\" : \"\"}`, \"Quit\"",
     '"Restart the program? A working run is stopped first, with its computer. The page is back after a moment.", "Restart"'),
    ('text: "Quit", "aria-label": "Quit the program"', 'text: "Restart", "aria-label": "Restart the program"'),
    ('"The program has ended. You can close this page."', '"The program starts again. Load this page once more in a moment."'),
    ('"The PC does not answer any more: the program has ended, or the way to it is broken."', '"The program starts again. Load this page once more in a moment."'),
    ('"Quit not confirmed. Check the icon beside the clock."', '"Not confirmed. Load this page again to see how it stands."'),
    ("Puts back a part that is missing, tests an engine of your own again after it was updated, or adds its own computer. Your runs stay as they are.",
     "To put back a missing part, run the installer again in the VM's console: sudo ./install.sh, in the folder you installed from. Your runs stay as they are."),
    ('el("button", { id: "app-add", type: "button", class: now.repair?.length ? "primary" : "", text: "Open…", "aria-label": "Open Repair", '
     'onclick: () => addOrRepair((words, problem) => say(words, problem)) })', 'el("span", { id: "app-add", class: "small muted", text: "in the VM\'s console" })'),
    ("This version does not look for new ones by itself. They are on the page of the project.",
     "This version does not look for new ones by itself. The setup guide says how to put in a newer one."),
    ("https://github.com/bricehoehn/persistence-harness/releases", "https://github.com/ludahomelab/persistence-harness-linux/releases"),
    ('text: "Quit the program" }), infoButton("quitting", "Stops the run with its computer, then closes the program. Closing the window does that too when nothing works. When something works, it asks.")',
     'text: "Restart the program" }), infoButton("restarting", "Stops the run with its computer, then starts the program behind this page again. To turn everything off, shut the VM down in Proxmox.")'),
    # a new version (linux/updates_here.py)
    ("When you open the window, and once a day while the program is open, it asks the project's page at GitHub which version is the newest. It sends nothing about you, your PC or your runs. GitHub sees your internet address, as every website does. Nothing is installed without your yes.",
     "Once a day it asks this version's page at GitHub which version is the newest. It sends nothing about you, the VM or your runs. GitHub sees your internet address, as every website does. Nothing is installed without your yes."),
    ("A new version is downloaded and installed when you press Update now. A run that works is stopped and saved first. The program closes for a moment and opens again. Your runs, models and settings stay. If it fails, the version you have goes on.",
     "A new version is downloaded, checked and installed when you press Update now. A run that works is stopped and saved first, and goes on by itself afterwards. Your runs, models and settings stay. If the new version does not work here, the one you have comes back by itself."),
    ("is stopped and saved first. You start it again yourself afterwards.", "goes on while the new version is loaded and checked. Then it is stopped and saved, and it goes on by itself afterwards."),
    ('loading: ({ version }) => [`Version ${version} is being downloaded`, ""]',
     'loading: ({ version }) => [`Version ${version} is being downloaded and checked`, "A run goes on meanwhile. Making it ready can take a few minutes after the download."]'),
    # what works without the page
    ("On the PC, “Stop the run” and “Emergency stop” at the program's icon beside the clock work without this page. Emergency stop is in the Start menu too.",
     "In the VM's console, “sudo persistence-harness stop” and “sudo persistence-harness emergency-stop” work without this page."),
    ("On the PC, “Stop the model” and “Emergency stop” in the program's folder work without this page.",
     "In the VM's console, “sudo persistence-harness stop” and “sudo persistence-harness emergency-stop” work without this page."),
    ("On the PC, Stop and Emergency stop at the program's icon beside the clock work without this page.",
     "In the VM's console, “sudo persistence-harness stop” and “sudo persistence-harness emergency-stop” work without this page."),
    ('or use “${name === "Emergency stop" ? name : S.info?.help ? "Stop the run" : "Stop the model"}” ${S.info?.help ? "at the program\'s icon beside the clock" : "in the program\'s folder"} on the PC',
     'or type “sudo persistence-harness ${name === "Emergency stop" ? "emergency-stop" : "stop"}” in the VM\'s console'),
    ("No answer from the PC. Use Emergency stop at the PC: right-click the icon beside the clock.",
     "No answer from the VM. Type “sudo persistence-harness emergency-stop” in its console, or stop the VM in Proxmox."),
    # models and keys
    ("http://127.0.0.1:8080/v1 for one on this PC, http://192.168.1.20:8080/v1 for one on another PC in your network",
     "http://192.168.1.20:8080/v1 for one on a computer in your network, with that computer's number"),
    (" The Strata app answers at http://127.0.0.1:47831/v1.", ""),
    ("For the Strata app and any other server that speaks the OpenAI chat form, on this PC, on another PC or online.",
     "For any server that speaks the OpenAI chat form, on another computer in your network or online."),
    ("Windows keeps it for your account on this PC.", "It is kept in this VM, where only the harness's own account can read it."),
    ("It is never shown again, stands in no backup, and the model cannot see it.",
     "It is never shown again, stands in no backup of a run, and the model cannot see it. A Proxmox backup or snapshot of the whole VM holds it."),
    ("the settings of the browser or of Windows", "the settings of the browser or of the device you are on"),
    # connections to other AIs
    ("Update the program. If it runs from its source, close it, delete the folder .venv in it and run from-source\\get-python.cmd again.",
     "Run the installer again in the VM's console: sudo ./install.sh, in the folder you installed from."),
    # health, storage
    ("In PowerShell, in the project folder:", "In the VM's console:"),
    ('placeholder: "E:\\\\Backups"', 'placeholder: "/mnt/backups"'),
    ('`${b.where.drive || "?"}${b.where.same_drive ? ", the same drive as the run. If that drive fails, both are gone." : ""}`',
     '`${b.where.same_drive ? "the same disk as the run. If that disk fails, both are gone." : "another disk than the run"}`'),
    ("on the same drive. Another drive is safer.", "on the same disk. A folder on a second disk of the VM is safer."),
    ("This is the same drive as the runs. If that drive fails, both are gone.", "This is the same disk as the runs. If that disk fails, both are gone."),
    ("The same drive as the run.", "The same disk as the run."),
    ("of backups that this Windows account may not open. That is so after a new installation of Windows. ",
     "of backups that the harness's own account may not open. That is so after the harness was installed in a new VM. "),
    ("start PowerShell as administrator, run ${d.locked.length > 1 ? \"these lines\" : \"this line\"}, then open this page again:",
     "type ${d.locked.length > 1 ? \"these lines\" : \"this line\"} in the VM's console, then open this page again:"),
    # remote access
    ("Install it from its website and sign in there, then come back.", "The setup guide says how to install it in this VM."),
    ("Open Tailscale from its icon beside the clock and sign in. Then check again.", "Type “sudo persistence-harness connect” in the VM's text console. It signs the VM in. Then check again."),
    ("Switch it on from its icon beside the clock. Then check again.", "Type “sudo persistence-harness connect” in the VM's text console. Then check again."),
    ("Windows did not allow this for your account. Run this line in PowerShell as administrator, then check again.",
     "Tailscale did not allow this. Type “sudo persistence-harness connect” in the VM's console, then check again."),
    ("Windows did not allow this for your account. Run this line in PowerShell as administrator, then switch off again.",
     "Tailscale did not allow this. Type “sudo persistence-harness connect” in the VM's console, then switch off again."),
    ("Only at the PC can it be switched on again.", "It can only be switched on again in the VM's console: sudo persistence-harness connect"),
    ("This PC has to be on, awake and signed in, with this program open.", "The VM has to be on, and signed in to Tailscale."),
    ("https://tailscale.com/download/windows", "https://tailscale.com/download/linux"),
    ("This can only be changed at the PC.", "This can only be changed in the VM's console: sudo persistence-harness account"),
    ("Or, at the PC, open Settings, Devices and add this account under \"Another Tailscale account\".",
     "Or let this account in: in the VM's console, type sudo persistence-harness account and this account's name, such as "
     "name@example.com. Then type sudo persistence-harness connect there for a code, and load this page again."),
    ("On this PC, use the program's window. If it is closed, click the program's icon beside the clock, or open it from the Start menu.",
     "Open it on one of your other computers, not in this VM."),
    ("Then press “Allow” at the PC, or on a device that is added already.",
     "Then press “Allow” on a device that is added already, or type the code that “sudo persistence-harness connect” shows in the VM's console."),
    ("Use Emergency stop at the PC.", "Type “sudo persistence-harness emergency-stop” in the VM's console, or stop the VM in Proxmox."),
    ("Look at the PC, or ask for a new one there.", "Get a new one with “sudo persistence-harness connect” in the VM's console."),
    # numbers of a run's own computer
    ("Windows and your other programs share them, so the PC may feel slow", "The harness shares them, so its page may feel slow"),
    ("for Windows, your other programs and the model. The PC may become slow.", "for the harness itself. The VM may become slow, or stop programs."),
    ("A computer inside this PC, sealed off, with a shell, a desktop and the web.", "A closed box inside this VM, with a shell, a desktop and the web."),
)
# Then the single words, in what is left.
WORDS = (
    (re.compile(r"\b([Aa])nother PC\b"), r"\1nother computer"),
    (re.compile(r"\bother PC\b"), "other computer"),
    (re.compile(r"\b([Oo])n (?:this|your|the) PC\b"), lambda m: ("In" if m[1] == "O" else "in") + " this VM"),
    (re.compile(r"\byour PC\b"), "this VM"),
    (re.compile(r"\bPC\b"), "VM"),
)


# What the harness writes in its log and its alerts names the Windows version's own files.
IN_THE_LOG = (
    (re.compile(r'"?Start the model\.cmd"?'), "Start on the page"),
    (re.compile(r'"?Stop the model\.cmd"?'), "Stop on the page"),
    (re.compile(r'"?Emergency stop\.cmd"?'), "“sudo persistence-harness emergency-stop”"),
    (re.compile(r"\bvm\\start\.ps1(?: -Internet)?(?: -TunnelUser harness)?"), "Start on the page"),
    (re.compile(r"\b(?:vm\\)?stop\.ps1"), "Stop on the page"),
)


def of_the_log(text: str) -> str:
    for old, new in IN_THE_LOG:
        text = old.sub(new, text)
    return text


def of_the_page(text: str) -> str:
    """The words of one of the page's own files, or of an answer that says why something was refused."""
    for old, new in SENTENCES:
        if old in text:
            text = text.replace(old, new)
    for old, new in WORDS:
        text = old.sub(new, text)
    return text


def of_a_file(name: str, body: bytes) -> bytes:
    return of_the_page(body.decode("utf-8")).encode("utf-8") if name.endswith((".js", ".html")) else body


def of_an_answer(said):
    """What the program says when it refuses. Everything else in an answer is the run's own."""
    if not isinstance(said, dict):
        return said
    if type(said.get("error")) is str:
        said = said | {"error": of_the_page(of_the_log(said["error"]))}
    if type(said.get("plain")) is str and "done" in said:
        said = said | {"plain": of_the_page(of_the_log(said["plain"]))}
    if "missing" in said and "relays" in said:  # (the page of a connection to another AI, ui/peer.py)
        now = said["connection"]
        said = said | {"missing": of_the_page(said["missing"])}
        if now:
            said = said | {"connection": now | {"problem": of_the_page(now["problem"])}}
    if type(said.get("lines")) is list and "done" in said:  # (how a start or a stop goes)
        said = said | {"lines": [of_the_page(of_the_log(line)) if type(line) is str else line for line in said["lines"]]}
    return said
