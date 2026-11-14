import { useSyncExternalStore } from "react";
import { confirmDiscardUnsavedChanges } from "./unsavedChanges";

export const ADVANCED_INTERFACE_KEY = "myroll.gm.advanced-interface.v1";
const preferenceEvent = "myroll-interface-preference";
let effectivePreference: boolean | null = null;
let subscriberCount = 0;

export function readAdvancedInterface(): boolean {
  try { return window.localStorage.getItem(ADVANCED_INTERFACE_KEY) === "true"; } catch { return false; }
}

function onStorage(event: StorageEvent) {
  if (event.key !== null && event.key !== ADVANCED_INTERFACE_KEY) return;
  const next = readAdvancedInterface();
  if (next === snapshot() || !confirmDiscardUnsavedChanges()) return;
  effectivePreference = next;
  window.dispatchEvent(new Event(preferenceEvent));
}

function subscribe(listener: () => void) {
  subscriberCount += 1;
  window.addEventListener(preferenceEvent, listener);
  if (subscriberCount === 1) window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(preferenceEvent, listener);
    subscriberCount -= 1;
    if (subscriberCount === 0) {
      window.removeEventListener("storage", onStorage);
      effectivePreference = null;
    }
  };
}

function snapshot(): boolean {
  effectivePreference ??= readAdvancedInterface();
  return effectivePreference;
}

export function useAdvancedInterface(): boolean {
  return useSyncExternalStore(subscribe, snapshot, () => false);
}

export function setAdvancedInterface(enabled: boolean): boolean {
  if (enabled === snapshot()) return true;
  if (!confirmDiscardUnsavedChanges()) return false;
  try { window.localStorage.setItem(ADVANCED_INTERFACE_KEY, String(enabled)); } catch { return false; }
  effectivePreference = enabled;
  window.dispatchEvent(new Event(preferenceEvent));
  return true;
}
