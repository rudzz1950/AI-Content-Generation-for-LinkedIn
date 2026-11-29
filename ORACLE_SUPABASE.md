# Oracle VM and Supabase deployment

This prepares the scheduled digest delivery history for PostgreSQL. The local review app still uses its own SQLite database and is not ready to expose publicly. The job remains an abstract-only draft generator, not an independent factual verifier.

1. Create an Oracle Always Free Linux VM and a Supabase project. Confirm the VM and all selected resources are labelled Always Free.
2. On the VM, clone the repository and create a Python 3.11+ virtual environment. Install `pip install -r requirements-digest.txt`.
3. In Supabase's Connect dialog copy the Postgres connection string. Use the session pooler if the VM only has IPv4. Configure `DATABASE_URL` securely with the complete connection string. TLS certificate verification is required. Do not paste credentials in chat or commit them.
4. Set the SMTP and model credentials listed in `DAILY_DIGEST.md` in a file readable only by the service user, or a server secret manager. Configure `DATABASE_URL` there as well. The job creates its `deliveries` table on first run; the database role must have permission to create and update this table. Restrict this role's privileges after setup. The database remains server-side; never send the database password to the browser.
5. Run a single manual test with the environment configured. It sends an actual email. Verify the email and the `sent` record before enabling scheduling.
6. Schedule the job at 09:00 Asia/Kolkata with a systemd timer or cron as described in `DAILY_DIGEST.md`. Run only one scheduler instance. Monitor failures and back up the database independently.

Existing SQLite delivery history is not migrated automatically. Copy it before switching or previously processed papers may be selected again. If the VM or database is unavailable, the job fails; no automatic catch-up is configured. The free tiers can pause or reclaim idle resources, and model/email usage can have separate costs.
