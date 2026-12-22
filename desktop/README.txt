SUMPTUS — DESKTOP APPLICATION (Windows)
=======================================

🌍 Other languages: Français → LISEZ-MOI.txt · Deutsch → LIESMICH.txt ·
   Lëtzebuergesch → LIES-MICH.txt

Your household accounts on YOUR own computer: who paid what, who owes whom,
and where the money goes. No server, no online account, no connection
required: your data never leaves the machine.

INSTALLATION (2 minutes, no installer)
--------------------------------------
1. Unzip « Sumptus-Windows.zip » wherever you want (for example:
   Documents\Sumptus). Avoid « Program Files », Windows blocks data writing
   there.
2. Double-click « Sumptus.exe ».

   First launch: Windows may display « Windows protected your PC »
   (SmartScreen — normal for an unsigned application). Click « More info »
   then « Run anyway ».

   Windows Defender may also flag a Trojan: this is a known FALSE POSITIVE
   for unsigned applications. Click the alert → « Actions » → « Allow on
   device ».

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
Everything lives in the « data » folder next to Sumptus.exe:
   - sumptus.db : the database (members, expenses, categories…).

Backup = copy this « data » folder to a USB stick or external drive from
time to time. Restore = put the folder back in place.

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
Close the window (the cross). The application stops — no background service.

TROUBLESHOOTING
---------------
- « Windows protected your PC »: normal (unsigned application), see step 2.
- The window does not open: check that your antivirus is not blocking
  Sumptus.exe, then relaunch.
- Start over: close the application and delete the « data » folder
  (⚠️ everything is erased — make a backup first if needed).
- Moving to another computer: copy the « data » folder next to the new
  Sumptus.exe.

⚠️ Experimental application — provided for demonstration purposes only, not
guaranteed in any way.

MIT License — source code: github.com/LostInTheBugs/Sumptus
