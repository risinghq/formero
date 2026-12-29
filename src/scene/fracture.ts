import * as T from "three";
import { breakawayPanel } from "../models/carrier";
import { lakeFloor } from "./desert";

function fragment(root: T.Group, index: number) {
  const panel = breakawayPanel(root, index);
  const side = index < 4 ? -1 : 1;
  const slot = index % 4;
  const start = 10.95 + 0.15 * side + 0.04 * slot;
  const origin = side * (slot < 2 ? 12 : 18) + (slot % 2 ? 1.4 : -1.4);
  const velocity = 3 + slot * 1.5;
  const initial = 23.4;
  const gravity = 9.81;
  const airTime =
    (velocity +
      Math.sqrt(velocity ** 2 + 2 * gravity * (initial - lakeFloor))) /
    gravity;

  return (seconds: number) => {
    const age = Math.max(0, seconds - start);
    const flight = Math.min(age, airTime);
    const rest = Math.max(0, age - airTime);
    const slide = flight + 0.35 * (1 - Math.exp(-rest * 3));
    panel.position.set(
      origin + side * slide * (1 + slot * 0.55),
      initial + velocity * flight - 0.5 * gravity * flight ** 2,
      -8.5 - slide * (1.25 + 0.2 * slot),
    );
    const spin = T.MathUtils.smoothstep(flight, 0, airTime - 0.12);
    panel.rotation.set(
      (4.5 + 2 * slot) * Math.PI * spin,
      side * spin * Math.PI * 2,
      side * spin * (1 + slot),
    );

    if (age > airTime - 0.15) {
      const bottom = new T.Box3().setFromObject(panel, true).min.y;
      const bounce =
        0.45 * Math.max(0, Math.sin(rest * 8)) * Math.exp(-rest * 5);
      panel.position.y += Math.max(0, lakeFloor + 0.012 + bounce - bottom);
    }
  };
}

export function fracture(root: T.Group) {
  const panels = Array.from({ length: 8 }, (_, i) => fragment(root, i));
  return (t: number) => panels.forEach((sample) => sample(t));
}
