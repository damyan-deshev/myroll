// Keep the remainder when display refresh isn't a multiple of the requested
// rate. Basing each deadline on the last rendered frame loses frames at 75 Hz.
export function cadence() {
  let due = 0;
  let previous = 0;
  return (now: number, fps: number, reset = false) => {
    const interval = 1000 / fps;
    if (reset || fps !== previous || now >= due + interval) due = now;
    previous = fps;
    // Allow timestamp rounding at the refresh boundary.
    if (now + 0.75 < due) return false;
    due += interval;
    return true;
  };
}
