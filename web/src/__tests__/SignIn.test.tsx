import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { SignIn } from "../components/SignIn";

describe("SignIn", () => {
  it("offers Continue with Google and keeps the consent link", () => {
    render(<SignIn google search="?next=%2Foauth%2Fconsent%3Frequest_id%3Dreq-1" error={null} onLogin={vi.fn()} />);
    expect(screen.getByRole("link", { name: "Continue with Google" })).toHaveAttribute(
      "href",
      "/api/v1/auth/google/start?next=%2Foauth%2Fconsent%3Frequest_id%3Dreq-1",
    );
  });

  it("hides Google when it is off and still signs in with a password", () => {
    const onLogin = vi.fn();
    render(<SignIn google={false} search="" error={null} onLogin={onLogin} />);
    expect(screen.queryByRole("link", { name: "Continue with Google" })).toBeNull();
    fireEvent.change(screen.getByPlaceholderText("Email"), { target: { value: "a@example.com" } });
    fireEvent.change(screen.getByPlaceholderText("Password"), { target: { value: "pw" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(onLogin).toHaveBeenCalledWith("a@example.com", "pw");
  });

  it("explains a failed Google sign-in in plain language", () => {
    render(<SignIn google search="?login_error=google_no_account" error={null} onLogin={vi.fn()} />);
    expect(screen.getByRole("alert")).toHaveTextContent("No Macy account uses this Google email");
  });
});
