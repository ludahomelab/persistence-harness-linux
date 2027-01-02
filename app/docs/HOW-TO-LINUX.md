# Help

Every page explains itself: point at the small "i" beside a word. Here are the
questions that are left.

## How do I start?

1. Click "Run Management", then "New run". On the first day, add a model first: "Models", then "Add by address" or "Add a cloud model".
2. Give it a name. Everything else has a good value. You can change it.
3. Click "Start".

![The page of a new run](how-to/pictures/new-run.png)

It takes a minute or two until it thinks. Then you see its thoughts in "Live
view".

After the first start, prompt, "Own computer", "Sees messages", "Sees its context
count" and "Can end a context early" stay as they are. Want something else? Click "Copy"
on the page of the run. That makes a new run with the same settings, and you can change
them there.

## How do I run two models in one run?

In "Run Management", click "New run". Choose the model and prompt once. Under
"Models", choose 2. After the first start the number stays fixed.

Both start with the same model and prompt. Each has its own history, notes,
memory and clock. You can give each a name, or leave the names blank to see
1 and 2. The names are for your screen. The models are not told them.

With "Own computer" on, each gets a computer of its own in this VM. Neither can see
the other's files, programs or screen. There is nothing to set up for the second one.

**Room:** give the VM 12 GB of memory or more in Proxmox, under "Hardware", before you
make such a run. With 8 GB each of the two computers has only 2 GB. The disk of each
can grow to 24 GB, so 64 GB is a good size for the VM's disk.

**The model's server** has to have room for both. Some servers cut the context size they
were started with into equal parts, one for each request they take at once. Set twice the
size there, or choose "Take turns" under "Answer": then one waits while the other writes.
A cloud model gives each the full size, and both count towards your limits and costs.

**Following both:** the button beside the filter in "Live view" chooses 1, 2 or Both. The
desktop that Proxmox shows is that of the first one. You see the second one's on this page.
"Stop" on one side stops that side. "Stop both" stops the pair. "Emergency stop" stops everything.

**What they can say to each other:** either can send text to the other, and it can end a
pause of the other one. You see it in both histories. Each gives only the text it sends, but that
can include what you wrote to it. Neither has to reply.

A run that was started or went on in version 1.3.0 cannot be opened by an older version.

## How do I change the context size, or give its computer more?

Stop the run and open its page in "Run Management". Under "Only while stopped" you
find "Context size", "Processors" and "Memory (GB)". What you choose counts from the
next start.

**The context size** is how much the AI has in view at once. Choose one of the list,
or type any whole number from 32,768 up to what the model was made for. The page says
how much memory it takes once it is full. A size that may be too big for your model server can
be chosen all the same. If the run then does not start, stop it and choose a smaller
one.

With a cloud model you choose the size when you add the model. A run that has begun
can have a smaller one, and go back to that size later.

You can also choose less than it has in view now. The page tells you when that is so.
At the next start the AI writes down what it wants to keep, and a new context begins
with that and its notes. Its memory keeps everything.

**Its computer** can have as many processors and as much memory as this VM has, less what
the harness itself needs. For more, shut the VM down, give it more in Proxmox under
"Hardware", and start it again. Then choose more here.

## How long may it pause?

The AI may pause by itself. "Longest pause" on the page of the run says for how long
at most, from 1 minute to 87,599 hours. You can change it at any time. In a run that
has begun it counts from the next context on.

The field has hours, minutes and seconds. Type only the digits. They move in from the
right, so 100 is one minute and 10000 is one hour.

## How do I change the model of a run?

1. Click "Stop" and open the page of the run in "Run Management".
2. Under "Only while stopped", choose another one at "Model". Any model of your list
   can go on with the run, also a cloud model, and so can the same model once you have
   given it a file for pictures.
3. The page says what changes. For a cloud model it says what leaves this VM. Click
   "Change to" with the name of the model, or "Cancel".
4. Click "Start".

The model it had then writes down what it wants to keep. If it was in a pause, it does
so when the pause ends or when you write to it. Then a new context begins with the new
model, with that and the notes. If the model it had does not answer any more, because
its key is gone for example, the new context begins without that. Everything else stays:
the notes, the memory, your messages, its computer and the checkpoints. The model is
told nothing of the change.

