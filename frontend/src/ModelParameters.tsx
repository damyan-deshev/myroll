import { useState } from "react";
import type { LlmParameterCapabilities, LlmParameterDefinition } from "./types";

export function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (value && typeof value === "object") return `{${Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([key, item]) => `${JSON.stringify(key)}:${canonicalJson(item)}`).join(",")}}`;
  return JSON.stringify(value) ?? "null";
}

export function supportedParameterDefaults(capabilities: LlmParameterCapabilities): Record<string, unknown> {
  return capabilities.parameters.reasoning_effort?.enum?.includes("medium") ? { reasoning_effort: "medium" } : {};
}

export function parameterValueValid(value: unknown, definition: LlmParameterDefinition): boolean {
  if (definition.enum && !definition.enum.some(option => canonicalJson(option) === canonicalJson(value))) return false;
  if (definition.type === "number" || definition.type === "integer") return typeof value === "number" && Number.isFinite(value) &&
    (definition.type !== "integer" || Number.isInteger(value)) &&
    (definition.minimum === undefined || value >= definition.minimum) && (definition.maximum === undefined || value <= definition.maximum);
  if (definition.type === "array") return Array.isArray(value) && value.every(item => typeof item === "string");
  return typeof value === definition.type;
}

export function PinnedParameters({ values }: { values?: Record<string, unknown> }) {
  const entries = Object.entries(values ?? {});
  return <details className="ai-model-parameters"><summary>Параметри за сесията</summary>
    {entries.length ? <dl>{entries.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{typeof value === "string" ? value : JSON.stringify(value)}</dd></div>)}</dl> : <p className="muted">Настройките са оставени по подразбиране при доставчика.</p>}
    <p className="muted">Непосочените sampling настройки и лимит на отговора са оставени на доставчика.</p>
  </details>;
}

