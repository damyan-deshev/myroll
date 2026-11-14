import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { CodexDeviceAuth, LlmParameterDefinition, LlmProviderChoice, LlmProviderProfile, Session, SessionAiProvider } from "./types";
import { useUnsavedChanges } from "./unsavedChanges";
import { canonicalJson, ModelParameters, parameterValueValid, PinnedParameters, supportedParameterDefaults } from "./ModelParameters";

const choiceLabels: Record<LlmProviderChoice["id"], string> = {
  codex: "Codex — абонаментна квота", openai_api: "OpenAI API", openai_compatible: "OpenAI-съвместим доставчик"
};
const choiceDescriptions: Record<LlmProviderChoice["id"], string> = {
  codex: "Абонаментната квота чрез вход в OpenAI.", openai_api: "Платени API заявки със сървърния OPENAI_API_KEY.",
  openai_compatible: "Локален или външен съвместим доставчик."
};
const structured = new Set(["level_1_json_best_effort", "level_2_json_validated", "level_3_tool_capable"]);

export function sessionProviderProfile(snapshot: SessionAiProvider): LlmProviderProfile {
  return {
    id: snapshot.provider_profile_id, label: snapshot.label, vendor: snapshot.vendor, transport: snapshot.transport,
    base_url: snapshot.base_url, model_id: snapshot.model_id, key_source: snapshot.key_source,
    conformance_level: snapshot.conformance_level, capabilities: snapshot.capabilities,
    generation_params: snapshot.generation_params ?? {}, parameter_capabilities: snapshot.parameter_capabilities,
    created_at: snapshot.bound_at, updated_at: snapshot.bound_at, probed_at: snapshot.bound_at, last_probe_result: null
  };
}