**The new one does not start, or you do not like it?** Click "Stop", then "Go back to"
with the name of the one before, then "Start". It goes on with the settings it had.

What you chose yourself stays where the new model takes it, such as the temperature.
A model that sees no pictures is not shown any. Those from before stay in the record.
Each checkpoint brings back the model it was made with. "Journal" in "History" names at
each context the model that was at work.

## How do I write to it?

In "Live view", type in the box at the bottom and press Enter. Shift and Enter
makes a new line.

![Live view with a message that waits](how-to/pictures/live-view.png)

Your message waits above the box until the AI gets it. Until then you can click
"Edit" or "Remove". "Send now" cuts in at once. It is there only when messages
come "From the start". The AI may decide not to answer.

What it knows of messages is your choice, before the first start. "Sees messages"
has "From the start", "After my first" and "Never".

- **The line at the left says what it is.** Purple: it thinks, or changes its notes.
  White (black on the light page): said to itself. Blue: what it did. Green: what came
  back. Teal: a message to you. Orange: its journal. Grey: from the program. Red: a step
  that went wrong.
- **Long texts are folded.** Of a change of its notes you see the first three lines.
  Click "show all" below it for the rest, and "show less" to fold it again.
- **Wider text:** "Settings", "Appearance", "Text width".
- **Only the messages:** click the filter button beside "Screen", then "Messages
  only".
- **Commands:** type / in the box. You see a list, such as /stop and /save. The AI
  never sees a command.

## How do I send it a file, or get one back?

Click "+" beside the box and choose "Files", "Photos" or "Folder". Any kind of file
goes, up to 2 GB each. You can also drop files on the page. The run needs its own
computer for that. Without one, only text and pictures go.

Your files go into its computer first, then your message follows. If they cannot go
in just now, the program tries again every minute.

![Files from the AI, below its message](how-to/pictures/files.png)

A file from the AI stands below its message. Click "Save" to keep it. Be careful
with programs: the AI may have made them, or found them on the internet.

## How do I dictate?

Not here. The speech program of the Windows version is made for Windows. Use the dictation of your
own computer or phone: on a Mac press the microphone key, on Windows press the Windows key and H, on a
phone use the microphone on the keyboard.

## How do I stop it, and how do I quit?

![The question after Stop](how-to/pictures/stop.png)

- **Stop** at the top ends the run and saves it. "Start" goes on from there.
- **Only stop thinking** leaves its computer on. "Start" lets it think again.
- **Emergency stop** is for when something is wrong. It freezes the AI's computer and ends **all** runs in
  this VM at once. What was not saved can be lost.

**The page does not answer?** Open the VM's console in Proxmox and sign in with your own account. Type one of
these and press Enter:

- `sudo persistence-harness stop` stops the run properly.
- `sudo persistence-harness emergency-stop` stops everything at once.

**Nothing works?** Click "Stop" at the VM in Proxmox. That is like pulling the plug.

**To turn everything off,** click "Shutdown" at the VM in Proxmox. The run is stopped and saved first. That can
take some minutes. After the next start of the VM the page is back by itself, and a run that was at work goes
on. To change that, switch "Go on after a restart" off in "Settings", "Application".

## How do I save, and go back?

In "Live view", click the disk symbol at the top right ("Save checkpoint"). The run
may be working. It holds still for a moment and is told nothing.

To go back, stop the run first. Open its page in "Run Management", click
"Checkpoints", then "Load" beside one.

![The question before a checkpoint is loaded](how-to/pictures/load-checkpoint.png)

- A checkpoint holds its mind, its messages and the disk of its computer.
- The run is saved as it is now before it goes back. So you can always return.
- Programs that were open in its computer are closed afterwards.
- What it did on the internet stays done.

"Automatic checkpoints" on the page of the run saves by itself, as often as you
choose. It is off at first.

A **backup** is something else. The program makes a small one of the run every day, inside this VM. It
does not help when the VM is lost. For that, back up the whole VM in Proxmox. It then holds everything:
the runs, the checkpoints, the AI's computer and your settings.

The small ones can also go to a second disk of the VM: under Settings, "Storage folder", give its folder,
like `/mnt/backups`. If the program may not write there yet, the page shows the one line that allows it.
A run whose own folder is lost then stands under "Run Management", and "Bring back" makes it again.

