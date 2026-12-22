SUMPTUS — DESKTOP APPLICATION (macOS)
=====================================

🌍 Other languages: Français → LISEZ-MOI.txt · Deutsch → LIESMICH.txt ·
   Lëtzebuergesch → LIES-MICH.txt

Your household accounts on YOUR own computer: who paid what, who owes whom,
and where the money goes. No server, no online account, no connection
required: your data never leaves the machine.

INSTALLATION (2 minutes, no installer)
--------------------------------------
1. Unzip « Sumptus-macOS.zip » wherever you want (for example: Documents).
   Keep everything as-is: your data will live next to the application.
2. Double-click « Sumptus.app ».

   First launch: macOS may display "macOS cannot verify the developer of
   this application" (normal for an unsigned application). Right-click
   « Sumptus.app » → « Open », then confirm « Open ». Afterwards, a
   double-click is enough.

3. The Sumptus window opens on the dashboard.

FIRST STEPS
-----------
The application starts empty (no demo data). To get going:
   1. ⚙️ Settings → « Members »: add your household members (first names);
   2. « Accounts »: add your accounts (joint account, personal ones…);
   3. « Categories »: adjust the list if needed;
   4. ➕ Add: enter expenses — who paid, and the split (equal between all,
      or customised).

The 📊 Dashboard shows the balance — who paid, who owes what, and the
settlement to make. 🔍 Details show where the money goes (by category, by
month, by label) and the 🙈 discreet mode hides every amount.

YOUR DATA
---------
Everything lives in the « data » folder next to Sumptus.app:
   - sumptus.db : the database (members, expenses, categories…).

Backup = copy this « data » folder to a USB stick or external drive from
time to time. Restore = put the folder back in place.
Tip: if you move Sumptus.app, take the « data » folder with it.

BACKUP (inside the application)
-------------------------------
⚙️ Réglages → « 💾 Sauvegarde » (the interface is in French):
   - « Exporter la sauvegarde (JSON) »: saves a file containing ALL your
     data — keep it somewhere safe;
   - « Importer une sauvegarde… »: restores an exported file (warning: it
     replaces all current data);
   - « Export CSV des dépenses »: a table you can open in Excel or
     LibreOffice.

PRIVACY
-------
Your data never leaves your computer. The only Internet connection: every
hour, the application asks GitHub whether a new version exists. To turn it
off: ⚙️ Réglages → « 🔄 Mises à jour ».

CLOSING
-------
Close the window (the red button). The application stops — no background
service.

TROUBLESHOOTING
---------------
- "macOS cannot verify the developer": see step 2 (right-click → Open).
  Only once.
- The window does not open: launch the application again; if the problem
  persists, the « error.log » file next to the application contains
  details to send to the developer.
- The « data » folder does not appear next to the application (protected
  location): Finder → « Go » menu → « Go to Folder… » →
  ~/Library/Application Support/Sumptus
- Start over: close the application and delete the « data » folder
  (⚠️ everything is erased — make a backup first if needed).
- Moving to another computer: copy the « data » folder next to the new
  application.
- Update: download the new archive and replace « Sumptus.app » (keep your
  « data » folder).

⚠️ Experimental application — provided for demonstration purposes only, not
guaranteed in any way.

MIT License — source code: github.com/LostInTheBugs/Sumptus
