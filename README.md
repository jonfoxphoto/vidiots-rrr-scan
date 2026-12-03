# RRR @ Vidiots ticket watcher

Checks Vidiots every 10 minutes and **pings you on Discord** when **RRR** is listed or has tickets on sale. Email is an optional backup.

**What it watches**
- The [Coming Soon page](https://vidiotsfoundation.org/coming-soon/): it finds the RRR listing and any `/purchase/…` showtime links under it.
- The [RRR page](https://vidiotsfoundation.org/movies/rrr/): it looks for showtime buttons there too.

**Alerts you'll get** (each one @mentions you)
- 🎟️ **"RRR tickets are on sale"**: sent once for each new showtime, with direct ticket links.
- 👀 **"RRR just appeared on Coming Soon"**: sent once if RRR is listed but has no online tickets yet (for example, walk-up only).

It runs free on GitHub Actions, so nothing has to stay running on your computer.

---

## Setup (about 10 minutes)

### 1. Discord webhook
You already have one. In Discord it's under **Server Settings → Integrations → Webhooks**. Treat the webhook URL like a password: it goes in a GitHub secret only, **never into a file in the repo**. Anyone who has the URL can post to your channel.

### 2. Create a GitHub repo
1. Create a new **public** repo (for example, `rrr-watch`). Public repos get unlimited free Actions minutes. Your secrets stay encrypted either way.
2. Upload every file from this folder, including the hidden `.github/workflows/rrr-watch.yml`. In the web UI, choose **Add file → Upload files** and drag the whole folder in.

### 3. Add secrets
Go to repo **Settings → Secrets and variables → Actions → New repository secret** and add:

| Name | Value |
|---|---|
| `DISCORD_WEBHOOK_URL` | your full webhook URL (`https://discord.com/api/webhooks/...`) |
| `DISCORD_USER_ID` | `619599907577135107` |

**Optional email backup:** also add `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` and `MAIL_TO`. For Gmail, that's `smtp.gmail.com`, port `465`, and an app password from myaccount.google.com/apppasswords. Leave these out to use Discord only.

### 4. Test it
1. Open the **Actions** tab and enable workflows if GitHub asks.
2. Choose **RRR ticket watch → Run workflow**, tick **Send a test notification**, and run it. You should get a Discord ping in about a minute.
3. Run it again without the box ticked. The log should end with something like `RRR listed: False; ticket links: 0; emails sent: 0`.

After that, the watcher runs on its own.

---

## Notes
- **Timing:** GitHub's scheduler can run late, sometimes by 5–15 minutes when it's busy. To check more often, add a free external pinger like cron-job.org that calls the workflow's `workflow_dispatch` API.
- **Staying alive:** GitHub pauses scheduled workflows in public repos after 60 days without activity. The script updates `state.json` at least once a month to prevent that.
- **Private repo instead?** That works too. Change the cron to `*/30 * * * *` so you stay within the 2,000 free minutes a month.
- **Reset:** To get alerts again for showtimes you've already been told about, replace the contents of `state.json` with `{}`.
- **If Vidiots redesigns the site**, the link patterns (`/movies/rrr/` and `/purchase/`) may change and the script will need a tweak. Run `python test_rrr_watch.py` to check the logic offline.