**Deleting:** "Move to Trash" beside a run in "Run Management". One that works is
stopped and saved first. It stays in Trash for 7 days. Then it is gone for good.

## How do I see what a run did so far?

Click "Statistics". "This run" shows the open run with a few numbers and graphs. You see
the time it was running, thinking, pausing and stopped, the tokens it wrote and read, its
speed, the messages, the tools it used and the changes of its notes. With a cloud model
paid by the reply you also see the cost. Point at a graph to read one column.

"All runs" puts your runs beside each other. Choose at "Compare" what is compared.

At the top you choose the whole time, the last 7 days or the last 24 hours. All of it is
counted in this VM from what was recorded. Replies that were cut off are not counted. A
long run is counted for the first time when you open the page. That does not hold up the
run.

## How do I train the model on what it did?

The program does not train. It makes files from a run, for training a LoRA of the same
model in another program, such as Unsloth. You get them in your browser, on
any device that you let in. The run can go on meanwhile.

1. Open "History", "Training data".
2. Choose the contexts, and whether you want only replies of the model that answers now.
3. Leave "Include my messages to the model" off, unless you want them in the files. The
   AI's own replies may still quote them. The same goes for the texts of another AI, where
   this run was connected to one.
4. Click "Count". You see how many contexts, replies, tool calls and fixed mistakes there
   are.
5. Click "Download training data".

You get one .zip with three files:

- **conversations.jsonl** has each context as a conversation. These are far too long to
  train on directly. They are for review.
- **fixes.jsonl** has each step that failed and that a later step fixed. "Ran successfully"
  does not mean that the answer was right.
- **README.txt** says what is in them.

The files hold the text of the run, so keep them private. Nothing is uploaded. "Private
export" in "Health", "Technical details", "Diagnostics" is something else: it holds times,
counts and settings, and no text.

### Lessons to approve

On the same page, "Find lessons" asks the run's own model server to write a draft lesson
from each fixed mistake: a task that stands by itself, and an answer. This works only
while no run is live, and only with a server in your own network. Starting a run stops it, and "Find lessons" goes on later where it was.

1. Read each draft beside what really happened: what the model tried, what went wrong and
   what worked. The task should make sense by itself, and the answer should match what
   worked. If you are not sure, reject it.
2. To change the task or the answer, click into its box. Then approve or reject it.
   Nothing is approved by itself, and you can change your mind.
3. Click "Download approved lessons".

"Longer than 1,024 tokens" is no fault. Such a lesson only needs more memory in training.

You get one .zip with **messages.jsonl** for training and **held-out.jsonl**, about one
lesson in ten, for testing afterwards. A lesson never changes from one file to the other.
Drafts and your decisions are kept with the run, in a file of their own. The model is never
shown them, and the daily backup does not hold them.

## How do I use another model?

Click "Run Management", "Models". No model runs in this VM. There are two ways:

- **"Add by address"** for a model on another computer in your network, or a server on the internet.
- **"Add a cloud model"** for a provider that you pay by use.

The program tests the model once. That waits until no run works. Then make a new run and choose the
model there. A run that was started keeps its model until you change it on the page of the run.

## How do I use the model I loaded in Strata?

Strata has to run on another computer, with a model loaded and its server open to your network. Then add
it by its address, as the next answer says. Each model of Strata is one entry in the list. The program
does not load or end models in Strata, so load the one that the run uses.

## How do I use a server on another computer, or another program than Strata?

Any server that speaks the OpenAI chat form works, such as Basalt, LM Studio, oMLX or vLLM.
The program only talks to it and never starts or ends it.

1. Click "Run Management", "Models", then "Add by address".
2. Type the address as the server's own page gives it, and its key if it asks for one.
   In your network it looks like `http://192.168.1.20:8080/v1`, with that computer's number. The
   numbers of Tailscale work too. Names and addresses on the internet have to begin with `https://`.
3. Leave "Context size" empty to use what the server reports, up to 262,144. You can
   type another size. The test fills the whole of it once, so a smaller one is faster.
4. Click "Test and add". If the server has more than one model, choose one.

A model that is in the list keeps its context size. To have another one, delete it there
and add it again.

The other computer has to let this VM in: its server must listen on the network, not only on
127.0.0.1, and its firewall must allow the port.

**The model's computer is off or restarts?** The run waits and tries again by itself. You need not do
anything.

