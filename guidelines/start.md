# Start at a new client

Goal: in one short session the FDE has a client folder, a first map of the company from public sources, and questions for the first visit.

1. **Interview the FDE** (one question at a time, short, one thing per question): company name, registry number (KRS) or tax id (NIP), website, who invited us, why we are there, who we will meet first (first name and role), what the client says hurts. Do not ask what you can look up. When the FDE answers "nie wiem jeszcze", accept it and go on to the next point; ask every point once. Write into CONTEXT.md only the answers that were given; an unasked point is not "unknown".
2. **Create the client folder** from `templates/client/` (`<root>/clients/<slug>`, where `<root>` is `root` in `~/.config/toru/config.json`, default `~/ToruAI`; or where the FDE says). Fill `fde.json`. If the FDE has a team repository for the client, work inside its clone.
   Initialize its native Relate directory store through the Graph API from the framework root (`CLIENT` is the client folder):

   ```bash
   uv run python - <<'PY'
   from pathlib import Path
   from tools.ontology.graph import Graph

   store = Path("CLIENT") / "graph"
   store.mkdir(parents=True, exist_ok=True)
   with Graph(store):
       pass
   PY
   ```

   Use `graph/`, not a `.rl` file; do not import a Markdown model. Open `Graph(client / "graph", read_only=True)` for reads and close it after each operation. An existing unreadable store is an error, not an empty client.
3. **Registry**: use the `krs` scripts from this repository (`<root>/internal/skills/krs/scripts/`, even if a global `krs` skill exists on the machine), run with `uv run --with playwright python <script>` so no install is needed (Chrome must be installed). Minimum without extra tools: NIP → KRS via `https://wl-api.mf.gov.pl/api/search/nip/<NIP>?date=<today>`, then the current extract `https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/<KRS>?rejestr=P&format=json`. Financial statements (revenue, result, wages over years) need the skill's headless scripts; if they fail, say so and continue. **Check identity**: the NIP, KRS, name and address from the registry must match the website (footer, contact, privacy policy) and what the FDE said; similar names and group companies are common. If they do not match, stop and ask the FDE. Save the material you used as a `source` node (`kind: document`, `body` with the summary, exact quotations and key numbers, ISO `date`, `provenance` with the URL and retrieval context, and the applicable `consent` record; people as first name and role). Keep raw JSON outside git. Use a generic User-Agent; never send the FDE's name or email to any site. The free KRS API masks board members' names (`S******* C****`): take first names from the company's own pages (contact, investor relations) or rejestr.io (`rio_grab.py`, may fail on a fresh machine); if neither works, the person is the role with "imię nieznane".
4. **Website**: read the main pages (offer, about, contact, careers). Create document `source` nodes with the quoted body, date, URL provenance and applicable consent record. Do not cite a URL without storing the quoted text.
5. **First nodes** (`review: proposed`): use `Graph.add_node(name, type, meta, source=source.id, quote=quote)` with `TYPES` from `tools.ontology.enums`; companies, people, services and departments are `TYPES.ENTITY` with a `category` (ontology.md). Quote only the source nodes you just saved (first names only there too, so no surname reaches the model): the company (with registry numbers and revenue by year), services from the website, people named in the registry — board members, proxies (prokura) and main shareholders (first name and role only); related companies as separate company nodes with `PART_OF` or a note, departments only if a source mentions them. `name` is display text; keep the returned UUID `id` for references. Create sources with `Graph.add_node(name, TYPES.SOURCE, meta)` before citing them. Domain relations use `Graph.link_node(node.id, target.id, RELATIONS.PART_OF, source_id=source.id, quote=quote)`; citation edges are `SOURCED_FROM`.
   Here and in the other workflows, `Graph.add_node`, `Graph.link_node`, `Graph.add_value` and `Graph.update_node` name instance methods, not static calls: invoke them on `graph` inside `with Graph(client / "graph") as graph:`. Import both `TYPES` and `RELATIONS` from `tools.ontology.enums`; `client` is a `pathlib.Path`. Use a separate read-only connection for inspection, not for authoring.
6. **CONTEXT.md**: who they are, the money question as far as known, the decision this work should inform, consent rules for recordings.
7. **First questions**: `guidelines/first-visit.md` — one opening from the registry numbers, then the walk through the order path and where it hurts. Use questions.md for the format (with follow-ups).
8. **Quick check with the FDE**: confirm the company identity and the first nodes in one short message (they come from public sources, so a group approval is fine; without an answer they stay `proposed` until the session after the first visit). Public sources for a group approval: the registry, financial statements, the company's website and its official reports (e.g. NewConnect/ESPI); approving a node approves the facts quoted in it, not more. Apply only the actual approvals through `Graph.update_node(node.id, {"review": "approved"})`; approval does not independently confirm a number. Render the work view with `uv run python tools/render.py CLIENT --mode work`, write the first `log.md` entry ("start"), commit and push.
9. **Close the start without being asked**, in one message: the map is on the live screen (tab "Mapa firmy"); the five most important questions and where the file is; before the visit: agree the date and the person, read the questions, ask for consent to record; after the visit: `fde after-visit` with the recording or notes.

Keep it light: this step should cost the FDE's agent little. Do not analyse data here.
