import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { Webhooks, type WebhooksProps } from "../pages/settings/Webhooks";

const base: WebhooksProps = {
  subscriptions: [{ id: "s-1", url: "https://hooks.example.com/a", event_types: ["topic.decided"], enabled: true }],
  deliveries: [
    {
      subscription_id: "s-1",
      event_id: "e-1",
      event_type: "topic.decided",
      subscription_url: "https://hooks.example.com/a",
      status: "dead",
      attempts: 8,
      last_http_status: 500,
      last_error: "Server error",
    },
  ],
  newSecret: null,
  onCreate: vi.fn(),
  onDelete: vi.fn(),
  onResend: vi.fn(),
  onDismissSecret: vi.fn(),
};

describe("Webhooks", () => {
  it("adds a webhook with the chosen events", () => {
    const onCreate = vi.fn();
    render(<Webhooks {...base} onCreate={onCreate} />);
    fireEvent.change(screen.getByLabelText("Address that receives events"), {
      target: { value: "https://hooks.example.com/new" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "A run finished" }));
    fireEvent.click(screen.getByRole("button", { name: "Add webhook" }));
    expect(onCreate).toHaveBeenCalledWith("https://hooks.example.com/new", [
      "topics.awaiting_approval",
      "topic.decided",
    ]);
  });

  it("shows the signing secret once", () => {
    const onDismissSecret = vi.fn();
    render(<Webhooks {...base} newSecret="whsec_abc" onDismissSecret={onDismissSecret} />);
    expect(screen.getByRole("alert")).toHaveTextContent("whsec_abc");
    fireEvent.click(screen.getByRole("button", { name: "I saved it" }));
    expect(onDismissSecret).toHaveBeenCalled();
  });

  it("deletes a webhook and resends a delivery", () => {
    const onDelete = vi.fn();
    const onResend = vi.fn();
    render(<Webhooks {...base} onDelete={onDelete} onResend={onResend} />);
    fireEvent.click(screen.getByRole("button", { name: "Delete https://hooks.example.com/a" }));
    expect(onDelete).toHaveBeenCalledWith("s-1");
    const log = within(screen.getByRole("table", { name: "Delivery log" }));
    expect(log.getByText("Gave up")).toBeInTheDocument();
    expect(log.getByText("Server error")).toBeInTheDocument();
    fireEvent.click(log.getByRole("button", { name: "Resend" }));
    expect(onResend).toHaveBeenCalledWith("s-1", "e-1");
  });
});