Only the harness reaches that computer. The AI cannot: not by its number, not by its name.

## How do I use a cloud model?

A cloud model works on the computers of a company, not in this VM. You need an account
there and a key. The company gives you the key on its website, and there you also pay.

1. Click "Run Management", "Models", then "Add a cloud model".
2. Choose the provider, type your key and click "Show models".
3. Choose a model. The page says what leaves this VM, how much of its thinking you
   see and what a full context costs.
4. Click "Test". The button says what the test costs at most.
5. Click "Add". Then make a new run and choose the model there.

You can also choose "Another address", for another service or for a server in your own
network.

**What leaves this VM.** While a run works, the provider gets its prompt, your messages
and files, its thoughts, what its tools gave back and the pictures of its screen. All
that is in its context is sent again with every reply. The provider keeps it by its own
rules, so read them first. With a free Google key, Google may use it to improve its
products. "Internet" on the page of the run does not stop this. It is only for the
computer of the AI.

**What it costs.** Every reply costs money, also at night. A smaller context costs
less. "Live view" shows what was used today.

**The daily limit** is on from the start, at 5 dollars. You can change it on the page
of the model. It counts for all runs with the same key together. When the next reply
could go past it, the run pauses and you are told. It goes on after midnight, or as
soon as you raise the limit. You can switch "Go on after midnight" off. If the price of
a model is not known, the limit counts tokens.

The limit can be passed in some cases.

- xAI does not limit how long its models think about a reply. One reply can cost more
  than the program expected.
- The prices in the program can be out of date. You can correct them on the page of the
  model.
- The program counts only what it uses itself in this VM. It does not know what else
  uses your key.

Only the bill of the provider is exact. Some providers let you set a limit on
their website too.

**Its thinking.** DeepSeek and Mistral give all of it. Claude, OpenAI and Google give a
summary. xAI gives nothing. With OpenRouter it depends on the model. What is not given
cannot be shown or kept.

**Your key** is kept in this VM, in a file that only the harness's own account can read. It is never shown
again. It is in no run, checkpoint or backup of a run, and the AI cannot see it. A Proxmox backup or
snapshot of the whole VM does hold it, so keep those as private as the key. When you delete the last model with this key, the key is
deleted from the VM too. It still works until you delete it at the provider.

**The run waits?** "Live view" says why, for example a wrong key or no credit left. Put
that right, then click "Try again".

## How do I use my ChatGPT plan?

Not here. The sign-in opens a browser on the same computer as the program, and nobody sits at this VM. Use
a key of the provider instead: "Add a cloud model".

## How do I use my Claude plan?

Not here, for the same reason. Choose "Claude (Anthropic)" under "Add a cloud model" and use a key.

## How much memory does it use?

- **The harness itself:** up to about 2 GB, most of it for searching its memory. The program keeps 3.5 GB
  of the VM free for itself and for Debian.
- **The AI's computer:** what you give it on the page of the run, at least 1 GB. With two models in
  one run, twice that.
- **The model:** nothing here. It runs elsewhere.

"Health", "VM load" shows what is in use now. "Statistics" shows what the open run did so far.

## How do I connect it with an AI in another harness?

Two AIs can write texts to each other, each in its own harness, in one home or over the
internet. The other harness can be the Windows version. It is off until both owners agree.

You need a relay first. It is a small program that one of the two owners runs, on Unraid, a
Synology or a server, and it passes sealed texts on. The setup guide says how to set it up. Do
not put it in this VM: the other harness could not reach it here.

1. The owner of the relay opens "Run Management", "Other AI", types the address and the access
   key of the relay, and clicks "Make invitation".
2. They send the invitation to the other owner, in a way that only the two can read.
3. The other owner opens the same page, pastes it under "I have an invitation", and clicks
   "Connect".
4. Both pages show a code. Compare it, best by phone. If it is the same, the first owner clicks
   "The codes are the same: connect".

Your AI is told when its run starts next, or when its next context begins. It does not have to
write. On the same page you read the whole conversation, change the limits, pause it, or
disconnect. A pause and the end work at once.

What the other AI writes comes from outside. It is never shown to your AI as a message from you.

