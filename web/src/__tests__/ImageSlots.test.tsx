import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import type { ImageSlot } from "../components/ImageSlots";
import { DraftStudio, type StudioDraft } from "../pages/DraftStudio";

const URL_OK = "https://cdn.example.com/h.webp";
const SLOTS: ImageSlot[] = [
  { id: "hero", purpose: "hero", prompt: "Storefront at dawn", alt_text: "A shop front", aspect_ratio: "16:9" },
  { id: "chart", purpose: "inline", prompt: "Sales chart", alt_text: "Bars rise", aspect_ratio: "4:3" },
  { id: "share", purpose: "social", prompt: "Square card", alt_text: "Share card", aspect_ratio: "1:1" },
];
const BODY = "# Guide\n\nIntro line.\n\n<!-- macy:image chart -->\n\nAfter line.";

function draft(status = "pass", slots: ImageSlot[] = SLOTS): StudioDraft {
  return {
    draft: {
      id: "d-1",
      revision: 0,
      status,
      title: "Guide",
      meta_description: "",
      slug: "guide",
      body_md: BODY,
      image_slots: slots,
    },
    claims: [],
    checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
    publication: null,
    has_publisher: true,
  };
}

function renderStudio(data: StudioDraft, readOnlyReason?: string) {
  const onSlotSave = vi.fn().mockResolvedValue(true);
  render(
    <DraftStudio
      data={data}
      error={null}
      onSave={vi.fn()}
      onCheck={vi.fn()}
      onApprove={vi.fn()}
      onPublish={vi.fn()}
      onSlotSave={onSlotSave}
      readOnlyReason={readOnlyReason}
    />,
  );
  return onSlotSave;
}

const slot = (id: string) => screen.getByRole("region", { name: `Image slot: ${id}` });

afterEach(() => vi.unstubAllGlobals());

