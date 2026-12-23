import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { Join, type JoinProps } from "../pages/Join";

const base: JoinProps = {
  invite: { workspace_name: "Acme", email: "ana@example.com", role: "editor" },
  error: null,
  google: true,
  token: "macy_inv_abc",
  signedInEmail: null,
  onAccept: vi.fn(),
};

describe("Join page", () => {
  it("tells a new person how long the password is", () => {
    const { rerender } = render(<Join {...base} />);
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(/Choose a password with 12 to 256 characters/);
    rerender(<Join {...base} error="Not accepted" />);
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(/^Not accepted New to Macy/);
  });

  it("asks a signed-out invitee for a password and offers Google", () => {
    const onAccept = vi.fn();
    render(<Join {...base} onAccept={onAccept} />);
    expect(screen.getByRole("heading", { name: "Join Acme" })).toBeInTheDocument();
    expect(screen.getByText(/ana@example.com/)).toBeInTheDocument();
    expect(screen.getByText(/Editor/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continue with Google" })).toHaveAttribute(
      "href",
      "/api/v1/auth/google/start?invite=macy_inv_abc",
    );
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "JoinPass!2026" } });
    fireEvent.click(screen.getByRole("button", { name: "Join workspace" }));
    expect(onAccept).toHaveBeenCalledWith("JoinPass!2026");
  });

  it("joins at once when signed in as the invited email", () => {
    const onAccept = vi.fn();
    render(<Join {...base} signedInEmail="ana@example.com" onAccept={onAccept} />);
    expect(screen.queryByLabelText("Password")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Join workspace" }));
    expect(onAccept).toHaveBeenCalledWith(undefined);
  });

  it("shows a plain message for a used or unknown link", () => {
    render(<Join {...base} invite={null} error="This invitation has already been accepted" />);
    expect(screen.getByRole("alert")).toHaveTextContent("already been accepted");
    expect(screen.queryByRole("button", { name: "Join workspace" })).toBeNull();
  });
});
