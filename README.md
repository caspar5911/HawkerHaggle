# Hawker Haggle 🍈🐟

A cozy mobile game: bargain with stallholders at Singapore wet markets, night markets and bazaars.
Android first; the Flutter app also builds for iOS. See [DESIGN.md](DESIGN.md) for how it fits together.

**Everything runs in the app.** The game, the stallholders, the prices and your progress live on the phone.
The only optional network use is an AI endpoint you choose in **Settings → AI**: any OpenAI-compatible
address (your own model, Ollama, LM Studio, OpenAI, OpenRouter...), a model name and, if needed, an API key.

- **Simple mode** (no AI set, works offline): tap suggested moves or type; replies are ready-made lines.
- **With an AI**: type anything; the AI reads it and the stallholder answers in Singlish. The game, not the AI,
  decides every price, so stallholders can't be talked into nonsense.

## App

```bash
cd app
flutter test                                   # game core, reference check, sweep, screens
flutter build apk --release --split-per-abi    # public build: no AI set by default
# a private build with your own endpoint filled in (keep it out of the public repo):
flutter build apk --release --split-per-abi --dart-define=AI_ENDPOINT=https://host/v1 --dart-define=AI_MODEL=name
# live check of the app's own code against a real endpoint:
AI_ENDPOINT=https://host/v1 AI_MODEL=name dart run tool/live_matrix.dart report.md
```

## Web version (GitHub Pages)

`tools/publish_web.sh "test N" https://<relay>/ai/v1 <model>` builds the web version and publishes it to
https://caspar5911.github.io/HawkerHaggle/. Browsers reach the AI through the game server's relay
(`/ai/v1/chat/completions`), which allows only that page; players need Tailscale access to the relay, and Chrome
asks once to "allow access to local network devices". Without it the web game plays in simple mode.

## Server (reference and older test builds)

`server/` is the original Python version of the game. It stays as the **reference**: the app's Dart core is
checked against its answers (`tools/export_fixtures.py` → `app/test/fixtures/reference.json`), and the AI prompts
are generated from it (`tools/gen_prompts.py`). It also still serves test builds 1–8 until they're retired.

```bash
cd server && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m pytest -q
```

When changing the game rules or prompts: change `server/hh`, run its tests, regenerate the fixtures and prompts,
port the change to `app/lib/core`, and run `flutter test`.

### Hawker Rush leaderboards

The existing `hawker-haggle.service` runs Hawker Rush and Ceiling Punch on the same API. Hawker Rush requires Node 24 on the service PATH or an absolute executable path in `HH_ARCADE_NODE` in `server/.env`. It runs a local replay worker per submission and uses the existing `HH_ARCADE_DB` and signing key. SQLite creates the two Hawker Rush tables on startup. Keep the database and its sibling `.key` private when backing them up. The nightly backup covers `accounts.db`, `hh.db` and `arcade.db` in `server/var`. Preserve the separate signing key when moving the service.

Before releasing a rules change, copy the matching `games/hawker-rush/public/engine.mjs` from caspars-arcade into `server/hh/hawker_rush_rules/engine.mjs` and compare the files with `cmp`. Change the engine version on both sides when replay rules change. From `server/`, run `.venv/bin/python -m pytest -q tests/test_hawker_rush.py tests/test_arcade.py` with the service's Node executable. These tests use temporary databases and verify both ranked modes end to end.

After installing the reviewed server revision and restarting the existing user service, send an OPTIONS preflight and POST `{"mode":"daily"}` or `{"mode":"speed"}` to `/ai/arcade/hawker-rush/top` on the arcade's configured server. Use the arcade page's Origin and check the allowed origin, Singapore period, and entries. Also POST `{}` to `/ai/arcade/ceiling-punch/top` to verify existing clients. Rankings accept the best verified result per submitted nickname in each period.

### Arcade accounts and Will It Fit saves

Hawker Rush and Will It Fit share usernames and sessions. Both `/ai/arcade/account/` and the original
`/ai/arcade/hawker-rush/account/` accept the same six POST actions (`signup`, `login`, `me`, `logout`,
`password`, `delete`). The player's account deletion and owner removal erase cloud progress for both games.

POST `{}` to `/ai/arcade/will-it-fit/progress` with the account's Bearer token. The response contains
`data` (a serialized JSON object, or null) and `rev` (zero for a new save). POST `{data, rev}` to
`/ai/arcade/will-it-fit/progress/save` to advance the revision. Each save can hold 256 KiB of UTF-8
JSON. On a 409, load the latest revision and resolve the conflict before retrying. The two Fit routes
share a limit of 30 requests per minute per account.

1. Before release, create a private, integrity-checked SQLite online backup of the active arcade
   database. On the standard install it lives at `~/projects/HawkerHaggle/server/var/arcade.db`.
   The reviewed backup utility can create the snapshot before the service restarts. From the reviewed
   worktree's `server/` directory, using the installed service's Python interpreter, run
   `python -c 'from pathlib import Path; from hh.backup import backup; root = Path.home(); backup(root / "backups/arcade-before-fit", var=root / "projects/HawkerHaggle/server/var")'`.
   Confirm the dated arcade snapshot exists.
2. Install the reviewed revision in the checkout returned by
   `systemctl --user show hawker-haggle.service -p WorkingDirectory --value`. Restart it with
   `systemctl --user restart hawker-haggle.service` and check `systemctl --user is-active hawker-haggle.service`.
   Startup creates the Fit save table and account-deletion trigger. Existing Rush logins and progress stay in their original tables.
3. Before publishing the browser update, check the public gateway from the configured arcade Origin.
   OPTIONS for the Fit save route should return 204 with that origin. POST `{}` without a token to the Fit
   load route and the shared `me` route should return 401. A disposable account can verify a save and load
   from two sessions, followed by password-confirmed deletion.
4. To roll back, restore the previous browser release, deploy a code revert to the backend, and restart
   the user service. Keep the live SQLite database so players retain progress made since deployment.
   The additive deletion trigger still removes Fit saves when an older server deletes an account.
