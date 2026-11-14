import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AiSettings, sessionProviderProfile } from "./AiSettings";
import { api } from "./api";
import type { CodexDeviceAuthPoll, LlmParameterCapabilities, LlmProviderOptions, LlmProviderProfile, Session } from "./types";

const now = "2026-11-14T12:00:00Z";
const session: Session = { id: "s1", campaign_id: "c1", title: "Copper gate", starts_at: null, ended_at: null, created_at: now, updated_at: now, ai_provider: null };
const profile: LlmProviderProfile = { id: "codex-profile", label: "Codex session", vendor: "openai", transport: "codex", base_url: "https://chatgpt.com/backend-api/codex", model_id: "gpt-6.1-sol", generation_params: { reasoning_effort: "medium" }, key_source: { type: "none", ref: null }, conformance_level: "level_2_json_validated", capabilities: {}, last_probe_result: null, probed_at: now, created_at: now, updated_at: now };
const pinned: Session = { ...session, ai_provider: { provider_profile_id: profile.id, label: profile.label, vendor: profile.vendor, transport: "codex", base_url: profile.base_url, model_id: profile.model_id, key_source: profile.key_source, conformance_level: profile.conformance_level, capabilities: {}, bound_at: now } };
const options: LlmProviderOptions = { default_model_id: "gpt-6.1-sol", choices: [
  { id: "openai_api", label: "OpenAI API", transport: "openai_responses", vendor: "openai", base_url: "https://api.openai.com/v1", key_source: { type: "env", ref: "OPENAI_API_KEY" }, available: true, status: "available", message: "OPENAI_API_KEY е наличен на сървъра.", default_model_id: "gpt-6.1-sol", models: ["gpt-6.1-sol", "other-api-model"] },
  { id: "codex", label: "Codex", transport: "codex", vendor: "openai", base_url: profile.base_url, key_source: { type: "none", ref: null }, available: true, status: "available", message: "Входът в Codex е наличен.", default_model_id: "gpt-6.1-sol", models: ["gpt-6.1-sol", "other-codex-model"] },
  { id: "openai_compatible", label: "Compatible", transport: "chat_completions", vendor: "custom", base_url: "http://127.0.0.1:11434/v1", key_source: { type: "none", ref: null }, available: true, status: "configure_endpoint", message: "Избери адрес на съвместим доставчик.", default_model_id: "gpt-6.1-sol", models: [] }
] };
function modelCapabilities(modelId: string, transport: "codex" | "chat_completions" | "openai_responses"): LlmParameterCapabilities {
  return { model_id: modelId, transport, status: "verified", source: { kind: "provider_live", url: "https://provider.example/models", checked_at: now, message: "Mock advertised metadata" },
    parameters: { reasoning_effort: { type: "string", enum: ["low", "medium", "high"] }, temperature: { type: "number", minimum: 0, maximum: 2, default: 0.2 }, top_p: { type: "number", minimum: 0, maximum: 1 }, max_output_tokens: { type: "integer", minimum: 1 }, stop: { type: "array" } }, defaults: { reasoning_effort: "medium" }, warnings: [] };
}
async function finalizeChoice() {
  const button = await screen.findByRole("button", { name: "Провери и избери за тази сесия" });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
}

