# Start at a new client

Goal: in one short session the FDE has a client folder, a first map of the company from public sources, and questions for the first visit.

1. **Interview the FDE** (one question at a time, short): company name, registry number (KRS) or tax id (NIP), website, who invited us and why, who we will meet first (first name and role), what the client says hurts. Do not ask what you can look up.
2. **Create the client folder** from `templates/client/` (`<root>/clients/<slug>`, where `<root>` is `root` in `~/.config/toru/config.json`, default `~/ToruAI`; or where the FDE says). Fill `fde.json`. If the FDE has a team repository for the client, work inside its clone.
3. **Registry**: use the `krs` skill. Minimum without extra tools: NIP → KRS via `https://wl-api.mf.gov.pl/api/search/nip/<NIP>?date=<today>`, then the current extract `https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/<KRS>?rejestr=P&format=json`. Financial statements (revenue, result, wages over years) need the skill's headless scripts; if they fail, say so and continue. **Check identity**: the NIP, KRS, name and address from the registry must match the website (footer, contact, privacy policy) and what the FDE said; similar names and group companies are common. If they do not match, stop and ask the FDE. Save what you used as a source file in `evidence/documents/` (summary and key numbers, not the raw JSON; people as first name and role) with a generic User-Agent; never send the FDE's name or email to any site.
4. **Website**: read the main pages (offer, about, contact, careers). Save a short source file in `evidence/documents/` with quotes.
5. **First nodes** (`review: proposed`), quoting only from the source files you just saved (first names only there too, so no surname reaches the model): the company (with registry numbers and revenue by year), services from the website, people named in the registry as board members (first name and role only), departments only if a source mentions them.
6. **CONTEXT.md**: who they are, the money question as far as known, the decision this work should inform, consent rules for recordings.
7. **First questions**: `guidelines/first-visit.md` — one opening from the registry numbers, then the walk through the order path and where it hurts. Use questions.md for the format (with follow-ups).
8. **Quick check with the FDE**: confirm the company identity and the first nodes in one short message (they come from public sources, so a group approval is fine). Render the work view, write the first `log.md` entry ("start"), commit. Show the FDE the map and the five most important questions.

Keep it light: this step should cost the FDE's agent little. Do not analyse data here.
