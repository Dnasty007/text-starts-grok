# Text Starts Grok

Text your computer and it starts a Grok build. The phone and the PC stay on the same Wi-Fi. The text has to start with the word build and it has to come from a person you listed. A new Grok window opens in the folder you chose. An already-open Grok is left alone. Grok still asks before it edits files.

Someone texts the Android phone. If the first word is build and the sender is an allowed contact, the PC opens a new Grok Build window. The rest of the text is the task. Example text: build fix the header. Grok opens with that task.

It does not type into a Grok that is already open. It does not auto-approve tools. It does not text back. USB is only the first connection and again after the phone reboots.

## What you need

You need Grok Build. You need an Android phone with USB debugging. You need Python 3. The phone and the PC must be on the same Wi-Fi.

## What stays on the PC

Numbers, the Wi-Fi address, and the project folder live in config.json and state/. They are gitignored. The example file is empty on purpose.

15555550100 is a sample number. The real number stays in config.json. Do not commit the real number. 192.0.2.20 is a sample address. Alex is a sample name.

## Set up with an AI

Read AGENTS.md. Run this from this folder:

```
py -3 start.py setup
```

Follow the printed lines. Ask the person only when a line says NEED_USER. The last line is READY or STOP.

## Set up by hand

Open a terminal in this folder.

Run setup:

```
py -3 start.py setup
```

Plug the phone in with USB the first time. Turn on USB debugging. Tap Allow on the phone if it asks. Use USB again after the phone reboots. After that, the phone and the PC stay on the same Wi-Fi.

Add one contact. The number below is a sample. Use the real number. It is saved in config.json.

```
py -3 start.py setup --contact Alex=15555550100
```

Set the phone Wi-Fi address only if setup could not read it. The address below is a sample.

```
py -3 start.py setup --phone-wifi 192.0.2.20
```

Set the folder Grok should work in:

```
py -3 start.py setup --project-dir C:\Users\Alex\project
```

Start the watch:

```
py -3 start.py watch
```

On Windows you can double-click Start Text Starts Grok.bat. That file runs py -3 -u start.py watch from this folder, then pauses.

Texts already on the phone stay there. The first look only marks them. Send a new text after the watch window is open. One build runs at a time. The next text waits until that Grok window is closed.

## Words people search for

text your computer to start a grok build

sms start grok build

android text starts grok

text my pc to run grok

grok build from a text message
