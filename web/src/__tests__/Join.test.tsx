import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import i18n from "../i18n";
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

describe("Refused password on the invite page", () => {
  const RULE = "This password was not accepted. It must have 12 to 256 characters, and not only spaces.";
  const DENIED = "You do not have permission to perform this action.";
  const UNCONFIRMED = "We could not confirm this password. Check it, or sign in first and open the link again.";

  afterEach(async () => {
    await i18n.changeLanguage("en-US");
    vi.unstubAllGlobals();
    window.history.replaceState(null, "", "/");
  });

  async function join(status: number, code: string, user_message: string) {
    const answer = (http: number, body: unknown) => new Response(JSON.stringify(body), { status: http });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => {
        if (path === "/api/v1/auth/invite") return answer(200, base.invite);
        if (path === "/api/v1/auth/invite/accept") return answer(status, { code, user_message });
        if (path === "/api/v1/auth/me") return answer(401, { code: "UNAUTHENTICATED" });
        return answer(200, {});
      }),
    );
    window.history.replaceState(null, "", "/?invite=macy_inv_abc");
    render(<App />);
    const password = await screen.findByLabelText(/^(Password|Senha)$/);
    const submit = screen.getByRole("button", { name: /^(Join workspace|Entrar no espaço de trabalho)$/ });
    fireEvent.change(password, { target: { value: "elevenchars" } });
    submit.focus();
    fireEvent.click(submit);
    return { password, submit };
  }

  it.each([
    ["PASSWORD_LENGTH", 400, RULE],
    ["PERMISSION_DENIED", 403, UNCONFIRMED],
  ])("marks the field and moves the focus to it each time after %s", async (code, status, message) => {
    const { password, submit } = await join(status, code, DENIED);
    for (let attempt = 0; attempt < 2; attempt++) {
      expect(await screen.findByRole("alert")).toHaveTextContent(message);
      expect(password).toHaveAttribute("aria-invalid", "true");
      expect(password).toHaveFocus();
      submit.focus();
      fireEvent.click(submit);
      expect(screen.queryByRole("alert")).toBeNull();
      expect(password).not.toHaveAttribute("aria-invalid", "true");
    }
    await screen.findByRole("alert");
  });

  it("explains a password that is not confirmed in Portuguese", async () => {
    await i18n.changeLanguage("pt-BR");
    await join(403, "PERMISSION_DENIED", DENIED);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível confirmar esta senha. Confira a senha, ou entre primeiro e abra o link de novo.",
    );
  });

  it("clears the refusal when the person types", async () => {
    const { password } = await join(400, "PASSWORD_LENGTH", DENIED);
    await screen.findByRole("alert");
    fireEvent.change(password, { target: { value: "twelve-chars" } });
    expect(screen.queryByRole("alert")).toBeNull();
    expect(password).not.toHaveAttribute("aria-invalid", "true");
    expect(password).toHaveValue("twelve-chars");
  });

  it("does not blame the password for another error", async () => {
    const { password, submit } = await join(400, "INVALID_REQUEST", "This invitation has expired");
    expect(await screen.findByRole("alert")).toHaveTextContent("This invitation has expired");
    expect(password).not.toHaveAttribute("aria-invalid", "true");
    expect(submit).toHaveFocus();
    fireEvent.change(password, { target: { value: "twelve-chars" } });
    expect(screen.getByRole("alert")).toHaveTextContent("This invitation has expired");
  });
});
