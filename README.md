# Dilan Stories

A small, accessible, dependency-free website for publishing stories written by
Dilan. Stories live as plain text files and are compiled into a static site by
Python.

## Add a story

Create a `.txt` file in `stories/`:

```text
Title: The Story Title
Author: Dilan (Age 5)
Illustration: garden

The story begins here.
A single line break stays a line break.

A blank line starts a new paragraph.
```

`Summary:` is optional; without it, the story card shows the first part of the
story. Supported illustrations are `garden`, `beach`, `mushroom`, and
`waterfall`; anything else falls back to a friendly star.

## Build and test

```sh
python -m pip install -r api/requirements.txt
python scripts/build.py
python -m unittest discover -s tests -v
```

Use `./build-deploy.sh --build` on Linux/macOS or
`.\build-deploy.ps1 -Mode build` on Windows. The generated site is in `dist/`.

## Story encouragement

Every story has thumbs-up and heart buttons after the story. Counts are shared
by every reader, while an anonymous UUID stored in the reader's browser prevents
that browser from adding the same reaction more than once. No personal
information is stored. Opening a story also increments its read count; a browser
is counted at most once per story per UTC day so refreshes do not inflate it.
For basic abuse protection, the API accepts write requests only from the
same-origin website, caps request bodies at 2 KB, and permits at most 40 read or
reaction writes per IP and story per UTC day. IP addresses are HMAC-hashed
before storage, and rate-limit records expire automatically after two days.

The managed API is under `api/`. It keeps one small counters document per story
and stores one anonymous reaction document per browser. Cosmos DB requests use
the story slug as the partition key and point reads, avoiding expensive
cross-partition queries.

## Azure

The Bicep template provisions an Azure Static Web Apps resource named
`dilan-stories` on the explicitly selected `Free` tier. It also requests the
Cosmos DB Free Tier for shared reaction counts. The Cosmos Free Tier provides
1,000 RU/s and 25 GB at no charge for one eligible account per subscription.
If the subscription has already used that lifetime offer, deployment is
expected to fail rather than silently creating paid throughput. Nothing is
provisioned when running the local build or tests.

Build or deploy using the current `az login` session:

```sh
az login
./build-deploy.sh --all
```

On Windows PowerShell:

```powershell
az login
.\build-deploy.ps1 -Mode all
```

Use `--build`/`-Mode build` for only a local build or `--deploy`/`-Mode deploy`
to provision and deploy an existing `dist/` build. The scripts reuse the active
Azure CLI login, provision Bicep directly with `az deployment sub create`,
and deploy the frontend plus managed API with the Static Web Apps CLI.
The infrastructure creates `dilan-stories-rg` in the location set in
`infra/main.parameters.json` (currently `centralus`); no resource group or
location arguments are required. To change region, edit only that file.