export function AiSettings({ session }: { session: Session | null }) {
  const queryClient = useQueryClient();
  const options = useQuery({ queryKey: ["llm-provider-options"], queryFn: api.llmProviderOptions });
  const profiles = useQuery({ queryKey: ["llm-provider-profiles"], queryFn: api.llmProviderProfiles });
  const [choiceId, setChoiceId] = useState<LlmProviderChoice["id"]>("codex");
  const [model, setModel] = useState("gpt-6.1-sol");
  const [endpoint, setEndpoint] = useState("http://127.0.0.1:11434/v1");
  const [envRef, setEnvRef] = useState("");
  const [baseline, setBaseline] = useState("");
  const [generationParams, setGenerationParams] = useState<Record<string, unknown>>({});
  const [parameterDefaults, setParameterDefaults] = useState<Record<string, unknown>>({});
  const [manualDefinitions, setManualDefinitions] = useState<Record<string, LlmParameterDefinition>>({});
  const [manualDraftDirty, setManualDraftDirty] = useState(false);
  const [appliedParameterKey, setAppliedParameterKey] = useState("");
  const [discoveryDraft, setDiscoveryDraft] = useState<{ key: string; payload: Parameters<typeof api.llmParameters>[0] } | null>(null);
  const previousParameterSchema = useRef<{ core: string; medium: boolean } | null>(null);
  const [authAttempt, setAuthAttempt] = useState<CodexDeviceAuth | null>(null);
  const [pollReady, setPollReady] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const initializedScope = useRef<string | null>(null);
  const mounted = useRef(true);
  const currentSession = useRef(session?.id ?? null);
  currentSession.current = session?.id ?? null;
  const choice = options.data?.choices.find(item => item.id === choiceId) ?? null;
  const fingerprint = JSON.stringify([choiceId, model, endpoint, envRef]);
  const pinned = session?.ai_provider;
  const displayedChoice = pinned ? pinned.transport === "codex" ? "codex" : pinned.transport === "openai_responses" ? "openai_api" : "openai_compatible" : choiceId;
  const codexChoice = options.data?.choices.find(item => item.id === "codex");
  const sortedChoices = [...(options.data?.choices ?? [])].sort((a, b) => ["codex", "openai_api", "openai_compatible"].indexOf(a.id) - ["codex", "openai_api", "openai_compatible"].indexOf(b.id));
  const loadError = options.error ?? profiles.error;
  const providerDraft = choice ? {
    vendor: choice.vendor, transport: choice.transport,
    base_url: choice.id === "openai_compatible" ? endpoint.trim() : choice.base_url,
    model_id: model.trim(),
    key_source: choice.id === "openai_compatible" ? { type: envRef.trim() ? "env" as const : "none" as const, ref: envRef.trim() || null } : choice.key_source
  } : null;
  const parameterCore = canonicalJson(providerDraft);
  const parameterKey = canonicalJson([providerDraft, manualDefinitions]);
  useEffect(() => {
    if (!providerDraft?.model_id || !providerDraft.base_url || pinned) { setDiscoveryDraft(null); return; }
    const timer = window.setTimeout(() => setDiscoveryDraft({ key: parameterKey, payload: { ...providerDraft, ...(Object.keys(manualDefinitions).length ? { parameter_capabilities: manualDefinitions } : {}) } }), 300);
    return () => window.clearTimeout(timer);
  }, [parameterKey, Boolean(pinned)]);
  const parameterQuery = useQuery({
    queryKey: ["llm-parameters", discoveryDraft?.key],
    queryFn: () => api.llmParameters(discoveryDraft!.payload),
    enabled: Boolean(discoveryDraft && !pinned),
    retry: false, refetchOnWindowFocus: false
  });
  const parameterCapabilities = discoveryDraft?.key === parameterKey && parameterQuery.data?.model_id === providerDraft?.model_id && parameterQuery.data?.transport === providerDraft?.transport ? parameterQuery.data ?? null : null;
  const parameterError = discoveryDraft?.key === parameterKey ? parameterQuery.error : null;
  const parametersLoading = Boolean(providerDraft?.model_id && providerDraft.base_url && !pinned && (discoveryDraft?.key !== parameterKey || parameterQuery.isFetching));
  const parametersReady = Boolean(parameterCapabilities && appliedParameterKey === parameterKey && !parameterQuery.isFetching && !parameterQuery.isError);
  const parameterValuesValid = Object.entries(generationParams).every(([name, value]) => Boolean(parameterCapabilities?.parameters[name] && parameterValueValid(value, parameterCapabilities.parameters[name])));

  function resetParameters() {
    setGenerationParams({}); setParameterDefaults({}); setManualDefinitions({}); setManualDraftDirty(false); setAppliedParameterKey("");
    previousParameterSchema.current = null;
  }

  useEffect(() => {
    if (!parameterCapabilities || appliedParameterKey === parameterKey) return;
    const defaults = supportedParameterDefaults(parameterCapabilities);
    const previous = previousParameterSchema.current;
    setParameterDefaults(defaults);
    setGenerationParams(current => {
      if (previous?.core !== parameterCore) return defaults;
      const compatible = Object.fromEntries(Object.entries(current).filter(([name, value]) => parameterCapabilities.parameters[name] && parameterValueValid(value, parameterCapabilities.parameters[name])));
      if (!previous.medium && defaults.reasoning_effort && compatible.reasoning_effort === undefined) compatible.reasoning_effort = "medium";
      return compatible;
    });
    previousParameterSchema.current = { core: parameterCore, medium: defaults.reasoning_effort === "medium" };
    setAppliedParameterKey(parameterKey);
  }, [parameterCapabilities, parameterKey, parameterCore, appliedParameterKey]);

  const beginAuth = useMutation({
    mutationFn: api.beginCodexDeviceAuth,
    onSuccess: (attempt) => { setAuthAttempt(attempt); setPollReady(false); setAuthMessage(""); }
  });
  useEffect(() => {
    if (!authAttempt) return;
    const timer = window.setTimeout(() => setPollReady(true), authAttempt.interval * 1000);
    return () => window.clearTimeout(timer);
  }, [authAttempt?.attempt_id]);
  const authPoll = useQuery({
    queryKey: ["codex-device-auth", authAttempt?.attempt_id],
    queryFn: () => api.pollCodexDeviceAuth(authAttempt!.attempt_id),
    enabled: Boolean(authAttempt && pollReady), retry: false, refetchOnWindowFocus: false,
    refetchInterval: (query) => authAttempt && !query.state.error && (query.state.data?.status ?? "pending") === "pending"
      ? (query.state.data?.interval ?? authAttempt.interval) * 1000 : false
  });
  useEffect(() => {
    if (!authPoll.data || authPoll.data.status === "pending") return;
    setAuthMessage(authPoll.data.status === "connected" ? "Codex е свързан с Myroll." : "Кодът за вход е изтекъл. Започни нов вход.");
    setAuthAttempt(null); setPollReady(false);
    if (authPoll.data.status === "connected") void queryClient.invalidateQueries({ queryKey: ["llm-provider-options"] });
  }, [authPoll.data]);
  useUnsavedChanges(Boolean(authAttempt), "входа в Codex");

  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    const scope = session?.id ?? "no-session";
    if (!options.data || initializedScope.current === scope) return;
    initializedScope.current = scope;
    const defaultChoice = options.data.choices.find(item => item.id === "codex") ?? options.data.choices[0];
    const compatible = options.data.choices.find(item => item.id === "openai_compatible");
    const initialModel = defaultChoice?.default_model_id ?? options.data.default_model_id;
    const initialEndpoint = compatible?.base_url ?? "http://127.0.0.1:11434/v1";
    setChoiceId(defaultChoice?.id ?? "codex"); setModel(initialModel); setEndpoint(initialEndpoint); setEnvRef("");
    resetParameters(); previousParameterSchema.current = null;
    setBaseline(JSON.stringify([defaultChoice?.id ?? "codex", initialModel, initialEndpoint, ""]));
    select.reset();
  }, [session?.id, options.data]);

  const select = useMutation({
    mutationFn: async (submitted: {
      sessionId: string; choice: LlmProviderChoice; model: string; endpoint: string; envRef: string;
      generationParams: Record<string, unknown>; parameterCapabilities: Record<string, LlmParameterDefinition>;
    }) => {
      const custom = submitted.choice.id === "openai_compatible";
      const payload = {
        label: choiceLabels[submitted.choice.id],
        vendor: submitted.choice.vendor, transport: submitted.choice.transport,
        base_url: custom ? submitted.endpoint.trim() : submitted.choice.base_url,
        model_id: submitted.model.trim(),
        generation_params: submitted.generationParams,
        ...(Object.keys(submitted.parameterCapabilities).length ? { parameter_capabilities: submitted.parameterCapabilities } : {}),
        key_source: custom ? { type: submitted.envRef.trim() ? "env" as const : "none" as const, ref: submitted.envRef.trim() || null } : submitted.choice.key_source
      };
      const matchesChoice = (item: LlmProviderProfile) =>
        (item.transport ?? "chat_completions") === payload.transport && item.vendor === payload.vendor &&
        item.base_url === payload.base_url && item.model_id === payload.model_id &&
        item.key_source.type === payload.key_source.type && (item.key_source.ref ?? null) === (payload.key_source.ref ?? null) &&
        canonicalJson(item.generation_params ?? {}) === canonicalJson(payload.generation_params) &&
        Object.entries(submitted.parameterCapabilities).every(([name, definition]) => {
          const described = item.parameter_capabilities ?? (item.capabilities.generation as { parameters?: Record<string, LlmParameterDefinition> } | undefined)?.parameters;
          const schema = described?.[name] ?? described?.[name === "max_tokens" || name === "max_completion_tokens" ? "max_output_tokens" : name];
          return schema && Object.entries(definition).every(([key, value]) => canonicalJson(schema[key as keyof LlmParameterDefinition]) === canonicalJson(value));
        });
      let profile = profiles.data?.profiles.find(matchesChoice);
      if (!profile) profile = await api.createLlmProviderProfile(payload);
      queryClient.setQueryData<Awaited<ReturnType<typeof api.llmProviderProfiles>>>(["llm-provider-profiles"], (old) => ({
        profiles: [...(old?.profiles ?? []).filter(item => item.id !== profile!.id), profile!], updated_at: profile!.updated_at
      }));
      if (!structured.has(profile.conformance_level)) {
        const tested = await api.testLlmProviderProfile(profile.id);
        profile = tested.profile;
        queryClient.setQueryData<Awaited<ReturnType<typeof api.llmProviderProfiles>>>(["llm-provider-profiles"], (old) => ({
          profiles: [...(old?.profiles ?? []).filter(item => item.id !== profile!.id), profile!], updated_at: profile!.updated_at
        }));
        if (!tested.ok || !structured.has(tested.conformance_level)) throw new Error(tested.message || "Доставчикът не премина проверката за структуриран отговор. Изборът за сесията не е закрепен.");
      }
      if (!matchesChoice(profile)) throw new Error("Профилът е променен по време на проверката. Провери избрания модел и опитай отново; сесията не е закрепена.");
      // Leaving this setup while its test runs must not pin a discarded choice.
      if (!mounted.current || currentSession.current !== submitted.sessionId) return null;
      return api.bindSessionAiProvider(submitted.sessionId, profile.id, profile.updated_at);
    },
    onSuccess: (saved) => {
      if (!saved) return;
      queryClient.setQueryData<Session[]>(["sessions", saved.campaign_id], (old = []) => old.map(item => item.id === saved.id ? saved : item));
      void queryClient.invalidateQueries({ queryKey: ["sessions", saved.campaign_id] });
    }
  });
  const draftStatus = useUnsavedChanges(!pinned && (select.isPending || Boolean(baseline && fingerprint !== baseline) || manualDraftDirty || Object.keys(manualDefinitions).length > 0 || canonicalJson(generationParams) !== canonicalJson(parameterDefaults)), "AI настройки");

  function choose(next: LlmProviderChoice) {
    if (next.id === choiceId) return;
    setChoiceId(next.id); setModel(next.default_model_id || options.data!.default_model_id);
    resetParameters();
    select.reset();
  }

  return <section className="ai-settings" aria-label="AI настройки за сесията">
    <p>Избери доставчик и модел веднъж за всяка сесия. Изборът се закрепва за нея; следващата сесия може да използва друг.</p>
    {options.isPending ? <p role="status">Проверяваме наличните начини за достъп…</p> : null}
    {loadError ? <p role="alert">{loadError instanceof Error ? loadError.message : "Не успяхме да заредим AI настройките."} <button onClick={() => { void options.refetch(); void profiles.refetch(); }}>Опитай отново</button></p> : null}
    {pinned ? <div className="assistant-guided-task" role="status">
      <strong>Закрепен избор за „{session!.title}“</strong>
      <span>{pinned.label.includes(pinned.model_id) ? pinned.label : `${pinned.label} · ${pinned.model_id}`}</span><small>{pinned.base_url}</small>
      <PinnedParameters values={pinned.generation_params} />
      <p>Тази сесия запазва този модел и доставчик дори при промяна на общите профили. Няма автоматично преминаване от абонаментна квота към платен API.</p>
    </div> : null}
    <fieldset disabled={select.isPending || Boolean(pinned)} className="flow-fieldset">
      <legend>Начин на достъп</legend>
      <div className="ai-choice-grid">{sortedChoices.map(item => <label key={item.id} className={`ai-choice ${displayedChoice === item.id ? "selected" : ""}`}>
        <span><input type="radio" name="ai-access" value={item.id} checked={displayedChoice === item.id} onChange={() => choose(item)} /> {choiceLabels[item.id]}</span>
        <small>{choiceDescriptions[item.id]}</small>
        {!item.available ? <small>{item.id === "openai_api" ? "OPENAI_API_KEY не е зададен на сървъра. Добави го и провери достъпа отново." : item.status === "auth_storage_unavailable" ? "Хранилището за вход на Myroll е недостъпно. Провери настройките на сървъра." : "Нужен е вход. Избери „Влез в Codex“ по-долу."}</small> : null}
      </label>)}</div>
      {!pinned && choice ? <div className="ai-selection-form">
        {choice.id === "openai_compatible" ? <>
          <label>Адрес на съвместимия API<input type="url" aria-label="Адрес на AI доставчик" value={endpoint} onChange={event => { setEndpoint(event.target.value); resetParameters(); }} placeholder="http://127.0.0.1:11434/v1" /></label>
          <label>Име на променлива с API ключ (по желание)<input aria-label="Име на променлива за API ключ" value={envRef} onChange={event => { setEnvRef(event.target.value); resetParameters(); }} placeholder="MY_PROVIDER_API_KEY" autoComplete="off" /></label>
          <p className="muted">Въведи само името на променливата на сървъра. Самият ключ не се въвежда и не се пази в браузъра.</p>
        </> : null}
        <label>Точен идентификатор на модела<input list="ai-model-suggestions" aria-label="AI модел" value={model} onChange={event => { setModel(event.target.value); resetParameters(); }} /><datalist id="ai-model-suggestions">{Array.from(new Set([choice.default_model_id, ...choice.models])).filter(Boolean).map(value => <option key={value} value={value} />)}</datalist></label>
        <p className="muted">Можеш да въведеш друг точен идентификатор. Достъпът зависи от избрания доставчик и акаунта; проверката трябва да успее, преди моделът да се закрепи за сесията.</p>
        {choice.id === "openai_api" ? <p className="muted">Използва OPENAI_API_KEY от средата на сървъра. API заявките се таксуват отделно от абонамента за Codex.</p> : choice.id === "codex" ? <p className="muted">Използва входа и квотата на Codex през сървъра. При изчерпана квота ще видиш грешка; няма платен API fallback.</p> : null}
        <ModelParameters key={parameterCore} capabilities={parameterCapabilities} loading={parametersLoading} error={parameterError} values={generationParams} onChange={setGenerationParams} onManual={(name, definition) => setManualDefinitions(current => ({ ...current, [name]: definition }))} onManualDraft={setManualDraftDirty} manualNames={Object.keys(manualDefinitions)} onRemoveManual={name => setManualDefinitions(current => Object.fromEntries(Object.entries(current).filter(([key]) => key !== name)))} onRefresh={() => { if (discoveryDraft?.key === parameterKey) void parameterQuery.refetch(); }} />
      </div> : null}
    </fieldset>
    {codexChoice?.status === "auth_storage_unavailable" ? <details><summary>Подробности за проблема с входа</summary><p>{codexChoice.message}</p></details> : null}
    {displayedChoice === "codex" ? <div className="assistant-guided-task" aria-label="Вход в Codex">
      <strong>{codexChoice?.available ? "Codex входът е наличен" : "Влез в Codex"}</strong>
      <p className="muted">Входът се извършва на страницата на OpenAI. Myroll пази достъпа на сървъра, отделно от кампаниите и архивите; пароли и токени не се въвеждат в приложението.</p>
      {!authAttempt ? <button onClick={() => beginAuth.mutate()} disabled={beginAuth.isPending}>{beginAuth.isPending ? "Подготвяме входа…" : codexChoice?.available ? "Влез отново в Codex" : "Влез в Codex"}</button> : <>
        <a href={authAttempt.verification_uri} target="_blank" rel="noopener noreferrer">Отвори страницата на OpenAI за вход</a>
        <p>Код за вход: <code>{authAttempt.user_code}</code></p>
        <p role="status">След потвърждението там Myroll ще провери входа автоматично. Можеш да оставиш този екран отворен.</p>
        <div className="flow-actions"><button onClick={() => { setAuthAttempt(null); setPollReady(false); setAuthMessage("Входът е прекъснат. Можеш да започнеш отново."); }}>Откажи този вход</button><button disabled={beginAuth.isPending} onClick={() => beginAuth.mutate()}>Нов код за вход</button></div>
        {authPoll.error ? <p role="alert">{authPoll.error instanceof Error ? authPoll.error.message : "Не успяхме да проверим входа."} <button onClick={() => void authPoll.refetch()}>Провери отново входа</button></p> : null}
      </>}
      {beginAuth.error ? <p role="alert">{beginAuth.error instanceof Error ? beginAuth.error.message : "Входът не започна."}</p> : null}
      {authMessage ? <p role="status">{authMessage}</p> : null}
    </div> : null}
    {!session ? <p role="status">Избери сесия от горната лента, за да закрепиш доставчик и модел. Ръчните бележки работят и без AI.</p> : null}
    {!pinned && session && choice ? <>
      <p className="muted">„Провери и избери“ изпраща кратка реална тестова заявка към {choiceLabels[choice.id]} ({choice.id === "openai_compatible" ? endpoint : choice.base_url}), ако този точен профил още не е проверен. Използва API таксуване или абонаментна квота според избрания достъп.</p>
      <button className="flow-primary" disabled={!choice.available || !model.trim() || (choice.id === "openai_compatible" && !endpoint.trim()) || select.isPending || !options.data || profiles.isPending || !parametersReady || !parameterValuesValid || manualDraftDirty} onClick={() => select.mutate({ sessionId: session.id, choice, model, endpoint, envRef, generationParams, parameterCapabilities: manualDefinitions })}>{select.isPending ? "Проверка и запазване…" : "Провери и избери за тази сесия"}</button>
      {draftStatus !== "Saved" ? <p className="muted" role="status">{draftStatus}</p> : null}
    </> : null}
    {select.error ? <p role="alert">{select.error instanceof Error ? select.error.message : "Изборът не беше запазен."} Няма автоматично избран друг доставчик.</p> : null}
    <button className="link-button" disabled={select.isPending} onClick={() => void options.refetch()}>Провери отново достъпа</button>
  </section>;
}