export function ModelParameters({ capabilities, loading, error, values, onChange, onManual, onManualDraft, manualNames, onRemoveManual, onRefresh }: {
  capabilities: LlmParameterCapabilities | null; loading: boolean; error: unknown;
  values: Record<string, unknown>; onChange: (next: Record<string, unknown>) => void;
  onManual: (name: string, definition: LlmParameterDefinition) => void; onManualDraft: (dirty: boolean) => void;
  manualNames: string[]; onRemoveManual: (name: string) => void;
  onRefresh: () => void;
}) {
  const [manualName, setManualName] = useState("");
  const [manualType, setManualType] = useState<LlmParameterDefinition["type"]>("string");
  const [manualEnum, setManualEnum] = useState("");
  const sourceLabels = { provider_live: "Данни от доставчика", docs_snapshot: "Документация — запазена справка", manual_unverified: "Ръчно описание — непотвърдено", unavailable: "Непотвърдени възможности" };
  let sourceUrl: string | null = null;
  try { const url = new URL(capabilities?.source.url ?? ""); if (["http:", "https:"].includes(url.protocol)) sourceUrl = url.href; } catch { /* No trusted source link available. */ }

  function setValue(name: string, raw: string, definition: LlmParameterDefinition) {
    const next = { ...values };
    if (!raw) delete next[name];
    else if (definition.enum || definition.type === "boolean") next[name] = JSON.parse(raw);
    else if (definition.type === "number" || definition.type === "integer") next[name] = Number(raw);
    else if (definition.type === "array") { try { next[name] = JSON.parse(raw); } catch { next[name] = raw; } }
    else next[name] = raw;
    onChange(next);
  }
  function clearManual() { setManualName(""); setManualEnum(""); onManualDraft(false); }

  return <details className="ai-model-parameters">
    <summary>Параметри на модела{values.reasoning_effort ? ` · reasoning: ${String(values.reasoning_effort)}` : " · по подразбиране при доставчика"}</summary>
    <p className="muted">Temperature, top_p и лимитът на отговора остават непосочени, докато не ги избереш. Когато моделът поддържа reasoning medium, началният избор е medium.</p>
    {loading ? <p role="status">Проверяваме възможностите за избрания модел…</p> : null}
    {capabilities ? <p className="muted">{sourceLabels[capabilities.source.kind]}{sourceUrl ? <> · <a href={sourceUrl} target="_blank" rel="noopener noreferrer">Източник</a></> : null}</p> : null}
    <button disabled={loading} onClick={onRefresh}>Провери възможностите отново</button>
    {error ? <p role="alert">{error instanceof Error ? error.message : "Възможностите не се заредиха."}</p> : null}
    {manualNames.length > 0 ? <div className="flow-actions">{manualNames.map(name => <button key={name} onClick={() => onRemoveManual(name)}>Премахни ръчното поле {name}</button>)}</div> : null}
    {capabilities?.status !== "verified" && !loading ? <p className="muted">Поддръжката на тези настройки за този модел не е потвърдена от доставчика. Ръчните полета се проверяват с избрания профил преди закрепване.</p> : null}
    <div className="ai-parameter-grid">{Object.entries(capabilities?.parameters ?? {}).map(([name, definition]) => {
      const value = values[name];
      const valid = value === undefined || parameterValueValid(value, definition);
      return <label key={name}><span>{name}{name === "max_output_tokens" ? " — незадължителен лимит на отговора" : ""}</span>
        {definition.enum || definition.type === "boolean" ? <select aria-label={`AI параметър ${name}`} value={value === undefined ? "" : JSON.stringify(value)} onChange={event => setValue(name, event.target.value, definition)}>
          <option value="">По подразбиране при доставчика</option>
          {(definition.enum ?? [true, false]).map(option => <option key={JSON.stringify(option)} value={JSON.stringify(option)}>{String(option)}</option>)}
        </select> : <input aria-label={`AI параметър ${name}`} type={definition.type === "number" || definition.type === "integer" ? "number" : "text"} step={definition.type === "integer" ? 1 : "any"} min={definition.minimum} max={definition.maximum} placeholder="По подразбиране при доставчика" value={value === undefined ? "" : typeof value === "string" || typeof value === "number" ? value : JSON.stringify(value)} onChange={event => setValue(name, event.target.value, definition)} />}
        {!valid ? <small role="alert">Стойността е извън описаните възможности на модела.</small> : null}
      </label>;
    })}</div>
    {capabilities?.warnings.length ? <details><summary>Подробности за възможностите</summary>{capabilities.warnings.map((warning, index) => <p key={index}>{warning}</p>)}</details> : null}
    {capabilities?.status !== "verified" && !loading ? <details className="ai-manual-parameters"><summary>Добави параметър по документацията на доставчика</summary>
      <p className="muted">Това е твое описание, а не открита поддръжка. Въведи точния ключ и тип от документацията. Няма да задаваме автоматично неизвестни sampling стойности.</p>
      <label>Име на параметъра<input aria-label="Ръчен AI параметър" value={manualName} onChange={event => { setManualName(event.target.value); onManualDraft(Boolean(event.target.value || manualEnum)); }} /></label>
      <label>Тип<select aria-label="Тип на ръчния AI параметър" value={manualType} onChange={event => setManualType(event.target.value as LlmParameterDefinition["type"])}><option value="string">Текст</option><option value="number">Число</option><option value="integer">Цяло число</option><option value="array">Списък от текстове (JSON масив)</option></select></label>
      {manualType === "string" ? <label>Позволени стойности от документацията (по желание, разделени със запетая)<input aria-label="Позволени стойности на ръчния AI параметър" value={manualEnum} onChange={event => { setManualEnum(event.target.value); onManualDraft(Boolean(manualName || event.target.value)); }} /></label> : null}
      <div className="flow-actions"><button disabled={!manualName.trim()} onClick={() => { onManual(manualName.trim(), { type: manualType, ...(manualType === "string" && manualEnum.trim() ? { enum: manualEnum.split(",").map(value => value.trim()).filter(Boolean) } : {}) }); clearManual(); }}>Добави поле</button><button onClick={clearManual}>Изчисти полето</button></div>
    </details> : null}
  </details>;
}
