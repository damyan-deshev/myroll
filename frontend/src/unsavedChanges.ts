import { useEffect, useId } from "react";

const editors = new Map<string, string>();
let allowUnload = false;

/** Use before replacing local editor state (record selection, New, Cancel, etc.). */
export function confirmDiscardUnsavedChanges(): boolean {
  if (editors.size === 0) return true;
  const labels = [...new Set(editors.values())].join(", ");
  return window.confirm(`Unsaved changes in ${labels}. Leave and discard these edits? Choose Cancel to keep editing, then Save.`);
}

function beforeUnload(event: BeforeUnloadEvent) {
  if (editors.size === 0 || allowUnload) return;
  event.preventDefault();
  event.returnValue = "";
}

function followLink(event: MouseEvent) {
  if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const anchor = event.target instanceof Element ? event.target.closest("a[href]") : null;
  if (!(anchor instanceof HTMLAnchorElement) || anchor.target === "_blank" || anchor.hasAttribute("download")) return;
  const destination = new URL(anchor.href, window.location.href);
  if (destination.origin === window.location.origin && destination.pathname === window.location.pathname && destination.search === window.location.search) return;
  if (!confirmDiscardUnsavedChanges()) {
    event.preventDefault();
    event.stopPropagation();
    return;
  }
  // The explicit prompt already covers this navigation; avoid a second browser prompt.
  allowUnload = true;
  window.setTimeout(() => { allowUnload = false; }, 1000);
}

/** Registers an editor for page navigation/unload and workspace selection protection. */
export function useUnsavedChanges(dirty: boolean, label: string): string {
  const id = useId();
  useEffect(() => {
    if (dirty) editors.set(id, label);
    else editors.delete(id);
    if (editors.size > 0) {
      window.addEventListener("beforeunload", beforeUnload);
      document.addEventListener("click", followLink, true);
    }
    return () => {
      editors.delete(id);
      if (editors.size === 0) {
        window.removeEventListener("beforeunload", beforeUnload);
        document.removeEventListener("click", followLink, true);
        allowUnload = false;
      }
    };
  }, [dirty, id, label]);
  return dirty ? "Unsaved changes — Save before leaving, or confirm discarding edits." : "Saved";
}
