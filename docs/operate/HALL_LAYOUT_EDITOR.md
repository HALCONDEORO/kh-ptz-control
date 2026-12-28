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

1. On the appliance, open **Settings** and go to the **Data** tab.
2. In the **Hall Layout** panel, press **Edit hall layout…**. If the button is
   missing, the application is not in administrator mode.
3. A small window opens with an address such as `http://127.0.0.1:8765`. Open
   that address in the browser on the appliance itself, or on a computer in the
   hall network if the network editor has been switched on.
4. Sign in with the administrator password.
5. Press **Start editing**. Then:
   - **+ Seat** adds a seat in the middle of the hall.
   - Drag a seat to move it. The grid helps you line them up.
   - With a seat selected, the right-hand panel sets its **number or label** and
     its **camera memory**. `0` means the seat has no camera of its own yet.
   - **Delete selection** removes the selected seat. **Undo** and **Redo** step
     back and forward.
6. Press **Save**. The revision is stored and a backup of the previous one is
   kept.
7. Close the editor window. The application reloads the seats from the saved
   layout, so the operator screen already shows the new hall.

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
