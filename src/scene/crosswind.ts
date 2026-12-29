import { fracture } from "./fracture";
import { lakeFloor, plumeTexture } from "./desert";
import * as T from "three";
import { carrier, cockpit } from "../models/carrier";
import { joint, part } from "../models/parts";
import { shotAt } from "./timeline";

const V = T.Vector3;
export const duration = 18;
export const shots = [
  "Approach",
  "Skim",
  "Battery",
  "Cockpit",
  "Barrel roll",
  "Salvo",
  "Underpass",
  "Impact",
  "Escape",
];
const starts = [0, 2.5, 4, 6, 8, 9.5, 11, 12.5, 16];
const glow = new T.MeshStandardMaterial({
  emissive: 0xff4106,
  emissiveIntensity: 5,
});
const smoke = new T.MeshStandardMaterial({
  color: 0x241e21,
  map: plumeTexture(),
  transparent: true,
  depthWrite: false,
  opacity: 0.89,
});
const ice = new T.MeshStandardMaterial({
  emissive: 0x22ceff,
  emissiveIntensity: 5,
});

function route(t: number) {
  const climb = T.MathUtils.smoothstep(t, 12, 17);
  return new V(
    6 * Math.sin(t * 1.6),
    2 + 2 * Math.cos(t * 1.25) + 26 * climb,
    (t - 12) * 25,
  );
}

function bolt(
  root: T.Group,
  index: number,
  start: number,
  end: number,
  from: T.Vector3,
  to: T.Vector3,
) {
  const beam = joint(root, "Bolt" + index, from.toArray());
  beam.lookAt(to);
  const outgoing = index >= 4;
  part(
    beam,
    new T.CylinderGeometry(0.1, 0.24, 6, 8).rotateX(Math.PI / 2),
    outgoing ? ice : glow,
  );
  const trail = part(
    beam,
    new T.CylinderGeometry(0.14, 0.02, 1, 8).rotateX(Math.PI / 2),
    outgoing ? ice : glow,
  );
  trail.name = "Trail" + index;
  return (t: number) => {
    const u = T.MathUtils.clamp((t - start) / (end - start), 0, 1);
    beam.position.lerpVectors(from, to, u);
    beam.scale.setScalar(t >= start && t < end ? 1 : 0.00001);
    trail.scale.z = 1 + u * 14;
    trail.position.z = -trail.scale.z / 2;
  };
}

function burst(root: T.Group, index: number, point: T.Vector3, time: number) {
  const group = joint(root, "Blast" + index, point.toArray());
  const clouds = Array.from({ length: 32 }, (_, i) => {
    const node = part(
      group,
      i % 3 ? new T.IcosahedronGeometry(0.32, 0) : new T.PlaneGeometry(7, 7),
      i % 3 ? glow : smoke,
    );
    if (i % 3) node.geometry.scale(0.17, 1.05, 0.17).rotateZ(i * 2.4);
    node.name = "Ejecta" + index + "_" + i;
    return node;
  });
  return (t: number, camera: T.Camera) => {
    clouds.forEach((node, i) => {
      const age = Math.max(0, t - time - (i % 5) * 0.055);
      const speed = 4 + (i % 7) * 2;
      const radius = speed * Math.log1p(age);
      const flame = i % 3 !== 0;
      if (!flame) node.quaternion.copy(camera.quaternion);
      const size = flame
        ? Math.max(0, 1.5 - age) *
          Math.min(age * 6, 1) *
          ((i % 4) + 0.6) *
          (i % 2 ? 0.32 : 1)
        : Math.min(age * 3, 5);
      node.scale.setScalar(Math.max(0.00001, size));
      node.position.set(
        radius * Math.cos(i * 2.4),
        radius * Math.sin(i * 2.4) + (flame ? -4 * age * age : age * 6),
        (-radius * (i % 4)) / 4,
      );
    });
  };
}

function impactDust(root: T.Group) {
  const material = new T.MeshStandardMaterial({
    color: 0xcba47c,
    map: plumeTexture(),
    opacity: 0.68,
    transparent: true,
    depthWrite: false,
  });
  const sheet = new T.PlaneGeometry(1, 1);
  const dust = Array.from({ length: 40 }, (_, i) => {
    const node = part(root, sheet, material);
    node.name = "Dust" + i;
    return node;
  });
  return (t: number, camera: T.Camera) => {
    dust.forEach((node, i) => {
      const progress = i / (dust.length - 1);
      const age = Math.max(0, t - 14.4 - progress * 1.42);
      const drift = Math.sqrt(age) * (5 + Math.sin(i) * 3);
      const scale = Math.min(1, age * 3);
      node.position.set(
        31 - progress * 61 + drift * 0.45,
        lakeFloor + age * 1.6,
        (i % 2 ? 1 : -1) * (6 + drift),
      );
      node.scale.setScalar(0.00001 + scale * (14 + drift));
      node.quaternion.copy(camera.quaternion);
      node.rotateZ(i + age * 0.25);
    });
  };
}

