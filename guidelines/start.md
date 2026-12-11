# Start a new company workspace

Goal: in one short session create the company folder, an initial evidence-backed Relate graph from what the user shares and/or public sources, and the first discovery questions.

1. **Quick intake (1 compact batch, NOT one tiny question at a time):**
   Adapt to who you are talking to — the user may be a **founder/operator mapping their own company with you acting as their FDE**, OR an **FDE onboarding a client company**. Do not assume an external consultant ("who invited us in?") unless they mention a client engagement.
   Ask a **single compact batch of 3–4 short questions** (skip anything the user already gave or that you can look up):
   - **Company & website** (name, industry/country, and website or public filings URL if public — plus where to save the folder if not default).
   - **Your role & key people** (are we mapping your own company or a client's? Who are the key decision-makers or people we'll talk to — first name and role?).
   - **Why now & biggest suspected pain** (what triggered this mapping, and what hurts most operationally or financially right now?).
   - **Any existing material?** (transcripts, notes, exports, or docs to ingest right away — or say "none yet, interview me directly").
   Accept "don't know yet" / skipped items gracefully and never re-ask the same point. Write into `CONTEXT.md` only what was actually stated; an unasked point is not "unknown".
2. **Create the client folder** — easiest via `offdesk init <dir> --name "<Company>" --lang <en|pl>` (or copy `templates/client/` and initialize `graph/` through `tools.ontology.graph.Graph`):

   ```bash
   offdesk init ./my-company --name "My Company" --lang en
   ```

   Use `graph/`, not a `.rl` file; do not import a Markdown model. Open `Graph(client / "graph", read_only=True)` for reads and close it after each operation. An existing unreadable store is an error, not an empty client.
3. **Public registry / filings (optional, locale-aware):**
   - For **international / public companies** (or when no registry applies): use public website pages, investor relations, or official filings (e.g., SEC/govinfo) if relevant — or skip straight to Step 4/5 when working from direct interviews/transcripts.
   - For **Polish companies** (when KRS/NIP is known): query `https://wl-api.mf.gov.pl/api/search/nip/<NIP>?date=<today>` and `https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/<KRS>?rejestr=P&format=json`. Check that NIP, KRS, name, and address match the website; mask surnames (`first name and role only`, or role + `"first name unknown"`).
   - Always save any public material you cite as a graph-native `source` node (`kind: document`, full quoted `body`, ISO `date`, URL `provenance`, and `consent` record). Keep raw JSON outside git; use a generic User-Agent.
4. **Website (optional):** read the main pages (offer, about, contact, careers) if relevant. Create document `source` nodes with the quoted body, date, URL provenance and applicable consent record. Do not cite a URL without storing the quoted text.
5. **First nodes** (`review: proposed`): use `Graph.add_node(name, type, meta, source=source.id, quote=quote)` with `TYPES` from `tools.ontology.enums`; companies, people, services and departments are `TYPES.ENTITY` with a `category` (`ontology.md`). Quote only the source nodes you just saved (first names only there too, so no surname reaches the model). `name` is display text; keep the returned UUID `id` for references. Create sources with `Graph.add_node(name, TYPES.SOURCE, meta)` before citing them. Domain relations use `Graph.link_node(node.id, target.id, RELATIONS.PART_OF, source_id=source.id, quote=quote)`; citation edges are `SOURCED_FROM`.
   Invoke `Graph.add_node`, `Graph.link_node`, `Graph.add_value` and `Graph.update_node` on the `graph` instance inside `with Graph(client / "graph") as graph:`. Use a separate read-only connection for inspection, not for authoring.
6. **CONTEXT.md**: who they are, the money question as far as known, the decision this work should inform, consent rules for recordings.
7. **First questions**: `guidelines/first-visit.md` — walk through the core order/delivery path and where it hurts. Use `guidelines/questions.md` for the format (with follow-ups).
8. **Quick check with the user**: confirm the company identity and the first nodes in one short message (without an answer they stay `proposed` until reviewed). Apply only actual approvals through `Graph.update_node(node.id, {"review": "approved"})`; approval does not independently confirm a number. Render the work view (`offdesk render CLIENT --mode work` or `uv run python tools/render.py CLIENT --mode work`), write the first `log.md` entry ("start"), and commit if inside a Git repo.
9. **Close the start without being asked**, in one concise message: point to the offline interactive map (`CLIENT/view/index.html`, zero server; optionally mention `offdesk live CLIENT` if they want the live voice/UI screen), list the top 5 discovery questions and the question file path, and suggest the next step (either continue interviewing right here in the terminal, or run `fde after-visit` with transcripts/notes/exports).

Keep it light: this step should cost little context. Do not analyse raw data here.
