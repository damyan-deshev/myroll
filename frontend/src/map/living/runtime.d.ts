import type { Landing, MapRenderPayload } from "../../types";
export type View = "cine" | "scene" | "plan";
export type Action =
  | `spot-${string}`
  | View
  | `F${number}`
  | `B${number}`
  | "cistern"
  | "specimens"
  | "tea"
  | "hooks"
  | "bed"
  | "eyes"
  | "south"
  | "garden"
  | "mouths"
  | "bronze"
  | `D${number}`
  | "close"
  | "lake"
  | "route"
  | "in"
  | "out"
  | "home"
  | "drift"
  | "play"
  | "flip"
  | "D4"
  | "D5"
  | "D6"
  | "roofs";
export type Board = {
  sync(payload: MapRenderPayload, version?: string): void;
  begin(id: string, event: PointerEvent): void;
  unpack(token: import("../../types").PublicMapToken, event: PointerEvent): void;
  command(action: Action): void;
  dispose(): void;
};
export function createBoard(
  canvas: HTMLCanvasElement,
  payload: MapRenderPayload,
  events: {
    editable: boolean;
    look?(id:string,target:Landing|null):void;
    demo?: boolean;
    ready(): void;
    initialSection?: Action;
    transfer?(id: string, version: string, target?: Landing): void;
    passage?(id: string, key: string, version: string): void;
    section?(key: string): void;
    framing?(view: View, roofs: boolean): void;
    failure(error: unknown): void;
    hint(text: string): void;
    locations(byId: Record<string, string>): void;
    drop(id: string, target: Landing, previous: Landing | null, version: string): Promise<void>;
  },
  layout?: unknown
): Board;
