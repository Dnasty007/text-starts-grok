# Setup for an AI

The program is already written. Run py -3 start.py setup. Do what it prints. Ask the user only for NEED_USER. Use the files as they are. Do not write a new bridge.

Work in this folder. Read each line setup prints. Do that step. Do not skip ahead.

The last line is READY or STOP. If the last line is STOP, stop. Tell the user that line. Do not guess a fix that setup did not print.

When the last line is READY, leave py -3 start.py watch running. Do not close that window. On Windows, Start Text Starts Grok.bat does that. It runs py -3 -u start.py watch from this folder, then pauses.

## NEED_USER stops

Ask the user only when a line says NEED_USER. These are the stops you may have to ask about.

usb_allow. The user taps Allow on the phone.

usb. The user plugs in the phone and turns on USB debugging.

phone_wifi. Ask only if setup could not read it. Do not invent a Wi-Fi address.

contact. Ask for one name and one number. Do not invent a number. Add it with --contact.

project_dir. Ask for the folder Grok should work in. Do not invent a folder.

grok. Install Grok Build if the grok command is missing.

An admin click if Windows blocks the adb install. The user clicks that prompt.

## Never

Never invent a number, a Wi-Fi address, or a folder.

Never print config.json or state/.

Never put config.json or state/ in git.

Never turn on always-approve.

Never send a text.

Never start Grok from a text that did not begin with the trigger.

Never start Grok from a person who was not added with --contact.

## How the program behaves

The trigger word is build. The text must start with that word. The sender must be a contact added with --contact.

The program opens a new Grok Build window in the chosen folder. The rest of the text is the task. It does not type into a Grok that is already open. It does not auto-approve tools. It does not text back.

The first look marks texts already on the phone and does not start them. A new text after watch is open can start a build. One build runs at a time.

USB is only the first connection and again after the phone reboots. The phone and the PC stay on the same Wi-Fi.

config.example.json is empty on purpose. Real numbers, the Wi-Fi address, and the project folder go in config.json and state/. Those paths are gitignored.