function mount(selectedSession: Session | null = session) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  client.setQueryData(["sessions", "c1"], [selectedSession]);
  const view = render(<QueryClientProvider client={client}><AiSettings session={selectedSession} /></QueryClientProvider>);
  return { ...view, client, rerenderSettings: (next: Session | null) => view.rerender(<QueryClientProvider client={client}><AiSettings session={next} /></QueryClientProvider>) };
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Unexpected real network request"); }));
  vi.spyOn(window, "confirm").mockReturnValue(false);
  vi.spyOn(api, "llmProviderOptions").mockResolvedValue(options);
  vi.spyOn(api, "llmProviderProfiles").mockResolvedValue({ profiles: [], updated_at: now });
  vi.spyOn(api, "llmParameters").mockImplementation(async input => modelCapabilities(input.model_id, input.transport));
  vi.spyOn(api, "createLlmProviderProfile").mockResolvedValue({ ...profile, conformance_level: "untested" });
  vi.spyOn(api, "testLlmProviderProfile").mockResolvedValue({ profile, ok: true, conformance_level: profile.conformance_level, message: "Verified", metadata: {} });
  vi.spyOn(api, "bindSessionAiProvider").mockResolvedValue(pinned);
  vi.spyOn(api, "beginCodexDeviceAuth").mockResolvedValue({ attempt_id: "attempt1", user_code: "ABCD-EFGH", verification_uri: "https://auth.openai.com/codex/device", interval: 0, expires_at: Math.floor(Date.now() / 1000) + 60 });
  vi.spyOn(api, "pollCodexDeviceAuth").mockResolvedValue({ status: "pending", interval: 10, message: "Waiting for sign in" });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("Per-session AI settings", () => {
  it("offers three access choices with Sol as the default and performs no provider call on open", async () => {
    mount();
    expect(await screen.findByRole("radio", { name: /Codex — абонаментна квота/ })).toBeChecked();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    expect(screen.getByLabelText("AI модел")).toHaveValue("gpt-6.1-sol");
    expect(api.createLlmProviderProfile).not.toHaveBeenCalled();
    expect(api.testLlmProviderProfile).not.toHaveBeenCalled();
    expect(api.bindSessionAiProvider).not.toHaveBeenCalled();
    expect(api.beginCodexDeviceAuth).not.toHaveBeenCalled();
    expect(document.querySelector('input[type="password"]')).toBeNull();
  });

  it("defaults only supported reasoning to medium and leaves sampling/output limits unset without marking a fresh draft dirty", async () => {
    mount();
    const reasoning = await screen.findByLabelText("AI параметър reasoning_effort");
    await waitFor(() => expect(reasoning).toHaveValue('"medium"'));
    expect(screen.getByLabelText("AI параметър temperature")).toHaveValue(null);
    expect(screen.getByLabelText("AI параметър top_p")).toHaveValue(null);
    expect(screen.getByLabelText("AI параметър max_output_tokens")).toHaveValue(null);
    expect(screen.queryByText(/^Unsaved changes/)).not.toBeInTheDocument();
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(false);
    expect(api.testLlmProviderProfile).not.toHaveBeenCalled();
  });

  it("probes and pins explicit parameters instead of reusing a profile with different settings", async () => {
    const selectedParams = { reasoning_effort: "medium", temperature: 1.3 };
    const changed = { ...profile, id: "custom-params", generation_params: selectedParams };
    const bound = { ...pinned, ai_provider: { ...pinned.ai_provider!, provider_profile_id: changed.id, generation_params: selectedParams } };
    vi.mocked(api.llmProviderProfiles).mockResolvedValue({ profiles: [profile], updated_at: now });
    vi.mocked(api.createLlmProviderProfile).mockResolvedValue({ ...changed, conformance_level: "untested" });
    vi.mocked(api.testLlmProviderProfile).mockResolvedValue({ profile: changed, ok: true, conformance_level: changed.conformance_level, message: "Verified", metadata: {} });
    vi.mocked(api.bindSessionAiProvider).mockResolvedValue(bound);
    const view = mount();
    await screen.findByLabelText("AI параметър temperature");
    fireEvent.click(screen.getByText(/^Параметри на модела/));
    fireEvent.change(screen.getByLabelText("AI параметър temperature"), { target: { value: "1.3" } });
    await finalizeChoice();
    await waitFor(() => expect(api.bindSessionAiProvider).toHaveBeenCalledWith("s1", "custom-params", now));
    expect(api.createLlmProviderProfile).toHaveBeenCalledWith(expect.objectContaining({ generation_params: selectedParams }));
    expect(api.testLlmProviderProfile).toHaveBeenCalledWith("custom-params");
    expect(vi.mocked(api.createLlmProviderProfile).mock.calls[0][0].generation_params).not.toHaveProperty("top_p");
    expect(vi.mocked(api.createLlmProviderProfile).mock.calls[0][0].generation_params).not.toHaveProperty("max_output_tokens");
    view.rerenderSettings(bound);
    fireEvent.click(await screen.findByText("Параметри за сесията"));
    expect(screen.getByText("1.3", { selector: "dd" })).toBeVisible();
    expect(sessionProviderProfile(bound.ai_provider!).generation_params).toEqual(selectedParams);
  });

  it("blocks binding until discovery for the changed model settles and removes incompatible settings", async () => {
    vi.mocked(api.llmParameters).mockImplementation(async input => input.model_id === "unknown-model" ? {
      ...modelCapabilities(input.model_id, input.transport), status: "unverified", source: { kind: "unavailable", url: null, checked_at: now, message: "Unknown model metadata" }, parameters: {}, defaults: {}
    } : modelCapabilities(input.model_id, input.transport));
    mount();
    await screen.findByLabelText("AI параметър temperature");
    fireEvent.change(screen.getByLabelText("AI параметър temperature"), { target: { value: "1.3" } });
    fireEvent.change(screen.getByLabelText("AI модел"), { target: { value: "unknown-model" } });
    expect(screen.getByRole("button", { name: "Провери и избери за тази сесия" })).toBeDisabled();
    await waitFor(() => expect(screen.getByRole("button", { name: "Провери и избери за тази сесия" })).toBeEnabled());
    expect(screen.queryByLabelText("AI параметър reasoning_effort")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("AI параметър temperature")).not.toBeInTheDocument();
    expect(screen.getByText(/Поддръжката на тези настройки за този модел не е потвърдена/)).toBeInTheDocument();
    expect(api.testLlmProviderProfile).not.toHaveBeenCalled();
  });

  it("can remove a rejected manual declaration and recover without changing the model", async () => {
    vi.mocked(api.llmParameters).mockImplementation(async input => {
      if (input.parameter_capabilities?.unknown_knob) throw new Error("Unsupported manual parameter");
      return { ...modelCapabilities(input.model_id, input.transport), status: "unverified", source: { kind: "unavailable", url: null, checked_at: now, message: "Unknown metadata" }, parameters: {}, defaults: {} };
    });
    mount();
    await waitFor(() => expect(screen.getByRole("button", { name: "Провери и избери за тази сесия" })).toBeEnabled());
    fireEvent.click(screen.getByText(/^Параметри на модела/));
    fireEvent.click(screen.getByText("Добави параметър по документацията на доставчика"));
    fireEvent.change(screen.getByLabelText("Ръчен AI параметър"), { target: { value: "unknown_knob" } });
    fireEvent.click(screen.getByRole("button", { name: "Добави поле" }));
    expect(await screen.findByText("Unsupported manual parameter")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Премахни ръчното поле unknown_knob" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Провери и избери за тази сесия" })).toBeEnabled());
    expect(screen.getByLabelText("AI модел")).toHaveValue("gpt-6.1-sol");
    expect(api.createLlmProviderProfile).not.toHaveBeenCalled();
  });

  it("blocks out-of-range sampling and non-string stop values before any probe or binding", async () => {
    mount();
    await screen.findByLabelText("AI параметър temperature");
    fireEvent.click(screen.getByText(/^Параметри на модела/));
    const finalize = screen.getByRole("button", { name: "Провери и избери за тази сесия" });
    fireEvent.change(screen.getByLabelText("AI параметър temperature"), { target: { value: "3" } });
    expect(finalize).toBeDisabled();
    expect(screen.getByText("Стойността е извън описаните възможности на модела.")).toBeVisible();
    fireEvent.change(screen.getByLabelText("AI параметър temperature"), { target: { value: "1.3" } });
    fireEvent.change(screen.getByLabelText("AI параметър stop"), { target: { value: "[1]" } });
    expect(finalize).toBeDisabled();
    fireEvent.change(screen.getByLabelText("AI параметър stop"), { target: { value: '["END"]' } });
    expect(finalize).toBeEnabled();
    expect(api.testLlmProviderProfile).not.toHaveBeenCalled();
    expect(api.bindSessionAiProvider).not.toHaveBeenCalled();
  });

  it("does not expose a provider-supplied non-web provenance link", async () => {
    vi.mocked(api.llmParameters).mockImplementation(async input => ({ ...modelCapabilities(input.model_id, input.transport), source: { kind: "docs_snapshot", url: "javascript:alert(1)", checked_at: now, message: "Provider metadata" } }));
    mount();
    await screen.findByLabelText("AI параметър reasoning_effort");
    fireEvent.click(screen.getByText(/^Параметри на модела/));
    expect(screen.getByText("Документация — запазена справка")).toBeVisible();
    expect(screen.queryByRole("link", { name: "Източник" })).not.toBeInTheDocument();
  });

  it("tests the selected exact profile before binding and then renders the immutable snapshot", async () => {
    const view = mount();
    await finalizeChoice();
    await waitFor(() => expect(api.bindSessionAiProvider).toHaveBeenCalledWith("s1", profile.id, now));
    expect(api.createLlmProviderProfile).toHaveBeenCalledWith(expect.objectContaining({ transport: "codex", model_id: "gpt-6.1-sol", key_source: { type: "none", ref: null } }));
    expect(vi.mocked(api.testLlmProviderProfile).mock.invocationCallOrder[0]).toBeLessThan(vi.mocked(api.bindSessionAiProvider).mock.invocationCallOrder[0]);
    view.rerenderSettings(pinned);
    expect(await screen.findByText("Закрепен избор за „Copper gate“")).toBeVisible();
    expect(screen.getByText("Codex session · gpt-6.1-sol")).toBeVisible();
    expect(screen.getAllByRole("radio").every(radio => radio.hasAttribute("disabled") || radio.closest("fieldset")?.disabled)).toBe(true);
    expect(screen.queryByRole("button", { name: "Провери и избери за тази сесия" })).not.toBeInTheDocument();
    expect(sessionProviderProfile(pinned.ai_provider!)).toMatchObject({ id: profile.id, model_id: "gpt-6.1-sol", transport: "codex" });
  });

  it("keeps unavailable Codex selected and never falls back to the paid API", async () => {
    vi.mocked(api.llmProviderOptions).mockResolvedValue({ ...options, choices: options.choices.map(choice => choice.id === "codex" ? { ...choice, available: false, status: "sign_in_required", message: "Влез в Codex, за да използваш абонамента." } : choice) });
    mount();
    expect(await screen.findByRole("radio", { name: /Codex — абонаментна квота/ })).toBeChecked();
    expect(screen.getByRole("button", { name: "Провери и избери за тази сесия" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Влез в Codex" })).toBeEnabled();
    expect(api.testLlmProviderProfile).not.toHaveBeenCalled();
    expect(api.createLlmProviderProfile).not.toHaveBeenCalled();
  });

  it("leaves the session unbound after a quota error with no fallback request", async () => {
    vi.mocked(api.testLlmProviderProfile).mockRejectedValue(new Error("Codex quota exhausted"));
    mount();
    await finalizeChoice();
    expect(await screen.findByRole("alert")).toHaveTextContent("Codex quota exhausted");
    expect(screen.getByRole("radio", { name: /Codex — абонаментна квота/ })).toBeChecked();
    expect(api.createLlmProviderProfile).toHaveBeenCalledTimes(1);
    expect(api.testLlmProviderProfile).toHaveBeenCalledTimes(1);
    expect(api.bindSessionAiProvider).not.toHaveBeenCalled();
  });

  it("does not pin a different model returned by a concurrently edited profile", async () => {
    vi.mocked(api.testLlmProviderProfile).mockResolvedValue({ profile: { ...profile, model_id: "changed-after-submit" }, ok: true, conformance_level: profile.conformance_level, message: "Verified", metadata: {} });
    mount();
    await finalizeChoice();
    expect(await screen.findByRole("alert")).toHaveTextContent("Профилът е променен по време на проверката");
    expect(api.bindSessionAiProvider).not.toHaveBeenCalled();
  });

  it("keeps a completed old test from pinning a session after the settings scope changes", async () => {
    let finish!: (value: Awaited<ReturnType<typeof api.testLlmProviderProfile>>) => void;
    vi.mocked(api.testLlmProviderProfile).mockReturnValue(new Promise(resolve => { finish = resolve; }));
    const view = mount();
    await finalizeChoice();
    await waitFor(() => expect(api.testLlmProviderProfile).toHaveBeenCalled());
    view.rerenderSettings({ ...session, id: "s2", title: "Another session" });
    await act(async () => finish({ profile, ok: true, conformance_level: profile.conformance_level, message: "Verified", metadata: {} }));
    expect(api.bindSessionAiProvider).not.toHaveBeenCalled();
    expect(screen.queryByText("Закрепен избор за „Copper gate“")).not.toBeInTheDocument();
  });

  it("uses an explicit endpoint and server environment-variable name without accepting keys", async () => {
    mount();
    fireEvent.click(await screen.findByRole("radio", { name: /OpenAI-съвместим доставчик/ }));
    fireEvent.change(screen.getByLabelText("Адрес на AI доставчик"), { target: { value: "https://model.example/v1" } });
    fireEvent.change(screen.getByLabelText("Име на променлива за API ключ"), { target: { value: "CUSTOM_MODEL_KEY" } });
    fireEvent.change(screen.getByLabelText("AI модел"), { target: { value: "my-model" } });
    await finalizeChoice();
    await waitFor(() => expect(api.createLlmProviderProfile).toHaveBeenCalledWith(expect.objectContaining({ vendor: "custom", transport: "chat_completions", base_url: "https://model.example/v1", model_id: "my-model", key_source: { type: "env", ref: "CUSTOM_MODEL_KEY" } })));
    expect(window.confirm).not.toHaveBeenCalled();
    expect(document.querySelector('input[type="password"]')).toBeNull();
  });

  it("signs in on OpenAI's device page and refreshes availability after the server reports success", async () => {
    let finish!: (value: CodexDeviceAuthPoll) => void;
    vi.mocked(api.pollCodexDeviceAuth).mockReturnValue(new Promise(resolve => { finish = resolve; }));
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Влез отново в Codex" }));
    expect(await screen.findByText("ABCD-EFGH")).toBeVisible();
    expect(screen.getByRole("link", { name: "Отвори страницата на OpenAI за вход" })).toHaveAttribute("href", "https://auth.openai.com/codex/device");
    await waitFor(() => expect(api.pollCodexDeviceAuth).toHaveBeenCalledWith("attempt1"));
    await act(async () => finish({ status: "connected", interval: 1, message: "Myroll Codex connected" }));
    expect(await screen.findByText("Codex е свързан с Myroll.")).toBeVisible();
    await waitFor(() => expect(api.llmProviderOptions).toHaveBeenCalledTimes(2));
    expect(api.testLlmProviderProfile).not.toHaveBeenCalled();
    expect(api.bindSessionAiProvider).not.toHaveBeenCalled();
  });

  it("can cancel an unfinished login and request a fresh code", async () => {
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Влез отново в Codex" }));
    await screen.findByText("ABCD-EFGH");
    fireEvent.click(screen.getByRole("button", { name: "Нов код за вход" }));
    await waitFor(() => expect(api.beginCodexDeviceAuth).toHaveBeenCalledTimes(2));
    fireEvent.click(screen.getByRole("button", { name: "Откажи този вход" }));
    expect(screen.queryByText("ABCD-EFGH")).not.toBeInTheDocument();
    expect(screen.getByText("Входът е прекъснат. Можеш да започнеш отново.")).toBeVisible();
    expect(api.bindSessionAiProvider).not.toHaveBeenCalled();
  });
});
