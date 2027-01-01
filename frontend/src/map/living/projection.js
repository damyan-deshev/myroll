// Only the two public views participate. No board, token or GM data is sent.
// Keep one local framing per tab during blackout or a temporary switch to 2D.
let remembered;

export function projectionLink(payload, read, apply, maximum) {
  const key = ["myroll.projection.v1", payload.scene_map_id, payload.terrain].join("/");
  const channel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel(key) : null;
  if (remembered?.key === key) apply(remembered.pose);
  let frame;
  function send() {
    frame = undefined;
    channel?.postMessage(read());
  }
  if (channel) {
    channel.onmessage = ({ data }) => {
      if (data === "hello") return send();
      if (!data || !["plan", "scene", "cine"].includes(data.view)) return;
      const numbers = [data.theta, data.phi, data.zoom, data.panX, data.panY, data.panHeight];
      if (
        !numbers.every(Number.isFinite) ||
        data.zoom < 0.38 ||
        data.zoom >
          (maximum ?? (payload.terrain?.startsWith("witch-") ? 21 : payload.terrain === "bavlorna-v1" ? 16 : 4.6))
      )
        return;
      if (frame === undefined) apply(data);
    };
    channel.postMessage("hello");
  }
  return {
    publish() {
      if (frame === undefined) frame = requestAnimationFrame(send);
    },
    close() {
      remembered = { key, pose: read() };
      if (frame !== undefined) cancelAnimationFrame(frame);
      channel?.close();
    }
  };
}