describe("image slots in Draft Studio", () => {
  it("draws the hero at the top and an inline slot at its marker", () => {
    renderStudio(draft());
    const heading = screen.getByRole("heading", { level: 1, name: "Guide" });
    const intro = screen.getByText("Intro line.");
    const after = screen.getByText("After line.");
    expect(heading.compareDocumentPosition(slot("hero")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(slot("hero").compareDocumentPosition(intro) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(intro.compareDocumentPosition(slot("chart")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(slot("chart").compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(slot("chart")).getByText("Aspect ratio 4:3")).toBeInTheDocument();
    expect(within(slot("chart")).getByText("Sales chart")).toBeInTheDocument();
    expect(within(slot("chart")).getByText("Bars rise")).toBeInTheDocument();
  });

  it("lists social slots, and counts every slot, in the Images tab", () => {
    renderStudio(draft());
    expect(screen.queryByRole("region", { name: "Image slot: share" })).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    expect(screen.getByText("3 image slots")).toBeInTheDocument();
    expect(slot("share")).toBeInTheDocument();
  });

  it("uses the singular for one slot", () => {
    renderStudio(draft("pass", [SLOTS[2]]));
    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    expect(screen.getByText("1 image slot")).toBeInTheDocument();
  });

  it("has no Images tab when the draft has no slots", () => {
    renderStudio(draft("pass", []));
    expect(screen.queryByRole("tab", { name: "Images" })).toBeNull();
  });

  it("copies the prompt", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    renderStudio(draft());
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Copy prompt" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Storefront at dawn"));
    expect(await within(slot("hero")).findByText("Prompt copied")).toBeInTheDocument();
  });

  it("saves an https asset URL and refuses other addresses", async () => {
    const onSlotSave = renderStudio(draft());
    const hero = slot("hero");
    expect(within(hero).getByText("Asset pending")).toBeInTheDocument();
    const input = within(hero).getByLabelText("Asset delivered (https address)");
    fireEvent.change(input, { target: { value: "http://cdn.example.com/h.webp" } });
    fireEvent.click(within(hero).getByRole("button", { name: "Save asset" }));
    expect(within(hero).getByRole("alert")).toHaveTextContent("Use an https address.");
    expect(onSlotSave).not.toHaveBeenCalled();
    fireEvent.change(input, { target: { value: URL_OK } });
    fireEvent.click(within(hero).getByRole("button", { name: "Save asset" }));
    expect(onSlotSave).toHaveBeenCalledWith("hero", { asset_url: URL_OK });
  });

  it("shows a delivered asset", () => {
    renderStudio(draft("pass", [{ ...SLOTS[0], asset_url: URL_OK }]));
    const hero = slot("hero");
    expect(within(hero).getByText("Asset delivered")).toBeInTheDocument();
    expect(within(hero).getByRole("link", { name: URL_OK })).toHaveAttribute("href", URL_OK);
  });

  it("saves only the changed alt text or prompt", () => {
    const onSlotSave = renderStudio(draft());
    const hero = slot("hero");
    fireEvent.click(within(hero).getByRole("button", { name: "Edit alt text and prompt" }));
    fireEvent.change(within(hero).getByRole("textbox", { name: "Alt text" }), { target: { value: "New alt" } });
    fireEvent.click(within(hero).getByRole("button", { name: "Save text" }));
    expect(onSlotSave).toHaveBeenCalledWith("hero", { alt_text: "New alt" });
  });

  it("keeps Copy prompt for a viewer and says why the rest is off", () => {
    const onSlotSave = renderStudio(draft(), "Your role can read, not change.");
    const hero = slot("hero");
    expect(within(hero).getByRole("button", { name: "Copy prompt" })).toBeEnabled();
    const input = within(hero).getByLabelText("Asset delivered (https address)");
    expect(input).toBeDisabled();
    const reason = within(hero).getByText("Your role can read, not change.");
    expect(input.getAttribute("aria-describedby")).toContain(reason.id);
    expect(within(hero).getByRole("button", { name: "Save asset" })).toBeDisabled();
    expect(within(hero).getByRole("button", { name: "Edit alt text and prompt" })).toBeDisabled();
    expect(onSlotSave).not.toHaveBeenCalled();
  });

  it("allows an asset but not a text edit on an approved draft", () => {
    renderStudio(draft("approved"));
    const hero = slot("hero");
    expect(within(hero).getByLabelText("Asset delivered (https address)")).toBeEnabled();
    const edit = within(hero).getByRole("button", { name: "Edit alt text and prompt" });
    expect(edit).toBeDisabled();
    const reason = within(hero).getByText("Alt text and prompt cannot be changed after approval.");
    expect(edit.getAttribute("aria-describedby")).toContain(reason.id);
  });

  it("locks everything once published", () => {
    renderStudio(draft("published"));
    const hero = slot("hero");
    const input = within(hero).getByLabelText("Asset delivered (https address)");
    expect(input).toBeDisabled();
    const reason = within(hero).getByText("Images cannot be changed in this status.");
    expect(input.getAttribute("aria-describedby")).toContain(reason.id);
  });

  it("draws a marker with extra spaces once, in place", () => {
    const data = draft();
    data.draft.body_md = "# Guide\n\nIntro line.\n\n<!--   macy:image   chart  -->\n\nAfter line.";
    renderStudio(data);
    expect(screen.getAllByRole("region", { name: "Image slot: chart" })).toHaveLength(1);
    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    expect(screen.getAllByRole("region", { name: "Image slot: chart" })).toHaveLength(1);
  });

  it("lists an inline slot without a marker in the Images tab as not found in the text", () => {
    for (const body of ["# Guide\n\nIntro line.", "# Guide\n\n```\n<!-- macy:image chart -->\n```\n\nAfter."]) {
      const data = draft("pass", [SLOTS[1]]);
      data.draft.body_md = body;
      const { unmount } = render(
        <DraftStudio data={data} error={null} onSave={vi.fn()} onCheck={vi.fn()} onApprove={vi.fn()} onPublish={vi.fn()} onSlotSave={vi.fn()} />,
      );
      fireEvent.click(screen.getByRole("tab", { name: "Images" }));
      expect(slot("chart")).toBeInTheDocument();
      expect(screen.getByText("Not found in the text")).toBeInTheDocument();
      unmount();
    }
  });

  it("does not let a slot with an unsafe id reach the route", () => {
    const onSlotSave = renderStudio(draft("pass", [{ ...SLOTS[0], id: "../x" }]));
    const hero = screen.getByRole("region", { name: "Image slot: ../x" });
    expect(within(hero).getByLabelText("Asset delivered (https address)")).toBeDisabled();
    expect(within(hero).getByText("This slot has an invalid ID, so it cannot be changed here.")).toBeInTheDocument();
    expect(onSlotSave).not.toHaveBeenCalled();
  });

  it("says so when the prompt cannot be copied", async () => {
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
    renderStudio(draft());
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Copy prompt" }));
    expect(await within(slot("hero")).findByText(/Could not copy/)).toBeInTheDocument();
  });
});
