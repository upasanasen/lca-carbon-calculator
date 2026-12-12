# Deploying the LCA Carbon Calculator

Goal: a live, shareable URL on **Streamlit Community Cloud** (free), from this
**public GitHub repository**.

The code is already on GitHub. You do not need to create a new repository or
re-initialise git. `setup-git.sh` is retired: it used to delete `.git`, and
running it now only prints a warning and exits. Do not use it.

Steps and button labels below were checked against Streamlit's docs in June 2026.
The UI changes occasionally — if a label differs, follow the on-screen prompts.

---

## Stage 1 — Confirm the GitHub repo

This project already lives in the public repository. Clone it the usual way
if you do not have a copy:

```bash
git clone https://github.com/upasanasen/lca-carbon-calculator.git
cd lca-carbon-calculator
```

Deploy from the `main` branch after the changes you want are merged. Do not
run a script that removes `.git`.

> Public is already how this repo is published, which is what the free
> Streamlit tier expects. (A private repo also works, but you must authorise
> Streamlit to access private repos when connecting GitHub.)

---

## Stage 2 — Deploy on Streamlit Community Cloud

1. Go to **https://share.streamlit.io** and sign in with your **GitHub** account.
2. When prompted, **authorise / connect GitHub** so Streamlit can read your repos
   and auto-update the app when you push.
3. Click **"Create app"** (upper-right).
4. Choose **"deploy a public app from GitHub"** and fill in:
   - **Repository:** `upasanasen/lca-carbon-calculator`
   - **Branch:** `main`
   - **Main file path:** `app.py`
5. (Optional) Set a memorable **App URL** subdomain, for example
   `lca-carbon-calculator.streamlit.app`. Pick the subdomain yourself.
   Do not copy a URL into the README until the deploy has succeeded and the
   address is real.
6. Click **Deploy**. The first build installs `requirements.txt`.

You will get a public `…streamlit.app` link. Put that link, and the Streamlit
badge, in the **Live demo** section of `README.md`. The placeholder there is
deliberately not a real URL.

---

## What to expect once live

- **ÖKOBAUDAT search works** — the app makes outbound HTTPS calls to the public
  soda4LCA API; no key needed.
- **The openLCA tab will show "not found"** — that's expected. openLCA is a
  local-only desktop integration; it does not run on a server.
- **EC3 is off until you add a key.** The app runs without one. To enable EC3,
  open the app's **Settings → Secrets** and set:

  ```toml
  EC3_API_KEY = "your-key-from-https://buildingtransparency.org/ec3/manage-apps/keys"
  ```

  `OPENEPD_API_TOKEN` is accepted as well. Do not commit the key. Without it,
  generic seeds and ÖKOBAUDAT remain the fallback.
- **Generic seed factors are indicative only** — fine for a demo; the UI labels
  them, and the README explains it.
- **B6 stays 0** until someone types a grid factor or applies a preset. The
  worked example does not turn B6 on.

## Updating the live app

Every push to `main` redeploys automatically:

```bash
git add -A
git commit -m "..."
git push
```

## Quick troubleshooting

- **App won't start / ModuleNotFoundError** → confirm `requirements.txt` is at the
  repo root (it is) and `Main file path` is exactly `app.py`.
- **ÖKOBAUDAT errors in the live app** → usually a transient API/network issue;
  the app falls back to generic/manual factors and shows a message. Retry.
- **EC3 errors** → the key is missing, rejected, or rate-limited. The rest of
  the app still runs. Check the secret name and the EC3 account's API access.
- **Want it private** → keep the repo private and, when connecting GitHub to
  Streamlit, grant access to private repositories.

## Sources
- Deploy your app on Community Cloud — https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- Connect your GitHub account — https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/connect-your-github-account
- EC3 API access — https://docs.buildingtransparency.org/ec3/api-and-integrations