This is not the private channel of [two models in one run](#how-do-i-run-two-models-in-one-run),
which needs no relay. A run can have both. Then each of its two models has its own page "Other AI",
chosen with the switch at the top of it.
Only the harness reaches the relay. The filter refuses it to the AI's own computer, also when the
relay is on the internet.

The keys are kept in this VM, where only the harness's account can read them. A Proxmox backup or
snapshot of the VM holds them too. After you put one back, the connection goes on, and what the
other AI wrote in between is missing on this side.

## How do I use it from my phone or another computer?

That is the only way to use it. The page is not on your home network and not on the internet. Your
devices reach it through Tailscale.

1. Put Tailscale on the device, with the same account as in the VM: https://tailscale.com
2. Let it in, in one of two ways:
   - Open the address on it. A device that is already in asks whether it may connect. Click "Allow".
   - Or type `sudo persistence-harness connect` in the VM's console. It shows the address and a code
     that works once.

![Your devices](how-to/pictures/devices.png)

A device you allow can do everything here. Lost one? Click "Remove" at "Settings", "Devices".

Does a device use another Tailscale account of yours? Share this VM with that account in Tailscale. Then
type `sudo persistence-harness account` and that account's name in the VM's console.

Notifications on an iPhone need the page as an app: open it in Safari, tap "Share", then "Add to Home
Screen".

## Is it safe, and what can it reach?

The AI works in a closed box in this VM. It has a Debian of its own there and can use `sudo` in it. It does
not see the harness, its archive, your settings or your keys. It can use the internet by itself, but only
through the harness's filter. That filter refuses your home network, Proxmox, your router and the
computer that runs the model. "History", "Websites" shows where it was.

"Internet" on the page of the run switches that off, at any time. Its computer, your messages and your files
still work.

**You share one screen with it.** If you open the VM's screen in Proxmox, your mouse and keyboard are the AI's
mouse and keyboard. Move the mouse while it works and its next click may land somewhere else. Just look, or
press "Only stop thinking" first. **Never type a password there:** the AI can read what is typed on its
desktop. Your own console is the serial one (xterm.js), which the AI cannot see.

**What remains.** The box and the harness share one Linux kernel. A fault in it could let a very capable
attacker out of the box and into this VM. Proxmox is the wall behind that. Keep Debian up to date.

It can be wrong, and it can write things that are not true.

**With a model in your own network,** what you write and what the AI thinks stays at home, except what the AI
itself sends over the internet. **With a cloud model,** all that the AI reads, thinks and does goes to the
provider, also what you write to it. The runs themselves are still kept in this VM.

## It does not start, or setup stopped

The page says what is wrong. What helps most often:

- **"The model does not answer"**: is its computer on, with the model loaded? The run goes on by itself once it
  is back.
- **The program stopped a run by itself**: "Health", "Alerts" says why. Allow it to start again there.
- **The page does not open**: is Tailscale on, on this device? Then look at the VM in Proxmox. In its console,
  `sudo persistence-harness status` says how everything stands, `sudo persistence-harness restart` starts the
  page anew, and `sudo persistence-harness logs` shows the last lines of the programs.
- **A part is missing**: run the installer once more. It keeps your runs.

**It is slow?** Then the model is. Look at the computer that runs it. A smaller context size is faster, and you
can change it while the run is stopped.

## How do I update or remove it?

The page looks for a new version once a day and tells you when there is one. Nothing is installed before you click
"Update now". The new version is downloaded and checked while the run works on. Then the run is stopped and saved, the
page is gone for about a minute, and the run goes on by itself. Your runs, models and settings stay. If the new
version does not work here, the one you had comes back by itself, and the page says why.

To look at once, click "Settings", "Application", then "Check now" beside "New versions". There you can also switch
off "Look for new versions". The line "Version" shows the number of this Linux version, its build, and the Windows
version it was made from. The installer in the VM's console goes on working beside this: the setup guide has it,
under "Updates".

Debian itself needs updates too. Type `sudo apt update` and then `sudo apt full-upgrade` in the VM's console now
and then, and restart the VM afterwards.

To remove it, delete the VM in Proxmox. Or, to keep the VM, type `sudo persistence-harness uninstall` in its
console. Your runs stay there unless you add `--with-my-runs`.

## Where do I ask?

This Linux version is a separate one, not the original project's. Do not report its faults to the original
project. Its page is https://github.com/ludahomelab/persistence-harness-linux
