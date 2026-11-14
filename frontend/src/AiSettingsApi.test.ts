import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";

afterEach(() => vi.unstubAllGlobals());

function networkMock() {
  const fetchMock = vi.fn(async () => ({ ok: true, status: 200, text: async () => "{}" }) as Response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("AI setup API contracts", () => {
  it("uses only safe option, opaque device-attempt, and conditional binding parameters", async () => {
    const fetchMock = networkMock();
    await api.llmProviderOptions();
    await api.beginCodexDeviceAuth();
    await api.pollCodexDeviceAuth("opaque-attempt");
    await api.bindSessionAiProvider("s1", "profile1", "2026-11-14T12:00:00.123456Z");
    expect(fetchMock).toHaveBeenNthCalledWith(1, "/api/llm/options", expect.any(Object));
    expect(fetchMock).toHaveBeenNthCalledWith(2, "/api/llm/codex/device-auth", expect.objectContaining({ method: "POST" }));
    expect(fetchMock).toHaveBeenNthCalledWith(3, "/api/llm/codex/device-auth/opaque-attempt/poll", expect.objectContaining({ method: "POST" }));
    expect(fetchMock).toHaveBeenNthCalledWith(4, "/api/sessions/s1/ai-provider", expect.objectContaining({ method: "POST", body: JSON.stringify({ provider_profile_id: "profile1", expected_profile_updated_at: "2026-11-14T12:00:00.123456Z" }) }));
  });

  it("preserves explicit transport and an environment variable name in provider creation", async () => {
    const fetchMock = networkMock();
    const input = { label: "OpenAI API", vendor: "openai" as const, transport: "openai_responses" as const, base_url: "https://api.openai.com/v1", model_id: "gpt-6.1-sol", generation_params: { reasoning_effort: "medium", temperature: 1.3 }, key_source: { type: "env" as const, ref: "OPENAI_API_KEY" } };
    await api.createLlmProviderProfile(input);
    expect(fetchMock).toHaveBeenCalledWith("/api/llm/provider-profiles", expect.objectContaining({ method: "POST", body: JSON.stringify(input) }));
  });

  it("discovers parameters from a draft without making a generation or probe request", async () => {
    const fetchMock = networkMock();
    const input = { vendor: "custom" as const, transport: "chat_completions" as const, base_url: "http://127.0.0.1:18185/v1", model_id: "qa-creative", key_source: { type: "none" as const, ref: null } };
    await api.llmParameters(input);
    expect(fetchMock).toHaveBeenCalledExactlyOnceWith("/api/llm/parameters", expect.objectContaining({ method: "POST", body: JSON.stringify(input) }));
  });
});
