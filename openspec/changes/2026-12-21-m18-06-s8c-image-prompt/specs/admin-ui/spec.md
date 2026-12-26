## MODIFIED Requirements

### Requirement: Draft Studio shows image slots in place
`web/` SHALL show each image slot at its anchor (top for `hero`, its marker for `inline` and `diagram`, the **Images** tab for `social`) with purpose, prompt, alt text and aspect ratio, a **Copy prompt** button, **Send to AI** for the prompt, and **Asset delivered** with an `https` URL field for editors (`M18-06`, `ADR-048`).

#### Scenario: Editor delivers an asset
- **WHEN** an editor copies a `hero` prompt and later enters `https://cdn.example.com/hero.webp` under **Asset delivered**
- **THEN** the slot shows the delivered address as a link, the draft status stays as it was, and Gate 2 state is unchanged
- **Slice:** S2
- **Tests:** `web/src/__tests__/ImageSlots.test.tsx`, `tests/test_m18_06_image_api.py::test_asset_url_keeps_gate_state`

#### Scenario: Viewer cannot change an image slot
- **WHEN** a `viewer` calls `PUT /drafts/{id}/image-slots/{slot}` or `macy_set_image_asset`
- **THEN** both fail with `PERMISSION_DENIED`, and the slot and the draft are unchanged
- **Slice:** S2
- **Tests:** `tests/test_m18_06_image_api.py::test_viewer_cannot_change_image_slot`

#### Scenario: Send to AI for the prompt
- **WHEN** an editor clicks **Send to AI** on a slot, previews the `image_prompt` action, and accepts a pasted, integrated or local answer, or accepts an open-chat slot proposal in the inbox
- **THEN** Studio shows a diff of the slot prompt only and saves it through `PUT /drafts/{id}/image-slots/{slot}` with `ai_action` and the hash of the prompt the AI read; for a `viewer` or a status that locks text the button is disabled and the reason shows as text
- **Slice:** S2
- **Tests:** `web/src/__tests__/ImageSlots.test.tsx`, `web/src/__tests__/ProposalsInbox.test.tsx`, `tests/test_m18_06_image_prompt.py::test_mcp_image_prompt_round_trip`, `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_image_prompt`
