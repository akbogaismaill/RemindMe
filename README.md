<p align="center">
  <img src="assets/logo-512.png" width="96" alt="RemindMe">
</p>

<h1 align="center">RemindMe</h1>

<p align="center">Never lose track of what you were studying and where you stopped.<br>
A study tracker and planner for Windows.</p>

---

## Features

- **Pick up where you left off:** Playlists, course folders and books live in one library; the video, file or page you stopped at opens with a single click.
- **Online playlists:** Add playlists from YouTube and many other sites. Videos are listed with their length and marked as done as you watch them.
- **Course folders:** Videos, PDFs and other files are listed with their subfolders, file type, size and date.
- **Automatic tracking:** Optional window tracking measures the time spent on each course; the History page charts the last 7 days.
- **Exam calendar:** Reads your academic calendar PDF, shows the days left to each exam on colour-coded cards and reminds you 7, 3 and 1 day before.
- **Reminders:** Reminders with a date, time and note arrive as Windows notifications, even when the window is closed.
- **Notes:** Notes that can be linked to a course, with multi-select, sorting, copy and duplicate.
- **PDF editor:** Highlight, annotate and draw; add charts and Gantt charts from short code; turn your markings into a course summary.
- **Library layout:** Drag course cards into any order.
- **Reopen browsers and apps:** Browsers that were open when the computer shut down come back with their tabs at the next start; chosen apps are started again.
- **Mini windows:** An always-on-top course card and controls for the music that is playing.
- **Screen lock:** Covers every screen, in light or dark to match the theme.
- **Appearance:** Light, dark and frosted-glass themes; English and Turkish interface.
- **Teaching mode:** A guided tour of every page, available any time from the Help page.

## Requirements

- Windows 10 or 11
- [Python 3.11 or newer](https://www.python.org/downloads/)

## Installation

```
git clone https://github.com/akbogaismaill/RemindMe.git
cd RemindMe
pip install -r requirements.txt
```

## Running

```
pythonw app.py
```

Closing the window keeps RemindMe running in the system tray. To quit completely, right-click the tray icon and choose **Quit the app completely**.

## Building the .exe

To run RemindMe on a computer without Python, package it into a single folder:

```
pip install pyinstaller
pyinstaller RemindMe.spec --noconfirm
```

The package is created in `dist\RemindMe`; start it with `dist\RemindMe\RemindMe.exe`. A desktop shortcut is added on first launch. Your data, backups and error log are kept inside that folder.

## Usage

### 1. Add a course
Open **All courses** and click the **+** card (or press `Ctrl + N`).

<img src="docs/screenshots/01-library.png" width="820" alt="Library">

Choose what you are adding: paste a **playlist** link, pick a **course folder**, or add a **book / other** source with its page or question count. A book can also have a file (such as a PDF); **Continue** then opens it at the page you reached. You can also set an exam date, a label and a priority.

<img src="docs/screenshots/02-add-course.png" width="420" alt="Add a new course">

### 2. Study
**Study now** shows the course you were last on. Press **Continue** to open the exact video, file or page where you stopped. The **Today** list shows what to cover before each exam.

<img src="docs/screenshots/03-study-now.png" width="820" alt="Study now">

Opening a course shows all its files with their progress. Filter by type, browse subfolders and mark files as done.

<img src="docs/screenshots/04-course.png" width="820" alt="Course folder">

### 3. Plan exams and reminders
Drag your school's academic calendar PDF onto **Calendar**, or press **Import PDF**. Every exam gets a card with the days left. Add your own events and reminders from the same page.

<img src="docs/screenshots/05-calendar.png" width="820" alt="Calendar">

Reminders arrive as Windows notifications even when the window is closed.

<img src="docs/screenshots/06-reminders.png" width="820" alt="Reminders">

### 4. Take notes
Write notes on **Notes** (`Ctrl + J`) and link them to a course. Use **Select** to delete or manage several notes at once.

<img src="docs/screenshots/07-notes.png" width="820" alt="Notes">

### 5. See where your time went
Turn on **Window tracking** in Settings. **History** then charts the last 7 days and lists every record; delete single records, selected ones or the whole history.

<img src="docs/screenshots/08-history.png" width="820" alt="History">

### 6. Settings
Theme, accent colour, language, tracking, the courses folder, the screen lock and backups are all in **Settings**.

<img src="docs/screenshots/09-settings.png" width="820" alt="Settings">

### 7. Lock screen and mini window
**Lock** (`Ctrl + Alt + L`) covers every screen until the password is entered. The mini window keeps your current course and music controls on top of other windows.

<img src="docs/screenshots/10-lock-screen.png" width="620" alt="Lock screen"> <img src="docs/screenshots/11-mini-window.png" width="190" alt="Mini window">

A full guide is on the **Help** page, and **Teaching mode** walks you through every page.

> **Default screen lock password:** `remindme`
> Change it under **Settings > Screen lock > Change password**.

| Shortcut         | Action          |
| ---------------- | --------------- |
| `Ctrl + N`       | Add a course    |
| `Ctrl + K`       | Search          |
| `Ctrl + J`       | Notes           |
| `Ctrl + Alt + L` | Lock the screen |

## Project structure

```
RemindMe/
├── app.py                 Entry point (also opens the error log)
├── RemindMe.spec          Packaging settings for the .exe (PyInstaller)
├── requirements.txt       Required Python packages
├── assets/                App icons and logo
├── data/                  Help text, theme colours, calendar terms
├── locales/               Turkish translations (tr.json)
├── docs/screenshots/      Screenshots used in this README
└── remindme/
    ├── core.py            Database, tracking, syncing, reminders, backups
    ├── i18n.py            Translation loader
    ├── services/          Calendar import, browsers, Firefox session, screen lock, media
    └── ui/
        ├── app.py         Start-up and single-instance check
        ├── theme.py       Themes and styling
        ├── anim.py        Window animations
        ├── file_icons.py  Folder and file icons
        ├── dialogs.py     Course, event, reminder and other dialogs
        ├── pages/         Pages (Study now, Library, Calendar, Notes, History, Settings, Help…)
        ├── pdf/           PDF editor
        └── windows/       Main window, mini windows, lock screen, teaching mode
```

## Privacy

All data stays on your computer and is never sent anywhere. RemindMe only goes online to read playlists and download cover images. Window tracking is off by default; when it is on, only window titles are recorded and no screenshots are taken.

## License

© 2026 0x69736D61696C. All rights reserved. See [LICENSE.txt](LICENSE.txt) for details.