function direct(camera: T.Camera, t: number, craft: T.Group, ship: T.Group) {
  const p = craft.position;
  const shot = shotAt(starts, t);
  const target = p.clone();
  const eye = p.clone();

  switch (shot) {
    case 0:
      eye.add(new V(14 - t * 3, 9 - t * 2, 19));
      break;
    case 1:
      eye.set(-17, 1.7, -224);
      target.z += 1.4;
      break;
    case 2:
      eye.set(-25 + (t - 4) * 4, 23, -19 - t);
      target.set(-15, 19, -9);
      break;

    case 3:
      eye.add(new V(0, 1.6, 4));
      target.set(0, 14, 0);
      break;
    case 4:
      eye.add(new V(4 - 3 * (t - 8), 4.8 - (t - 8), -18));
      target.y += 1.1;
      break;
    case 5:
      eye.add(new V(8, 5, -16));
      target.add(new V(-2, 3, 7));
      break;

    case 6:
      eye.set(17, 3, 14);
      target.z += 1.6;
      break;
    case 7:
      eye.set(38 - (t - 12) * 6, 14 - (t - 12) * 2.6, -69);
      target.copy(ship.position);
      const shock = Math.max(0, t - 14.43);
      target.y += 1.4 * Math.sin(shock * 24) * Math.exp(-shock * 3.2);
      target.x += 2 * Math.sin((t - 12.5) * 1.5);
      break;
    default:
      eye.add(new V(-9 - (t - 16) * 4, 3 + (t - 16) * 2, 18));
      target.y -= 2;
  }

  camera.position.copy(eye);
  camera.lookAt(target);
  if (shot === 3 || shot === 4) camera.rotateZ(0.19 * Math.sin(t * 5));
  return shot;
}

function descent(ship: T.Group, guns: T.Group[]) {
  const bounds = new T.Box3();
  return (time: number) => {
    const elapsed = Math.max(0, time - 12);
    const roll = T.MathUtils.smoothstep(elapsed, 0, 2.4);
    const settle = T.MathUtils.smoothstep(elapsed, 2.55, 3.9);
    ship.rotation.z = -0.39 * roll * (1 - settle);
    ship.position.y = 21 - 2.6 * elapsed ** 2;
    for (const gun of guns) {
      gun.lookAt(route(Math.min(time, 10) + 1.2));
    }

    // Leave a centimetre for interpolation between baked orientations.
    if (elapsed > 0) {
      const bottom = bounds.setFromObject(ship, true).min.y;
      ship.position.y += Math.max(0, lakeFloor + 0.01 - bottom);
    }
  };
}

export function crosswind(fighter: T.Group) {
  const root = new T.Group();
  root.name = "Crosswind";
  root.add(fighter);
  const camera = new T.PerspectiveCamera(40, 16 / 9, 0.05, 500);
  camera.name = "Director";
  root.add(camera);
  const hud = cockpit(camera);
  const { ship, guns } = carrier(root);
  const drop = descent(ship, guns);
  const effects = [
    fracture(root),
    impactDust(root),
    burst(root, 0, new V(-15, 19, -9), 10.8),
    burst(root, 1, new V(15, 19, -9), 11.1),
    burst(root, 2, new V(0, 19, -7), 13),
    burst(root, 3, new V(20, -1, -7), 14.3),
    burst(root, 4, new V(-22, 7, -7), 15),
  ];
  for (let i = 0; i < 4; i++) {
    const t = 5.2 + i * 0.94;
    effects.push(
      bolt(
        root,
        i,
        t,
        t + 1.2,
        new V(i % 2 ? 15 : -15, 19, -8),
        route(t + 1.2).add(new V(3, 3, 0)),
      ),
    );
  }
  for (const side of [-1, 1]) {
    const t = 9.75 + side * 0.15;
    effects.push(
      bolt(
        root,
        5 + side,
        t,
        t + 1.2,
        route(t).add(new V(side * 2, 0, 0)),
        new V(side * 15, 19, -9),
      ),
    );
  }

  function sample(t: number) {
    fighter.position.copy(route(t));
    fighter.lookAt(route(t + 0.01));
    fighter.rotateZ(
      0.45 * Math.sin(1.6 * t) +
        Math.PI * 2 * T.MathUtils.smoothstep(t, 8, 9.5),
    );
    drop(t);
    const shot = direct(camera, t, fighter, ship);
    for (const effect of effects) effect(t, camera);
    hud.scale.setScalar(shot === 3 ? 1 : 0.00001);
    return shots[shot];
  }
  return { root, camera, fighter, ship, sample };
}
