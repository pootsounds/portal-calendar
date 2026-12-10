# Portal Calendar for Waveshare black/red e-ink

A desk calendar for a Raspberry Pi with a Waveshare black/red e-ink panel. It has two layouts, which you pick on the settings page.

**Desk calendar** (the default) is a portrait day page in Cormorant Garamond and Manrope:
- a side rail with the month, a large serif day number and the weekday in italic
- today's weather (high and low), sunrise and sunset
- countdowns to dates you choose (the nearest one in red), and the week number
- today as an hour-by-hour timeline, with a red "now" line and the next event marked in red
- events that are finished get a dotted outline, and events that overlap sit side by side
- all-day events in a box at the top, and tomorrow's first few events at the bottom
- with two or more calendars, each one gets its own marker (■ ● □ …) and a small legend

**Portal sign** is the original layout, styled like a test-chamber sign:
- the month on a thin rule
- a huge condensed day number
- `09/30` with the weekday
- a tally bar with one mark per day so far (today in red)
- your next few events
- a panel of ten pictograms that light up when they apply
- a footer mark, or your own `logo.png`

You change everything from a web page on your phone or computer.

Works with **Google Calendar** and **iCloud**. You can use several calendars at once, and each one can be shown in black or red.

## Desk calendar settings
Under **Appearance → Desk calendar**:
- **Timeline hours:** 7 to 22 (7 AM to 10 PM) by default. If an event starts earlier or ends later, the timeline stretches to fit it.
- **Weather location:** a city or a 5-digit ZIP code. The weather comes from [Open-Meteo](https://open-meteo.com), which is free and needs no key or account. It's checked every 30 minutes. Leave the box blank to turn weather off.
- **Countdowns:** one per line. `12-25 Christmas` comes back every year, and `2027-01-30 Ski trip` happens once. The nearest three are shown.

The "now" line moves in steps that match the refresh interval (15 minutes by default), so the panel only redraws when the screen really changes.

## What you need
- Raspberry Pi 3 Model B (or newer) running **Raspberry Pi OS Bookworm** (Lite is fine), connected to Wi-Fi.
- A Waveshare **black/red** e-Paper HAT. The default is the 7.5" B V2 (800×480). Other sizes can be picked in the web page.
- Optional: a 3D-printed desk stand ("Ink & Seal": white frame, black base, red line) for the 7.5" panel, Pi 3 B and Driver HAT. Print files and assembly notes are in [`enclosure/`](enclosure/README.md).

## Install on the Pi
1. Flash Raspberry Pi OS Lite with Raspberry Pi Imager. In its settings, turn on SSH and enter your Wi-Fi (the Pi 3 B only supports **2.4 GHz** Wi-Fi), or use an Ethernet cable.
2. Connect with `ssh yourname@portal-calendar.local` (use the hostname you set) and run:
   ```bash
   sudo apt-get install -y git
   git clone https://github.com/pootsounds/portal-calendar.git ~/portal-calendar
   cd ~/portal-calendar && bash install.sh
   sudo reboot
   ```
3. Open `http://portal-calendar.local:8080` (or the IP address the installer prints) on any device on the same network.
4. Set a password under **Web access**, then add your calendars.

## Updating
Open the settings page → **Software updates** → **Check for updates** → **Install update and restart**. It pulls the latest version from GitHub. Your settings, calendars, logo and icons are kept, because they're never stored in git.

## Adding calendars
| Source | How |
|---|---|
| Google | Google Calendar on a computer → Settings → your calendar → **Integrate calendar** → copy **Secret address in iCal format**. Use connection type “Calendar link”. |
| iCloud (simple) | Calendar app → ⓘ next to the calendar → **Public Calendar** → copy the `webcal://` link. Use “Calendar link”. (Anyone with the link can read it.) |
| iCloud (private) | account.apple.com → Sign-In and Security → **App-Specific Passwords** → create one. Use “iCloud login” with your Apple ID email and that password. |

Use **Test connection** on each calendar to check it works.

## The symbol panel
| Symbol | Lights up when |
|---|---|
| Cube | there's anything on today |
| Clock | something starts within 2 hours |
| Three people | 3 or more events today |
| Runner | back-to-back appointments (15 minutes or less apart) |
| Moon | an appointment at 6 PM or later |
| Cake (red cherry) | birthday, party or anniversary today or tomorrow |
| Plane | flight, trip, hotel or vacation today or tomorrow |
| Bell | an all-day event today |
| Sun | no timed appointments today |
| Warning (red) | an event today contains one of your “red words” |

A lit symbol is drawn solid inside a black outline. An unlit one is a dotted grey pattern in a dotted outline, like an unlit sign panel. All the pictograms are original drawings made by the code.

**Your own symbol art:** put PNGs in the `icons/` folder to replace any built-in pictogram. Name them `cake.png`, or `cake_on.png` and `cake_off.png` for separate lit and unlit art. [icons/README.txt](icons/README.txt) lists all the names. Make sure you have the right to use any art you add. For example, the icons in wuspy/portal_calendar are CC BY-NC (non-commercial only) fan redraws of Valve's artwork, and they're stored as compressed C headers, so they need converting to PNG first.

**Event lines:** in portrait, *Event lines on screen* (0–8) trades event lines for a bigger day number. Setting it to 0 shows just the date sign and symbols.

## Good to know
- Three-colour panels take about 20 seconds per refresh and flash while they update. The app only redraws when something on the screen actually changes, and **quiet hours** stop refreshes overnight.
- The app always puts the panel to sleep after drawing. Leaving it powered can damage it.
- **Fonts:** the app downloads its fonts the first time it starts: Barlow Condensed for the Portal sign, plus Cormorant Garamond and Manrope for the Desk calendar. All three are free under the SIL Open Font License. Google only publishes Cormorant and Manrope as variable fonts, so `fonts.py` uses fontTools to save each weight the app needs as its own file, and switches Cormorant's numbers to lining figures so they sit on the line. On a Pi 3 this takes a minute or two once. Until it finishes, the screen uses DejaVu instead. To use a different face for the Portal sign, replace `fonts/BarlowCondensed-Medium.ttf` and `fonts/BarlowCondensed-Regular.ttf` with files of the same names.
- **Logo:** upload one on the settings page under **Footer logo** and it replaces the footer text. Dark pixels print black and red pixels print red. A wide image about 4× wider than tall, on white or transparent, works best.
- Logs: `journalctl -u portal-calendar -f` · Restart: `sudo systemctl restart portal-calendar`
- Settings, including calendar passwords, are stored in `config.json`, which only your user can read. The web page uses HTTP, so set a password and keep it on your home network.

## Try it on a computer first
Install Python 3.10+ and run:
```bash
pip install -r requirements.txt Pillow
python app.py
```
Open http://localhost:8080 and tick **Simulate mode** under Display. The preview then shows exactly what the panel would show.

Tests (no network needed): `python -m unittest discover -s tests`

## Accessibility of the web page
- Every control has a visible label. Hints and errors are linked to their fields.
- Validation errors appear in a summary at the top that links to each field, and nothing is saved until they're fixed.
- Works fully by keyboard and without JavaScript. It has an 18px base text size, 48px touch targets, a strong focus outline, and follows dark mode, high-contrast mode and reduced motion.
- Status changes are announced politely. The preview image has a full text description of what's on the screen.

*Fan-made. Not affiliated with or endorsed by Valve. All artwork is drawn by the code itself.*
