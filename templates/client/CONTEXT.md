# Context

## Who they are
What the company sells, to whom, through which channels; size; legal form and registry number.

## The money question
Where could they earn more or spend less? One or two sentences, in the client's words where possible.

## Decision this work informs
What will the client decide based on our picture (e.g. which problem to fix first)?

## People we talk to
Name and role only. No surnames, emails or phone numbers in this repository.

## Consent
Who agreed to recordings and when. Recordings without consent are not made.

## Where raw data lives (outside git)
Exports, database copies, files with personal data: location and who can access them. Never commit them.

## Graph and optional artifacts

The canonical model is the native Relate directory `graph/`. Initialize it through `tools.ontology.graph.Graph` when recording the first real source; don't create empty codec files or a `model/` tree. Use generated UUIDs for references, never file paths.

The `evidence/` directories are optional places for sanitized supporting artifacts. Source nodes contain the full evidence body, kind, date, provenance, and interview consent. An artifact file isn't a citation until its evidence is recorded in a source node.

Close the graph writer before committing the complete `graph/` directory. Only transient graph lock/lease files are ignored; never ignore WAL or other persistence files. Readers use short-lived read-only connections to an existing store.
