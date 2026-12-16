# Deploying the LCA Carbon Calculator

Goal: a public URL on **Streamlit Community Cloud** (free) while this GitHub
repository **stays private**. Do not change the repository's visibility.

Community Cloud can deploy a private repo once Streamlit is allowed to read it.
Viewers of the app do not need access to the code.

`setup-git.sh` is retired. It used to delete `.git`. Running it now only prints
a warning and exits. Do not use it.

Button labels below follow Streamlit's deploy docs (docs.streamlit.io, 2026).
If a label differs, follow the on-screen prompts.

---

## Deploy settings

Type these into the form at **https://share.streamlit.io**:

| Field | Value |
|---|---|
| Repository | `upasanasen/lca-carbon-calculator` |
| Branch | `main` (after the deploy-readiness pull request is merged) |
| Main file path | `app.py` |
| Python version | **3.12** (Advanced settings). This is Community Cloud's documented default. |

`runtime.txt` in the repo root also says `python-3.12`. Community Cloud's own
docs set the version in **Advanced settings**, not from that file. Pick **3.12**
in the form so the two agree.

Leave **Secrets** empty. The app runs with no API key. EC3 stays off and shows
a short note. Add `EC3_API_KEY` later only if you want live EC3 search.

The optional App URL subdomain is yours to choose. Do not write a
`streamlit.app` address into the README until the deploy has succeeded.
The placeholder is the HTML comment `<!-- DEMO_URL -->`.

---

## Steps

1. Merge the deploy-readiness pull request into `main` first, if it is not
   already there. The form deploys the branch you name.
2. Go to **https://share.streamlit.io** and sign in with GitHub.
3. Authorise Streamlit to read this **private** repository. Do not make the
   repository public.
4. Click **Create app**. If asked whether you already have an app, choose
   **Yup, I have an app**.
5. Enter the repository, branch, and main file path from the table above.
6. Open **Advanced settings**, set **Python version** to **3.12**, and leave
   Secrets blank. Save.
7. Click **Deploy**. The first build installs the pinned `requirements.txt`.

When the app is up, replace the `<!-- DEMO_URL -->` block in `README.md` with
the real link.

---

## What to expect once live

- The first screen is the **1,000 m² office** example (concrete frame and a CLT
  option). Results are visible without typing. Factors are the generic seeds.
- **B6 stays 0** until someone applies a grid preset or types a factor.
- **ÖKOBAUDAT search works** over HTTPS. No key.
- **EC3 shows a short note** and does not error when no key is set.
- **openLCA reports not found.** That connector is local-only.

## Updating the live app

A push to `main` redeploys. Dependency changes can take a few minutes to install.

## Sources

- Deploy your app — https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- Python version — https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/upgrade-python
