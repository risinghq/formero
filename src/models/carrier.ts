import { hull } from "@risinghq/ui/space";
import * as T from "three";
import { box, joint, part } from "./parts";
import { clad } from "./skin";

const steel = new T.MeshStandardMaterial({
  color: 0x303948,
  metalness: 0.56,
  roughness: 0.56,
});
const armor = new T.MeshStandardMaterial({ color: 0x989288, metalness: 0.35 });
const amber = new T.MeshStandardMaterial({
  emissive: 0xff530e,
  emissiveIntensity: 1.1,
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
    const barrel = joint(turret, "Barrel" + x + "_" + side, [side, 0, 3]);
    const tube = (
      radius: number,
      length: number,
      z: number,
      finish = steel,
    ) => {
      const cylinder = new T.CylinderGeometry(radius, radius, length, 24);
      part(barrel, cylinder.rotateX(Math.PI / 2), finish, [0, 0, z]);
    };
    tube(0.31, 3.6, 1.7);
    tube(0.57, 1.4, 0.35, armor);
    tube(0.39, 0.54, 3.3);
    tube(0.26, 0.02, 3.58, amber);
    for (let ring = 0; ring < 6; ring++)
      tube(0.42, 0.09, 1.12 + ring * 0.19, armor);
    box(barrel, steel, [0, 0.46, 1.35], [0.21, 0.14, 2.8]);
    box(turret, steel, [side, 1.25, 1.35], [1.1, 0.3, 2.3], 0.08);
    for (let i = 0; i < 6; i++)
      box(turret, armor, [side, 1.42, 0.6 + i * 0.28], [0.9, 0.09, 0.1]);
  }
  return turret;
}

function deck(ship: T.Group, x: number) {
  const offset = Math.sin(x * 43) * 1.5;
  box(ship, armor, [x + offset, 6.28, 0], [2.4, 0.65, 4.8], 0.14);
  for (let i = -3; i <= 3; i++) {
    box(ship, steel, [x + offset, 6.64, i * 0.55], [1.9, 0.12, 0.21], 0.035);
  }
  for (const side of [-1, 1]) {
    box(ship, steel, [x - 2.5, 4.4, side * 5.8], [0.55, 2.7, 1.6], 0.1);
    box(ship, armor, [x - 2.5, 0.1, side * 8.6], [0.38, 3.6, 0.45], 0.06);
    box(ship, steel, [x, 1.68, side * 7.4], [4.9, 0.2, 0.35], 0.08);
  }
}

export function breakawayPanel(root: T.Group, index: number) {
  const panel = joint(root, "Shield" + index, [0, 0, 0]);
  const shell = box(panel, armor, [0, 0, 0], [2.55, 1.28, 0.21], 0.09);
  clad(shell);
  for (const side of [-1, 1]) {
    box(panel, steel, [side * 0.99, 0, -0.14], [0.16, 1.2, 0.11]);
    box(panel, steel, [0, side * 0.46, -0.12], [1.78, 0.08, 0.09]);
  }
  for (let i = -2; i <= 2; i++) {
    box(panel, steel, [i * 0.31, 0, -0.12], [0.15, 0.49, 0.1]).rotation.z =
      -0.35;
  }
  panel.traverse((node) => {
    node.castShadow = true;
    node.receiveShadow = true;
  });
  return panel;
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
    deck(ship, x);
    box(ship, armor, [x, 3, 0], [5.7, 5, 14 - Math.abs(i)], 0.55);
    box(ship, steel, [x, 5, 0], [4, 2, 8], 0.3);
    for (const side of [-1, 1]) {
      box(ship, steel, [x, 0, side * 7], [5.9, 3, 3], 0.35);
      box(ship, i % 3 ? glass : amber, [x, 0, side * 8.51], [4.7, 0.085, 0.1]);
      box(ship, armor, [x, -3, side * 5], [5.4, 3, 4], 0.38);
    }
  }

  box(ship, steel, [-12, 8, 0], [7, 8, 6], 0.6);
  box(ship, armor, [-12, 12, 0], [12, 3, 8], 0.6);
  box(ship, glass, [-12, 12, -4], [10, 0.52, 0.1]);
  for (let i = 0; i < 5; i++)
    box(ship, steel, [-15 + i, 14, 1], [0.15, 4 + i, 0.15]);
  const guns = [battery(ship, -15), battery(ship, 15)];
  ship.traverse((node) => {
    if (
      node instanceof T.Mesh &&
      (node.material === armor || node.material === steel)
    )
      clad(node);
    node.castShadow = true;
    node.receiveShadow = true;
  });
  return { ship, guns };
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
  for (const side of [-1, 1]) {
    const bank = joint(frame, "Instruments" + side, [
      side * 0.28,
      -0.246,
      -0.88,
    ]);
    bank.rotation.z = side * 0.14;
    box(bank, steel, [0, 0, 0], [0.26, 0.15, 0.12], 0.015);
    box(bank, glass, [0, 0.018, 0.061], [0.19, 0.037, 0.003], 0.001);
    for (let i = -3; i <= 3; i++) {
      box(
        bank,
        i === 2 ? amber : steel,
        [i * 0.029, -0.026, 0.064],
        [0.017, 0.016, 0.01],
        0.002,
      );
    }
  }
  part(frame, new T.TorusGeometry(0.046, 0.002, 6, 40), glass, [0, 0, -1]);
  return frame;
}
