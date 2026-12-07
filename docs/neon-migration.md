# Moving the database from Render Postgres to Neon

Why: Render's free Postgres expires; Neon's free plan doesn't. The app today shares the
old Render database, which will be deleted when it expires.

## What gets moved

| Data | Moved? |
|---|---|
| Accounts that own saved data (`auth_user`, only those) | yes, same ids |
| Saved lines and stations (`myapp_favorite`) | yes, same ids |
| Push alert sign-ups (`myapp_pushsubscription`) | yes, same ids |
| Service alerts (`myapp_servicealert`) | no: the app downloads fresh ones by itself |
| Sessions | no: people stay signed in through Firebase, the site just asks again |

Nothing is ever deleted or changed in the old database. The copy only reads from it.

## Steps (on Render → nyc-transit-hub → Environment)

1. **Add** a variable `OLD_DATABASE_URL` and paste the *current* value of `DATABASE_URL` into it.
2. **Edit** `DATABASE_URL` and replace its value with the Neon connection string
   (Neon console → project → Connect → pooled connection, `...neon.tech/neondb?sslmode=require`).
3. **Save, rebuild and deploy.**

During that deploy, `python manage.py migrate` builds the tables on Neon and then
migration `0005_copy_from_old_database` copies the rows across, checks every row arrived,
and fixes the id counters. The build log shows lines like
`copied myapp.Favorite: 12 new, 0 already there (old database has 12)`.

Safety nets:
- If `DATABASE_URL` points at Neon but `OLD_DATABASE_URL` is missing, the migration stops
  the deploy on purpose. Render keeps the previous version running on the old database.
- If the old database can't be reached, or any row fails to copy, the whole copy is
  rolled back and the deploy fails. Same result: the old version keeps running.
- Running the copy again only adds rows that aren't there yet (no duplicates).
- To start Neon empty on purpose, set `SKIP_DATA_COPY=1` instead of `OLD_DATABASE_URL`.

## Checking it worked

- Build log: the `copied ...` lines, with "added" equal to "old database has".
- Site: sign in, your saved lines and stations are there.

## Rolling back

Put the old value (still in `OLD_DATABASE_URL`) back into `DATABASE_URL` and deploy.
The old database was never changed, so it's exactly as before the move. (Anything saved
on Neon after the move would not be on the old database.)

## After a week or so

Once you're happy, you can delete `OLD_DATABASE_URL` from Render. The old database
can then expire without affecting the site.
