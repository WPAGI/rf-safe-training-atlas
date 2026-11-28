# RF Safe Training Atlas feedback, lookup and miss-report service

Tiny public comment API for [the training atlas](https://rf-safe-training-atlas.onrender.com/rf-safe-training/). Reviewers (including ChatGPT) can POST feedback or a proposed fix with no login. Comments are public and the atlas pages fetch them live.

This branch (`feedback-service`) holds only the service. Comments themselves are stored as JSON files on the `feedback` branch, under `feedback/<version>/<timestamp>-<id>.json`. Neither branch is the static site (`main`), so saving a comment does not redeploy the atlas and comment files are not copied into the public site build.

## Atlas lookup and miss report (added 2026-11-28)

- `GET /api/search?q=…&k=8[&log=0]` and `POST /api/search` `{"q":…}`: read-only Atlas search (concept map + BM25 + LSA, card links, coverage/gaps). Plain-text docs: `GET /api/help`.
- `POST /api/miss` `{"topic":"<miss_topic.key>"}`: reader flags a miss.
- `GET /api/misses`: public miss report (sanitized topics and counts). `GET /api/health`: index status.

The index is loaded from the live atlas (`ATLAS_ORIGIN/data/search/`, built by `tools/build_search.py` on every atlas build) and reloaded within 10 minutes of a new build, so atlas releases do not need a redeploy here. `atlas_search.py` is a copy of `tools/search/atlas_search.py` in the store; copy it again when the ranking changes.

Misses are kept as concept-tag topics with counts and the day first/last seen, never question text, IPs or personal details. They persist in `misses/topics.json` on the `feedback` branch (flushed every 15 s and on shutdown), so redeploys and free-tier spin-downs don't wipe them. Request logs drop query strings and client addresses on `/api/` paths.

## Endpoints

- `POST /feedback` — JSON body, see `GET /feedback/help`
- `GET /feedback?version=3.11` — public list
- `GET /feedback/help` — plain-text API docs
- `GET /` — health check

## Environment

- `PORT` — set by Render
- `GITHUB_REPO` — default `WPAGI/rf-safe-training-atlas`
- `GITHUB_BRANCH` — default `feedback`
- `ATLAS_ORIGIN` — default `https://rf-safe-training-atlas.onrender.com`
- `GITHUB_TOKEN` — fine-grained GitHub token with **Contents: Read and write** on that repo only. Never commit this. Set it in the Render dashboard as a secret.

## Local

    PORT=8787 python3 app.py
