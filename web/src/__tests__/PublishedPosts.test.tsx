import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { PublishedPosts } from "../pages/settings/PublishedPosts";

const items = [
  { id: "p-1", url: "https://kerootica.com.br/a", title: "Post A", published_at: "2026-11-02T00:00:00Z" },
  { id: "p-2", url: "https://kerootica.com.br/b", title: "Post B", published_at: null },
];

describe("Published posts (M18-06 S13)", () => {
  it("lists published posts with links", () => {
    render(<PublishedPosts items={items} lastImport={null} onImport={vi.fn()} />);
    const list = within(screen.getByRole("list", { name: "Published posts" }));
    expect(list.getAllByRole("listitem")).toHaveLength(2);
    expect(list.getByRole("link", { name: "Post A" })).toHaveAttribute("href", "https://kerootica.com.br/a");
  });

  it("imports a sitemap with or without page titles", () => {
    const onImport = vi.fn();
    render(<PublishedPosts items={[]} lastImport={null} onImport={onImport} />);
    expect(screen.getByText("No published posts yet.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Sitemap address"), {
      target: { value: "https://kerootica.com.br/sitemap.xml" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "Read each page title (slower)" }));
    fireEvent.click(screen.getByRole("button", { name: "Import sitemap" }));
    expect(onImport).toHaveBeenCalledWith("https://kerootica.com.br/sitemap.xml", true);
  });

  it("shows the import result", () => {
    render(<PublishedPosts items={items} lastImport={{ total: 2, inserted: 1, updated: 1 }} onImport={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("2 posts read: 1 new, 1 updated.");
  });
});
