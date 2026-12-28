# Drawing the hall layout

How a hall draws its own seating on the appliance, without editing code, and how
the running application picks the result up.

![The hall layout editor with twelve invented seats](../screenshots/08-room-layout-editor.png)

The picture is the real editor with twelve invented seats, taken on a scratch
layout. No hall's own data appears in it.

## What you need

- Administrator mode in the application. The button is not shown otherwise.
- No operator session open. End the session first: the editor refuses to save
  while one is running.
- The administrator password. It is the same one the setup wizard asked for.

## Steps

One line per step. The number on each picture marks the control to touch.

**1. Open the editor.** Settings -> Data tab -> **Edit hall layout...**. End any
operator session first: the button refuses while one is open.

![Step 1: the Edit hall layout button in the Data tab](../screenshots/guide-1-settings.png)

**2. Open the address it gives you.** In the browser on the appliance, and sign
in with the administrator password.

![Step 2: the address to open](../screenshots/guide-2-address.png)

**3. Press Start editing.** Until you do, **+ Create block**, **+ Seat** and
**Delete selection** stay greyed out.

![Step 3: the Start editing button](../screenshots/guide-3-start.png)

**4. Add the seats.** **+ Seat** adds one, drag it where it goes, and set its
number and camera memory on the right (`0` = no camera yet).

![Step 4: adding a seat in the editor](../screenshots/guide-4-add.png)

**5. Press Save layout.** Nothing is written to the room until you do.

![Step 5: the Save layout button](../screenshots/guide-5-save.png)

**6. Close the editor window.** The application reloads the room and the seats
are on the operator screen.

![Step 6: the seats on the operator screen](../screenshots/guide-6-operator.png)

## What the editor will not do

- It never sends CALL, SET, PTZ or any camera command. It only writes the layout.
- It refuses to open or save while an operator session is open, and it refuses a
  second editor at the same time.
- It will not give a seat the memories the platform keeps for itself (1, 2, 3 and
  132), and it will not give the same camera memory to two seats.
- A seat with memory `0` is drawn but has no framing; the editor says how many
  seats still need calibration.

## Where it is stored

| File | What it holds |
|---|---|
| `/var/lib/khptz/room_layout.json` | The hall: room name, screen size and the seats with their positions and camera memories. |
| `/var/lib/khptz/seat_names.json` | The seat labels, kept separately so a rename does not rewrite the layout. |
| `/var/lib/khptz/layout_history/` | One backup per saved revision. |

The backup taken from the Data tab includes all three, so a restore brings the
layout back with the rest of the appliance's data.

## If something looks wrong

- **The button is not there**: the application is not in administrator mode.
- **"End the session before editing the hall layout"**: an operator session is
  open. End it and press the button again.
- **"The operator application is running"**: you opened the sandbox editor
  instead of the one the application hosts. Use the button in Settings.
- **The seats did not change on the operator screen**: the editor window was
  closed without saving, or the save was refused. Reopen the editor and check the
  status line.
