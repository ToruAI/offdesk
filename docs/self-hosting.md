# offdesk on your own server

`offdesk serve` puts the live screen behind a sign-in, so you can open it from a computer or a phone: pick a client, record with the microphone, talk to the agent. The local screen (`offdesk live`) is unchanged: no sign-in, `127.0.0.1` only.

You need a server with Docker and one way to get HTTPS: Tailscale (only your devices see it) or a domain with a reverse proxy (the whole internet sees the sign-in page). Browsers give the microphone only to HTTPS pages. **Prefer Tailscale**: the sign-in is then the second lock, not the only one.

## Install

```bash
git clone <this repository> offdesk && cd offdesk
cp .env.example .env && chmod 600 .env
docker compose build
docker compose run --rm --no-deps offdesk serve --hash-password     # asks for a password, prints its hash
```

In `.env` set:

- `OFFDESK_PASSWORD_HASH`: the line printed above. Use a long random password from a password manager.
- `OFFDESK_PUBLIC_URL`: the exact address you will type, for example `https://offdesk.example.com`. Requests for any other address are refused. Several addresses: separate them with commas.
- Claude, one of: `CLAUDE_CODE_OAUTH_TOKEN` (run `claude setup-token` on your computer and paste the result) or `ANTHROPIC_API_KEY`. You can also sign in inside the container, the login stays on the volume: `docker compose exec offdesk claude`.
- `ELEVENLABS_API_KEY` for live transcription (optional).

Then start it and add clients:

```bash
docker compose up -d
docker compose exec offdesk offdesk init /data/clients/acme --name "Acme" --lang en      # a new client
tar -C ~/clients -c acme | docker compose exec -T offdesk tar -x -C /data/clients        # or copy an existing folder
docker compose ps                                                                        # should say: healthy
```

Use `tar`, not `docker cp`: files must belong to the container's user.

### With Tailscale

On the server, with HTTPS certificates turned on in the Tailscale admin console:

```bash
tailscale serve --bg 8470
```

Set `OFFDESK_PUBLIC_URL=https://<machine>.<tailnet>.ts.net` and run `docker compose up -d` again. Do not use `tailscale funnel`: it opens the page to the internet.

### With a public domain

Point the domain at the server and put a reverse proxy in front of `127.0.0.1:8470`. Caddy gets the certificate by itself:

```
offdesk.example.com {
    reverse_proxy 127.0.0.1:8470
}
```

With nginx also set `proxy_set_header Host $host;`, `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`, `client_max_body_size 50m;` and `proxy_read_timeout 1h;`. If the proxy runs in Docker (Traefik, Coolify), remove `ports:` from `compose.yaml` and let it reach port 8470 over the Docker network. Never publish port 8470 itself: it speaks plain HTTP, and with `OFFDESK_TRUST_PROXY=1` a direct visitor could invent the address that the limit on guesses counts.

## On the phone

Open the address, sign in, pick a client, tap **Transcript**, then record and confirm that the other person agreed. The screen is kept on while recording; a locked phone or an incoming call stops the microphone. The online-call mode (microphone + computer sound) needs a computer, so a phone does not show it.

After an upgrade, reload open tabs before starting a recording. Audio uploads must carry the client identifier from the recording. A pending upload with no matching identifier stays in the browser, even if a different client now uses the same folder name. Restart the server after replacing a client folder.

If the connection breaks, the sign-in lapses or the server restarts, recording goes on. Audio is kept in the browser until the server confirms the whole recording, and the rest is sent by itself. If you closed the page, open the client list on the same device and browser: the rest is sent from there. Two limits: a recording can only *start* while connected, because the consent note is written on the server first, and live transcription pauses without a connection (transcribe the audio afterwards). Private windows keep audio only as long as the page is open.

## What protects the data

- Without a session only the sign-in page, its static files and `/healthz` answer.
- The password is kept as a scrypt hash. Five wrong passwords from one place start a wait that doubles up to 15 minutes. A browser that signed in before has its own count, so a stranger who keeps guessing cannot lock it out. A new device may have to wait until the guessing stops (up to 15 minutes).
- The session cookie is `HttpOnly`, `Secure`, `SameSite=Strict`. A session ends after 12 idle hours, after 7 days, on sign-out and on a restart. Every change also needs the right `Origin` and a token from the page.
- Each client has its own address, state and agent. Folder names are looked up in the list of clients; links to other folders are refused.
- The agent (chat and the analysis after a conversation) has no shell, no web access and no Git here, and sees only the folder of its client (Claude Code runs with `--restricted`). Transcripts contain other people's words, so they must not be able to make the agent run anything. Antigravity (`agy`) is off, because it has no such switch.
- Background web checks are off for new clients until enabled. Existing saved settings are respected. Web checks during a call are a separate process with one tool, web search, which runs at Anthropic. It sees neither the client folder nor the goal, only a short search phrase. It cannot open pages: a page tool would run on your server, and Claude Code cannot keep it (with redirects and DNS answers) away from `localhost`, your private network, Tailscale or the cloud metadata address. The price: facts come from search results only, so none is marked more than "fairly certain". Open the source link before you rely on one. The switch on the screen turns the checks off for that client, and each client has its own daily limit (2 USD by default).
- The container runs without root and without capabilities, on a read-only system. It writes only to the `/data` volume.

What stays on you: the disk is not encrypted by offdesk, transcripts go to ElevenLabs and Anthropic just as on your computer, and anybody with root or Docker rights on the server can read everything. The chat does not commit: back up the volume and commit client folders yourself.

```bash
docker compose exec -T offdesk tar -c -C /data clients > offdesk-backup.tar     # recordings included: store it encrypted
git pull && docker compose up -d --build                                        # update; do it when nobody is recording
```

To change the password, make a new hash and run `docker compose up -d`; everybody is signed out. Refused sign-ins are in `docker compose logs`. Recordings have no length information unless you build with `--build-arg WITH_FFMPEG=1`.

## Settings

| Variable | Meaning |
|---|---|
| `OFFDESK_PASSWORD_HASH` | required; the server does not start without it |
| `OFFDESK_PUBLIC_URL` | required; `https://…` (plain `http://localhost:<port>` only for a try-out) |
| `OFFDESK_TRUST_PROXY` | `1` = the visitor's address comes from the last entry of `X-Forwarded-For` |
| `OFFDESK_HOST`, `OFFDESK_PORT`, `OFFDESK_CLIENTS` | address, port and clients folder; set in the image |
| `OFFDESK_HOST_PORT` | port on the server in `compose.yaml` (default 8470) |
| `CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY` | keys |

Each secret also works as a file: `OFFDESK_PASSWORD_HASH_FILE=/run/secrets/…` and so on.

Without Docker: `OFFDESK_PASSWORD_HASH=… uv run offdesk serve <clients folder> --url https://…`. It listens on `127.0.0.1:8470` unless you pass `--host`.
