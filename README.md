# RF Safe Training Atlas feedback service

Tiny public comment API for [the training atlas](https://rf-safe-training-atlas.onrender.com/rf-safe-training/). Reviewers (including ChatGPT) can POST feedback or a proposed fix with no login. Comments are public and the atlas pages fetch them live.

This branch (`feedback-service`) holds only the service. Comments themselves are stored as JSON files on the `feedback` branch, under `feedback/<version>/<timestamp>-<id>.json`. Neither branch is the static site (`main`), so saving a comment does not redeploy the atlas and comment files are not copied into the public site build.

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
