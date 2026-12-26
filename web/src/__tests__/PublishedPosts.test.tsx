import { DraftStudio } from "../pages/DraftStudio";
import i18n from "../i18n";
import { studioDraft } from "../test/appStub";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { PublishedPosts } from "../pages/settings/PublishedPosts";

const items = [
  { id: "p-1", url: "https://blog.example.com/a", title: "Post A", published_at: "2026-11-02T00:00:00Z" },
  { id: "p-2", url: "https://blog.example.com/b", title: "Post B", published_at: null },
];

describe("Published posts (M18-06 S13)", () => {
  it("lists published posts with links", () => {
    render(<PublishedPosts items={items} lastImport={null} onImport={vi.fn()} />);
    const list = within(screen.getByRole("list", { name: "Published posts" }));
    expect(list.getAllByRole("listitem")).toHaveLength(2);
    expect(list.getByRole("link", { name: "Post A" })).toHaveAttribute("href", "https://blog.example.com/a");
  });

  it("imports a sitemap with or without page titles", () => {
    const onImport = vi.fn();
    render(<PublishedPosts items={[]} lastImport={null} onImport={onImport} />);
    expect(screen.getByText("No published posts yet.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Sitemap address"), {
      target: { value: "https://blog.example.com/sitemap.xml" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "Read each page title (slower)" }));
    fireEvent.click(screen.getByRole("button", { name: "Import sitemap" }));
    expect(onImport).toHaveBeenCalledWith("https://blog.example.com/sitemap.xml", true);
  });

  it("shows the import result", () => {
    render(<PublishedPosts items={items} lastImport={{ total: 3, inserted: 1, updated: 1, skipped: 1 }} onImport={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "3 posts read: 1 new, 1 updated, 1 kept as already published by Macy.",
    );
  });
});

describe("The publish destination has a label, not the internal name (#331)", () => {
  it.each([
    ["en-US", "Sent as draft to Markdown file on"],
    ["pt-BR", "Enviado como rascunho para Arquivo Markdown em"],
  ])("%s", async (lang, text) => {
    await i18n.changeLanguage(lang);
    const publications = [{ mode: "draft", status: "published", destination: "markdown_export", published_at: "2026-12-20T10:00:00Z", url: null }];
    render(
      <DraftStudio
        data={studioDraft("published", { publications })}
        error={null}
        onSave={vi.fn()}
        onCheck={vi.fn()}
        onApprove={vi.fn()}
        onPublish={vi.fn()}
      />,
    );
    expect(screen.getByText((content) => content.startsWith(text))).toBeInTheDocument();
    await i18n.changeLanguage("en-US");
  });
});
