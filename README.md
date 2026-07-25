# KittenWatcher

KittenWatcher checks the SPCA Roussillon cat adoption page and emails you when a
new listing is younger than four months.

## Setup

1. Activate the existing virtual environment:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

2. Copy the example configuration:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Edit `.env` and fill in your email settings. For Gmail, enable two-step
   verification and create an app password for `SMTP_PASSWORD`; do not put your
   normal Google password in this file.

4. Verify the website once using the watcher's dedicated Chrome profile:

   ```powershell
   python .\src\main.py --setup-browser
   ```

   Wait until the cat listings are visible, then close the entire Chrome
   window. This saves the site's verification cookie for future checks.

## Run

Test one check without sending email:

```powershell
python .\src\main.py --once --dry-run
```

On the first normal run, current listings are saved as the baseline and no
emails are sent. Every later listing is inspected and emailed only if its stated
age is less than four months. Matching kittens are also stored separately in
the `matching_kittens` section of `data\seen_cats.json`, including a direct
profile URL.

Baseline listings are initially added to `seen_ids` without opening every
profile at once. On the next successful check, all uninspected profiles are
opened sequentially in one shared Chrome session and recorded in
`inspected_ids`. A two-second delay between profiles reduces the request burst;
it can be changed with `PROFILE_DELAY_SECONDS`. Matching baseline kittens are
added to `matching_kittens` without sending an email; genuinely new matching
listings still trigger email.

The special `wild-whiskers` profile is ignored completely and is removed from
the saved state.

Start the continuous watcher:

```powershell
python .\src\main.py
```

Python opens one Chrome window and waits. Manually navigate that window to
`https://spcaroussillon.com/en/adopt/`. Once the cat listings are visible, leave
the window open. The watcher uses that same browser session to inspect pending
profiles, returns to the adoption page, and refreshes it every 10 minutes.

Keep the terminal and Chrome window open. Close the terminal with `Ctrl+C` when
you want to stop the watcher. The refresh interval is controlled by
`CHECK_INTERVAL_MINUTES` in `.env`.

To test against currently listed kittens, use:

```powershell
python .\src\main.py --once --dry-run --notify-existing
```

This also backfills the `matching_kittens` section with currently listed
kittens younger than four months, without emailing when `--dry-run` is present.

Delete `data\seen_cats.json` if you intentionally want to reset the baseline.
