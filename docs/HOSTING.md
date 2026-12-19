# Phone access

The Mac version continues to run on loopback. The optional hosted entry point is `app:app` in `app.py`. It serves a single household. Both phones must use the same HTTPS address. A sleeping database or server may delay the first request. Free service quotas and availability can change.

## Before sharing

- Keep the repository private. Never add the data folder, passwords or database URLs to Git.
- Require HTTPS on the hosting platform. In the hosting environment, set `TIDYTURN_PASSWORD` to a unique random password of at least 20 characters from a password manager. Use the username `home` on each phone. Both users have full editing privileges. Rotate the password if either phone is lost.
- Use one production deployment. Keep production credentials away from previews. Never point a public tunnel at the unauthenticated Mac server.
- A new database starts with the starter chores and generic names. The Mac save stays separate. Use Settings to customize the household. Copying catalog JSON does not transfer completion history.
- Reload before editing the catalog on another device. A catalog save replaces the entire catalog. Checkmarks are saved individually. Refresh to see the other person's changes.

## Vercel with Neon

1. Import the private repository into a personal Vercel Hobby project. Use the Flask framework preset, the repository root, and the default build settings.
2. Connect a Neon Free Postgres database to Production. Confirm the integration supplies `DATABASE_URL` with TLS enabled. Set the household password in Production as described above.
3. Deploy. The first authorized API request creates the household row. Verify the production address asks for login in a private browser tab. Check a chore on one phone, reload the second phone, and undo the test checkmark.

## PythonAnywhere

Use a free web app with HTTPS forced on, one worker, and persistent home-directory storage. Renew before the free app expires. Install Flask from requirements.txt in the web app's virtual environment. Set `TIDYTURN_DATA_DIR` to a private absolute directory outside the code checkout. Set the household password outside the repository. Add the checkout to the WSGI Python path and import `from app import app as application`. Reload and check login and persistence as above.

## Hosted tests

With the dependencies from requirements.txt installed, run `PYTHONPATH=. python3 tests/cloud.py`. To include the disposable database test, install pgserver for testing only and set `TEST_PG=1`. The tests replace database settings within their own process.
