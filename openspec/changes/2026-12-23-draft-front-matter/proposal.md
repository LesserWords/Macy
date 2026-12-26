# Proposal

**Plan Item:** none — import validation
**Features:** `F03`, `F13`
**ADRs:** `ADR-025`, `ADR-032`, `ADR-034`

## Why

The front matter of an imported draft and an imported brand profile hold a few plain values. Macy states which values it accepts, and answers with one clear error for the rest.

## What Changes

- Front matter has at most 100,000 characters, 10 levels of lists and maps, and no YAML anchors, aliases or tags.
- A draft has at most 200,000 characters, with its front matter, on each surface (API, CLI, MCP, files).
- A number has fewer than 1,000 characters. A key occurs once in a map.
- A NUL character or half of a character pair is refused, because the database cannot hold it. `schema_version` of a brand profile fits its database column.
- The API checks the role before the length, and answers `400` without the text.
- `title`, `slug` and `meta_description` are plain values of at most 300, 300 and 500 characters.
- Front matter with a syntax error gives a validation error with the line number (`400` in the API).
- The kind of a claim is `fact`, `analysis` or `recommendation`. An empty kind is `analysis`, and spaces and capital letters do not matter. The claims of a Send to AI answer are not checked, because Macy does not keep them.
- A source address that a caller gives (an import, an adaptation or `macy_ingest_research_documents`) has at most 2,500 bytes, because the database index has a limit. Documents that Macy collects have no such limit.
- An error in `faq` or `claims` names the first wrong field.
- `title: yes` and `title: no` are refused, because YAML reads them as true and false. `title: 0` gives the title "0".
- `source_urls` has at most 200 entries. Entries that are not text are left out.
- A title from the first heading is cut at 300 characters.
- Only YAML front matter is read. A draft that starts with JSON or TOML lines is refused.
- Front matter with an empty line between its lines is refused, because the closing rule can be missing and body text would be lost.
- Keyword and claim checks handle each character apart, so a long run of accents does not make them slow.
- Text between the first two `---` lines that is not a YAML map is refused, so that notes are not published. An empty block is left out.
- A draft whose first line starts with `---` and that has no complete block is refused. This includes a draft that opens with one horizontal rule, because Macy cannot tell it from a block without an end.
- CRLF and CR line ends become LF.
- A PDF is read once, and is refused before the layout step if its plain text is too long.
- The language detector gets the whole text, with a space after each 60 characters of a long word and with accents joined to their letters.
- Macy ignores white space, byte-order marks, zero-width and control characters at the start of the text.
- The import of a brand profile as YAML text uses the same loader. The role is checked first. Its errors name the rule or the field.

## Out of Scope

- The length of values that Macy writes. A draft with a longer title, description or front matter must be made shorter before its export can be imported again.
- Brand and pack files on the server, which the operator writes.

## Capabilities

### Modified Capabilities
- `writing`: rules for the front matter of imported drafts.
- `brand`: rules for the import of a brand profile.
