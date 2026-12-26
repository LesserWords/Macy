import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { OnboardingWizard } from "../pages/OnboardingWizard";

const capabilities = [
  { slug: "core-compliance", always_enabled: true, default_enabled: true },
  { slug: "seo-audit", always_enabled: false, default_enabled: true },
  { slug: "team-collab", always_enabled: false, default_enabled: false },
];
const presets = [
  { name: "pocket_free", label: "Pocket Free (Zero-Key)", description: "Zero-key stack.", ports: {} },
  { name: "local_ollama", label: "Local Ollama + Free Stack", description: "Local model.", ports: {} },
  { name: "pro_cloud", label: "Pro Cloud", description: "Cloud APIs.", ports: {} },
];

describe("Onboarding Wizard", () => {
  it.each([
    ["en-US", "Password", /Use 12 to 256 characters/, /It must have 12 to 256 characters/],
    ["pt-BR", "Senha", /Use de 12 a 256 caracteres/, /Ela deve ter de 12 a 256 caracteres/],
  ])("keeps step 1 open and explains a short password in %s", async (locale, field, rule, refusal) => {
    await i18n.changeLanguage(locale);
    try {
      render(<OnboardingWizard capabilities={capabilities} presets={presets} busy={false} error={null} onFinish={vi.fn()} />);
      const password = screen.getByLabelText(field);
      expect(password).toHaveAccessibleDescription(rule);
      for (const refused of ["elevenchars", " ".repeat(12), "a".repeat(257)]) {
        fireEvent.change(password, { target: { value: refused } });
        fireEvent.submit(password.closest("form")!);
        expect(screen.getByRole("alert")).toHaveTextContent(refusal);
        expect(password).toHaveFocus();
        expect(password).toHaveAccessibleDescription(refusal);
      }
      fireEvent.change(password, { target: { value: "twelve-chars" } });
      expect(screen.queryByRole("alert")).toBeNull();
      fireEvent.submit(password.closest("form")!);
      expect(screen.queryByLabelText(field)).toBeNull();
    } finally {
      await i18n.changeLanguage("en-US");
    }
  });

  it.each([
    [6, true],
    [11, true],
    [12, false],
    [256, false],
  ])("counts %i emoji as that many characters", (count, refused) => {
    render(<OnboardingWizard capabilities={capabilities} presets={presets} busy={false} error={null} onFinish={vi.fn()} />);
    const password = screen.getByLabelText("Password");
    fireEvent.change(password, { target: { value: "\u{1F600}".repeat(count) } });
    fireEvent.submit(password.closest("form")!);
    expect(screen.queryByRole("alert") !== null).toBe(refused);
    expect(screen.queryByLabelText("Password") !== null).toBe(refused);
  });

  it("walks Account, Features and apps, and Website in three steps", () => {
    const onFinish = vi.fn();
    render(<OnboardingWizard capabilities={capabilities} presets={presets} busy={false} error={null} onFinish={onFinish} />);

    expect(screen.getByText("Step 1 of 3")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "owner@acme.example" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "WizardPass!2026" } });
    fireEvent.change(screen.getByLabelText("Workspace name"), { target: { value: "Acme Optics" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(screen.getByText("Step 2 of 3")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Content Compliance & JSON-LD" })).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: "Team collaboration & roles" }));
    fireEvent.change(screen.getByLabelText("Quick setup"), { target: { value: "pro_cloud" } });
    fireEvent.change(screen.getByLabelText("AI API key (optional)"), { target: { value: "sk-or-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(screen.getByText("Step 3 of 3")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Your website (optional)"), { target: { value: "https://acme.example" } });
    fireEvent.click(screen.getByRole("button", { name: "Finish setup" }));
    expect(onFinish).toHaveBeenCalledWith({
      email: "owner@acme.example",
      password: "WizardPass!2026",
      workspace_name: "Acme Optics",
      workspace_slug: "acme-optics",
      enabled_capabilities: ["core-compliance", "seo-audit", "team-collab"],
      preset_name: "pro_cloud",
      llm_base_url: "",
      free_local: false,
      api_key: "sk-or-1",
      site_url: "https://acme.example",
    });
  });

  it("explains free_local under the local AI address (#151)", () => {
    render(<OnboardingWizard capabilities={capabilities} presets={presets} busy={false} error={null} onFinish={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "owner@acme.example" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "WizardPass!2026" } });
    fireEvent.change(screen.getByLabelText("Workspace name"), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.queryByLabelText("Local AI address")).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Quick setup"), { target: { value: "local_ollama" } });
    const address = screen.getByLabelText("Local AI address");
    const hint = document.getElementById(address.getAttribute("aria-describedby") ?? "");
    expect(hint).toHaveTextContent("host.docker.internal");
    expect(hint).toHaveTextContent("Free on a private (LAN) address");
  });

  it("offers free_local only for a non-loopback local AI address (#170)", () => {
    const onFinish = vi.fn();
    render(<OnboardingWizard capabilities={capabilities} presets={presets} busy={false} error={null} onFinish={onFinish} />);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "owner@acme.example" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "WizardPass!2026" } });
    fireEvent.change(screen.getByLabelText("Workspace name"), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.change(screen.getByLabelText("Quick setup"), { target: { value: "local_ollama" } });

    const free = /Free on a private \(LAN\) address/;
    // An empty address falls back to the server's OLLAMA_BASE_URL, which can be a Docker host.
    expect(screen.getByRole("checkbox", { name: free })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Local AI address"), { target: { value: "http://localhost:11434/v1" } });
    expect(screen.queryByRole("checkbox", { name: free })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Local AI address"), { target: { value: "http://host.docker.internal:11434/v1" } });
    fireEvent.click(screen.getByRole("checkbox", { name: free }));

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Finish setup" }));
    expect(onFinish).toHaveBeenCalledWith(
      expect.objectContaining({ llm_base_url: "http://host.docker.internal:11434/v1", free_local: true }),
    );
  });

  it("goes back without losing answers", () => {
    render(<OnboardingWizard capabilities={capabilities} presets={presets} busy={false} error={null} onFinish={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "owner@acme.example" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "WizardPass!2026" } });
    fireEvent.change(screen.getByLabelText("Workspace name"), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByLabelText("Email")).toHaveValue("owner@acme.example");
  });
});
