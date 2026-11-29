# GitHub Actions setup

The workflow can be run manually through Actions and is scheduled for 03:30 UTC (09:00 Asia/Kolkata). GitHub may delay or skip scheduled runs, and schedules run only when the workflow is on the default branch. On public repositories inactivity can disable scheduled workflows. This pull request does not enable the schedule until merged.

In repository Settings > Secrets and variables > Actions, add repository secrets `DATABASE_URL`, `OPENAI_API_KEY`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, and `EMAIL_TO`. Optional repository variables: `SMTP_PORT` and `OPENAI_MODEL`. Do not put credentials in the repository or workflow logs. Use a Supabase connection string and configure certificate verification according to Supabase's connection guidance. Configure database permissions and access controls before running.

The first manual run sends a real email if a new paper is found. The workflow refuses to fall back to ephemeral SQLite. The current implementation creates the deliveries table on first run; confirm database security before connecting it to a Supabase project. Scheduled runs are disabled until the repository variable `ENABLE_DAILY_DIGEST` is set to `true`, after verifying a manual run. Email and model services may charge for usage.

For Mailercloud, set repository variable `EMAIL_PROVIDER` to `mailercloud` and add the `MAILERCLOUD_API_KEY` secret. `EMAIL_FROM` must be a sender verified in Mailercloud; `EMAIL_TO` is your recipient. SMTP secrets are not needed for this provider. Configure the API key directly in GitHub; never commit or paste it into chat. An API success response indicates acceptance, not confirmed inbox delivery.
