# Portal Calendar for Waveshare black/red e-ink

A calendar for a Raspberry Pi with a Waveshare black/red e-ink panel, styled like a test-chamber sign:
- the month on a thin rule
- a huge condensed day number
- `09/30` with the weekday
- a tally bar with one mark per day so far (today in red)
- your next few events
- a panel of ten pictograms that light up when they apply
- a footer mark, or your own `logo.png`

You change everything from a web page on your phone or computer.

Works with **Google Calendar** and **iCloud**. You can use several calendars at once, and each one can be shown in black or red.

## What you need
- Raspberry Pi 3 Model B (or newer) running **Raspberry Pi OS Bookworm** (Lite is fine), connected to Wi-Fi.
- A Waveshare **black/red** e-Paper HAT. The default is the 7.5" B V2 (800×480). Other sizes can be picked in the web page.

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
- **Font:** the installer downloads Barlow Condensed (free, SIL Open Font License) into `fonts/`. To use a different face, replace `fonts/BarlowCondensed-Medium.ttf` and `fonts/BarlowCondensed-Regular.ttf` with files of the same names.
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

## Accessibility of the web page
- Every control has a visible label. Hints and errors are linked to their fields.
- Validation errors appear in a summary at the top that links to each field, and nothing is saved until they're fixed.
- Works fully by keyboard and without JavaScript. It has an 18px base text size, 48px touch targets, a strong focus outline, and follows dark mode, high-contrast mode and reduced motion.
- Status changes are announced politely. The preview image has a full text description of what's on the screen.

*Fan-made. Not affiliated with or endorsed by Valve. All artwork is drawn by the code itself.*
