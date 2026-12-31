# SMSBridge

Text patients from a scanned WinRx receipt. Built by PharmAid.

## Install (each PC that sends texts)

1. Run `SMSBridgeSetup-<version>.exe`.
2. **Settings → This PC:** enter the SQL Server (`SERVERNAME\SQLEXPRESS`) as in FaxBridge, then **Save and test**.
3. Plug in the barcode scanner. It must press Enter after each scan.

## First PC only

1. **Settings → Set up shared database.** The SQL login needs permission to create a database; if it is refused, do this once signed in as an administrator on the server.
2. Enter the pharmacy name, phone and TELUS keys, click **Find texting numbers**, pick one, **Save shared settings**.

If the PCs sign in to SQL with Windows accounts, or with a different login from the one that ran the setup, give each login access on the server:

```sql
USE SMSBridge;
CREATE USER [PC-OR-DOMAIN\user] FOR LOGIN [PC-OR-DOMAIN\user];
ALTER ROLE db_datareader ADD MEMBER [PC-OR-DOMAIN\user];
ALTER ROLE db_datawriter ADD MEMBER [PC-OR-DOMAIN\user];
```

## Locking Settings

**Settings → Lock these settings:** type a password and click **Set password**. It applies to every PC: Settings show a locked screen until the password is typed, and lock again when you switch tabs. It keeps staff out of the screen. It does not protect the database from someone who has the SQL login or can open this PC's files.

Forgotten password: on the server, run this, then wait a minute:

```bat
sqlcmd -S SERVERNAME\SQLEXPRESS -E -C -d SMSBridge -Q "DELETE FROM dbo.Settings WHERE Name='settings_lock'"
```

## TELUS setup

1. The number must be registered for texting with TELUS / RingCentral.
2. At developers.ringcentral.com, signed in as the user whose extension owns the number, create a JWT and give the app the permissions **SMS**, **ReadMessages** and **ReadAccounts**.

## Daily use

Scan the receipt, check the name and number, pick a template, **Send SMS**. If a patient replies STOP, or asks not to be texted, type or scan their number and tick **Do not text this number**.

Patient replies show on the **Replies** tab (last 14 days), and a small window pops up when a new one arrives. It only pops up on PCs where SMSBridge is open, and each PC closes its own. You can also read and answer them in the TELUS app.

**Unknown** status means RingCentral did not answer clearly. Check the TELUS app before sending again.

## Privacy

- WinRx's database is only read.
- Replies are read from TELUS each time and are not stored by SMSBridge. The pop-up shows the patient's name and message, so anyone who can see the screen can read it.
- The phone number and message text go to TELUS / RingCentral. Never put drug names in a text.
- History (name, PHN, number, message) is stored in the `SMSBridge` database. Add it to your backups.
- TELUS keys are stored unencrypted in that database, and the SQL password in `%APPDATA%\SMSBridge\config.json`. If either is exposed, delete the JWT and change the password.
- The log file (`%APPDATA%\SMSBridge\smsbridge.log`) holds no patient data.
