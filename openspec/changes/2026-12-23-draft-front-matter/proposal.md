# Proposal

**Plan Item:** none — import validation
**Features:** `F03`, `F13`
**ADRs:** `ADR-025`, `ADR-032`, `ADR-034`

## Why

The front matter of an imported draft and an imported brand profile hold a few plain values. Macy states which values it accepts, and answers with one clear error for the rest.

## What Changes

- Front matter has at most 100,000 characters, 10 levels of lists and maps, and no YAML anchors, aliases or tags.
- A draft has at most 200,000 characters, with its front matter, on each surface (API, CLI, MCP, files).
- A number has fewer than 1,000 characters.
- `title`, `slug` and `meta_description` are plain values of at most 300, 300 and 500 characters.
- Front matter with a syntax error gives a validation error with the line number (`400` in the API).
- An error in `faq` or `claims` names the first wrong field.
- `title: yes` and `title: no` are refused, because YAML reads them as true and false. `title: 0` gives the title "0".
- `source_urls` has at most 200 entries. Entries that are not text are left out.
- A title from the first heading is cut at 300 characters.
- Only YAML front matter is read. JSON, TOML and other text stay in the body.
- Macy ignores a byte-order mark at the start of the text.
- The import of a brand profile as YAML text uses the same loader. The role is checked first. Its errors name the rule or the field.

## Out of Scope

- The length of values that Macy writes. A draft with a longer title, description or front matter must be made shorter before its export can be imported again.
- Brand and pack files on the server, which the operator writes.

## Capabilities

### Modified Capabilities
- `writing`: rules for the front matter of imported drafts.
- `brand`: rules for the import of a brand profile.
