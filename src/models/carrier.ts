import * as T from "three";
import { joint, part, hull, box } from "./parts";

const steel = new T.MeshStandardMaterial({
  color: 0x303948,
  metalness: 0.56,
  roughness: 0.56,
});
const armor = new T.MeshStandardMaterial({ color: 0x989288, metalness: 0.35 });
const amber = new T.MeshStandardMaterial({
  emissive: 0xff530e,
  emissiveIntensity: 3,
});
const glass = new T.MeshStandardMaterial({
  emissive: 0x25bbff,
  emissiveIntensity: 2,
});

function battery(ship: T.Group, x: number) {
  const turret = joint(ship, "Battery" + x, [x, -2, -8]);
  part(turret, new T.CylinderGeometry(2, 2.6, 2, 12), steel);
  box(turret, armor, [0, 0, 1], [3.6, 2.4, 4], 0.4);
  for (const side of [-1, 1]) {
    box(turret, steel, [side, 0, 4], [0.72, 0.72, 5]);
    box(turret, amber, [side, 0, 6.5], [0.46, 0.46, 0.1]);
  }
  return turret;
}

export function carrier(root: T.Group) {
  const ship = joint(root, "Citadel", [0, 21, 0]);
  const spine = part(
    ship,
    hull([
      [-38, 5, 3, 1],
      [-29, 16, 10, 0],
      [15, 14, 9, 0],
      [36, 7, 4, 1],
    ]),
    steel,
  );
  spine.rotation.y = Math.PI / 2;
  for (let i = -4; i <= 4; i++) {
    const x = i * 6;
    box(ship, armor, [x, 3, 0], [5.7, 5, 14 - Math.abs(i)], 0.55);
    box(ship, steel, [x, 5, 0], [4, 2, 8], 0.3);
    for (const side of [-1, 1]) {
      box(ship, steel, [x, 0, side * 7], [5.9, 3, 3], 0.35);
      box(ship, i % 3 ? glass : amber, [x, 0, side * 8.51], [4.7, 0.22, 0.1]);
      box(ship, armor, [x, -3, side * 5], [5.4, 3, 4], 0.38);
    }
  }

  box(ship, steel, [-12, 8, 0], [7, 8, 6], 0.6);
  box(ship, armor, [-12, 12, 0], [12, 3, 8], 0.6);
  box(ship, glass, [-12, 12, -4], [10, 0.52, 0.1]);
  for (let i = 0; i < 5; i++)
    box(ship, steel, [-15 + i, 14, 1], [0.15, 4 + i, 0.15]);
  ship.traverse((node) => {
    node.castShadow = true;
    node.receiveShadow = true;
  });
  return { ship, guns: [battery(ship, -15), battery(ship, 15)] };
}

export function cockpit(camera: T.Camera) {
  const frame = joint(camera, "Canopy", [0, 0, 0]);
  for (const side of [-1, 1]) {
    box(frame, steel, [side * 0.42, 0, -1], [0.044, 1, 0.06]).rotation.z =
      side * 0.36;
    for (let i = 0; i < 6; i++)
      box(
        frame,
        glass,
        [side * 0.21, i * 0.035 - 0.09, -0.94],
        [i % 2 ? 0.02 : 0.04, 0.004, 0.005],
      );
  }
  box(frame, steel, [0, -0.35, -1], [1.6, 0.23, 0.25]);
  box(frame, glass, [0, -0.224, -1], [0.4, 0.005, 0.14]);
  part(frame, new T.TorusGeometry(0.046, 0.002, 6, 40), glass, [0, 0, -1]);
  return frame;
}
