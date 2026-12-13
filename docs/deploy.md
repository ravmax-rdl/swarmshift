# Deploying Swarmshift

Two free hosts, both deployed from `main`:

| Part | Host | Address | Deployed by |
| --- | --- | --- | --- |
| Viewer: the React build, plus the precomputed grid, the sensitivity and ablation summaries and the demo runs | Cloudflare Pages | `https://swarmshift.pages.dev` | CI's `deploy-viewer` job (`.github/workflows/ci.yml`) |
| API: replays, and new runs from the viewer's run form | Render, free web service | `https://swarmshift-api.onrender.com` | Render, from `render.yaml`, once CI passes |

The viewer works without the API. When the API doesn't answer, it plays the precomputed runs, shows "Waking the server" and opens the run form once the API answers.

Both addresses were free on 13 Dec 2026. If either name is taken by the time you create it, Cloudflare and Render add a few random characters. Use the address they print wherever these steps give one.

## What you need

- Admin rights on the GitHub repository, and `gh` signed in (`gh auth status`).
- `bun` (for `wrangler`).
- About 30 minutes. Neither host asks for a card for these steps; if Render does, see [Troubleshooting](#troubleshooting).

## 1. Merge the deploy changes

Render reads `render.yaml` from `main`, so merge the branch that adds it first. CI on `main` then passes; `deploy-viewer` and `keepalive` stay skipped until step 4 sets their variables.

## 2. Cloudflare Pages

1. Create a free account at <https://dash.cloudflare.com/sign-up>.
2. Sign in from the terminal. A browser window asks you to allow `wrangler`:
   ```sh
   cd web
   bunx wrangler login
   ```
3. Create the project. Its name becomes the address:
   ```sh
   bunx wrangler pages project create swarmshift --production-branch main
   ```
   Check the address the command prints: `swarmshift.pages.dev`, or that name with a suffix.
4. Note your **Account ID**: `bunx wrangler whoami` prints it.
5. Create an **API token** for CI: Dashboard → *My Profile* → *API Tokens* → *Create Token* → *Create Custom Token*.
   - Name: `swarmshift-ci`
   - Permissions: **Account** · **Cloudflare Pages** · **Edit**
   - Account Resources: Include · your account
   - *Continue to summary* → *Create Token*. Copy the token now: Cloudflare shows it once.

Pages deploys from CI through direct upload, so the project has no Git connection in Cloudflare. Leave it that way: a direct-upload project can't switch to Git integration later, and CI is what builds the grid into the site.

## 3. Render

1. Sign up at <https://dashboard.render.com/register> **with GitHub**.
2. Dashboard → *New* → *Blueprint*. Connect GitHub when asked, and give Render access to the `swarmshift` repository (only that one is enough).
3. Pick the repository and branch `main`. Render reads `render.yaml` and lists one service, `swarmshift-api` (Docker, Free, Singapore).
4. It asks for `SWARMSHIFT_CORS_ORIGINS`. Enter the viewer's address from step 2.3, with no trailing slash:
   ```
   https://swarmshift.pages.dev
   ```
5. *Apply*. The first build takes about 5 minutes. Watch it under the service's *Events* and *Logs*.
6. Copy the service's address from the top of its page, `https://swarmshift-api.onrender.com` or with a suffix, and check it:
   ```sh
   curl https://swarmshift-api.onrender.com/api/health
   # {"status":"ok","schema_version":"1.7.0"}
   ```
7. In the service's *Settings*, check that *Auto-Deploy* says **After CI Checks Pass**.

## 4. GitHub secrets and variables

From the repository root, with the values from steps 2 and 3:

```sh
gh secret set CLOUDFLARE_API_TOKEN      # paste the token from step 2.5
gh secret set CLOUDFLARE_ACCOUNT_ID     # paste the Account ID from step 2.4
gh variable set PAGES_PROJECT --body swarmshift
gh variable set API_BASE --body https://swarmshift-api.onrender.com
```

`gh secret list` should show the two secrets and `gh variable list` the two variables. The viewer bakes `API_BASE` in at build time, so set it before the viewer's first deploy.

The Hugging Face settings (`HF_TOKEN`, `HF_SPACE_ID`, and `SWARMSHIFT_CORS_ORIGINS` as a GitHub variable) are no longer used. Delete them if you made them:
`gh secret delete HF_TOKEN; gh variable delete HF_SPACE_ID; gh variable delete SWARMSHIFT_CORS_ORIGINS`.

## 5. Deploy the viewer

Rerun CI on the latest `main` commit so `deploy-viewer` runs with the new settings:

```sh
gh run list --workflow ci.yml --branch main --limit 1     # note the run id
gh run rerun <run-id>
gh run watch <run-id>
```

`deploy-viewer` runs the full grid into the build, so it takes a while. Then start the keep-awake job once by hand rather than waiting for its schedule:

```sh
gh workflow run keepalive.yml
gh run list --workflow keepalive.yml --limit 1
```

## 6. Check it

1. `curl https://swarmshift.pages.dev/runs/index.json` lists the runs.
2. Open <https://swarmshift.pages.dev>. The floor plays, and the KPI board and models card fill in.
3. Use the run form to start a new run (`peak`, any policy). The browser's console shows no CORS error, and the run arrives. Note how long a full peak shift takes on Render's 0.1 CPU (expect around a minute) for spec §5.9, before the video is recorded.
4. Put the address in the README's **Prototype link** line and in the report.

## After that

- **Every merge to `main`** deploys both: CI publishes the viewer, and Render rebuilds the API once every check on that commit has passed. A commit whose message contains `[skip render]` doesn't redeploy the API.
- **Pull requests** from this repository get a viewer preview at `<branch>.swarmshift.pages.dev` (the branch name lowercased, other characters turned into hyphens). Previews call the production API, which only allows the origins in `SWARMSHIFT_CORS_ORIGINS`, so a preview plays the static runs and hides the run form. To try the run form on a preview, add its address to that variable in Render (comma-separated), which restarts the service.
- **Runs made on Render don't last.** Its free disk is wiped whenever the service restarts, redeploys or sleeps; the image's own `tiny-fifo-0` and the viewer's precomputed runs are always there.

## Free-tier limits to know

| | Cloudflare Pages (Free) | Render (Free web service) |
| --- | --- | --- |
| Compute | static files only | 0.1 CPU, 512 MB RAM (one run peaks at about 200 MB) |
| Sleep | never | after 15 minutes without a request; about a minute to wake. `keepalive.yml` visits every 10 minutes |
| Quotas | 500 builds a month; 20,000 files of up to 25 MiB per site | 750 instance hours a month per workspace: one service, always on. Out of hours, free services are suspended until the next month |
| Disk | — | ephemeral |

Render may restart a free service at any time, and says free services are not for production. For a judged prototype that's acceptable.

## Troubleshooting

- **`deploy-viewer` is skipped:** `PAGES_PROJECT` isn't set, or the run started before you set it. Rerun it.
- **`deploy-viewer` fails at wrangler with an authentication error:** the token lacks *Account · Cloudflare Pages · Edit*, or the Account ID belongs to another account.
- **The run form never appears:** open the browser console. A CORS error means `SWARMSHIFT_CORS_ORIGINS` in Render doesn't match the viewer's address exactly (scheme, no trailing slash). No error and `/api/health` times out: the service is waking, so wait a minute.
- **Render never deploys a new commit:** with *After CI Checks Pass*, Render skips a commit if any check on it failed. Fix CI, or deploy by hand from the service's *Manual Deploy* menu.
- **Render asks for a card:** cards are optional for free services. If your account asks anyway and you don't want to add one, the viewer still works on its own: leave `API_BASE` unset, and the viewer plays the precomputed runs.
- **The image fails to build:** the `api-image` job in CI builds the same Dockerfile, so its log shows the error first. To build it locally: `docker build -f deploy/api/Dockerfile -t swarmshift-api . && docker run -p 10000:10000 swarmshift-api`.
