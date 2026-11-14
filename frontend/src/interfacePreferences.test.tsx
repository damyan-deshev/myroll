import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ADVANCED_INTERFACE_KEY, readAdvancedInterface, setAdvancedInterface, useAdvancedInterface } from "./interfacePreferences";
import { useUnsavedChanges } from "./unsavedChanges";

function Probe({ dirty = false }: { dirty?: boolean }) {
  const advanced = useAdvancedInterface();
  const [ticks, setTicks] = useState(0);
  useUnsavedChanges(dirty, "test draft");
  return <><output data-testid="preference">{String(advanced)}</output><button onClick={() => setAdvancedInterface(!advanced)}>Toggle</button><button onClick={() => setTicks(ticks + 1)}>Render {ticks}</button></>;
}

beforeEach(() => {
  // Use a real jsdom Storage instance when Node's experimental storage shadows it.
  vi.stubGlobal("localStorage", window.sessionStorage);
  window.localStorage.clear(); vi.spyOn(window, "confirm").mockReturnValue(false);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); window.localStorage.clear(); vi.unstubAllGlobals(); });

describe("advanced interface preference", () => {
  it("defaults to the simple interface and persists an explicit toggle", () => {
    render(<Probe />);
    expect(screen.getByTestId("preference")).toHaveTextContent("false");
    fireEvent.click(screen.getByText("Toggle"));
    expect(screen.getByTestId("preference")).toHaveTextContent("true");
    expect(window.localStorage.getItem(ADVANCED_INTERFACE_KEY)).toBe("true");
    cleanup();
    render(<Probe />);
    expect(screen.getByTestId("preference")).toHaveTextContent("true");
  });

  it("protects drafts in both toggle directions", () => {
    const view = render(<Probe dirty />);
    fireEvent.click(screen.getByText("Toggle"));
    expect(screen.getByTestId("preference")).toHaveTextContent("false");
    expect(window.localStorage.getItem(ADVANCED_INTERFACE_KEY)).toBeNull();
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByText("Toggle"));
    expect(screen.getByTestId("preference")).toHaveTextContent("true");
    vi.mocked(window.confirm).mockReturnValue(false);
    fireEvent.click(screen.getByText("Toggle"));
    expect(screen.getByTestId("preference")).toHaveTextContent("true");
    view.rerender(<Probe />);
    fireEvent.click(screen.getByText("Toggle"));
    expect(screen.getByTestId("preference")).toHaveTextContent("false");
  });

  it("does not lose a dirty editor to a toggle in another tab, including on later renders", () => {
    render(<Probe dirty />);
    act(() => {
      window.localStorage.setItem(ADVANCED_INTERFACE_KEY, "true");
      window.dispatchEvent(new StorageEvent("storage", { key: ADVANCED_INTERFACE_KEY, newValue: "true" }));
    });
    expect(screen.getByTestId("preference")).toHaveTextContent("false");
    fireEvent.click(screen.getByText("Render 0"));
    expect(screen.getByTestId("preference")).toHaveTextContent("false");
    expect(window.confirm).toHaveBeenCalledTimes(1);
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByText("Toggle"));
    expect(screen.getByTestId("preference")).toHaveTextContent("true");
  });

  it("applies a safe external change to every subscriber and ignores other storage keys", () => {
    render(<><Probe /><Probe /></>);
    act(() => {
      window.localStorage.setItem(ADVANCED_INTERFACE_KEY, "true");
      window.dispatchEvent(new StorageEvent("storage", { key: "other-key" }));
    });
    expect(screen.getAllByTestId("preference").every(item => item.textContent === "false")).toBe(true);
    act(() => window.dispatchEvent(new StorageEvent("storage", { key: ADVANCED_INTERFACE_KEY })));
    expect(screen.getAllByTestId("preference").every(item => item.textContent === "true")).toBe(true);
  });

  it("keeps the current interface when browser storage refuses a write", () => {
    render(<Probe />);
    vi.spyOn(Object.getPrototypeOf(window.localStorage), "setItem").mockImplementation(() => { throw new Error("Storage blocked"); });
    let accepted = true;
    act(() => { accepted = setAdvancedInterface(true); });
    expect(accepted).toBe(false);
    expect(screen.getByTestId("preference")).toHaveTextContent("false");
  });

  it("falls back safely when browser storage cannot be read", () => {
    vi.spyOn(Object.getPrototypeOf(window.localStorage), "getItem").mockImplementation(() => { throw new Error("Storage blocked"); });
    expect(readAdvancedInterface()).toBe(false);
    render(<Probe />);
    expect(screen.getByTestId("preference")).toHaveTextContent("false");
  });
});
