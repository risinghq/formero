import * as T from "three";
import { joint, part } from "../models/parts";
import { lakeFloor, plumeTexture } from "./desert";
import { fps } from "./timeline";

// The nose, forward armor and stern take the load in turn as the hull rolls flat.
const contacts = [
  { frame: 345, x: 33, width: 3 },
  { frame: 365, x: 25, width: 4 },
  { frame: 380, x: -29, width: 6 },
];

function spray(root: T.Group, index: number) {
  const { frame, x, width } = contacts[index];
  const grit = new T.MeshStandardMaterial({ color: 0x70432a, roughness: 0.94 });
  const slag = new T.MeshStandardMaterial({
    emissive: 0xff680d,
    emissiveIntensity: 12,
  });
  const chips = new T.IcosahedronGeometry(1, 0).scale(1, 0.52, 0.7);
  const streak = new T.OctahedronGeometry(1).scale(1, 0.09, 0.09);

  let seed = 172 + index;
  const random = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 2 ** 32;
  };

  const particles = Array.from({ length: 72 }, (_, i) => {
    const hot = i % 3 === 0;
    const node = part(root, hot ? streak : chips, hot ? slag : grit);
    node.name = "Spall" + index + "_" + i;

    const origin = x + (random() - 0.5) * width;
    const speed = (hot ? 14 : 4) * random();
    const rise = 2 + random() * 8;
    const radius = 0.05 + random() ** 3 * 0.36;
    const delay = random() * 0.16;
    const direction = origin > 0 ? 1 : -1;
    const depth = 2 + random() * 3;

    return (time: number) => {
      const age = Math.max(0, time - frame / fps - delay);
      const flight = Math.min(age, (2 * rise) / 9.81);
      const height = Math.max(0, flight * (rise - 4.905 * flight));
      const size = hot ? 0.68 * Math.max(0, 1 - age / 0.62) : radius;

      node.scale.setScalar(age > 0 ? Math.max(0.00001, size) : 0.00001);
      node.position.set(
        origin + direction * speed * flight,
        lakeFloor + Math.max(0.001, size) + height,
        -6 - depth * flight,
      );
      node.rotation.z = hot
        ? Math.atan2(rise - 9.81 * flight, direction * speed)
        : i + flight * 9;
      node.rotation.y = hot ? direction * 0.25 : flight * 5;
    };
  });
  return (time: number) => particles.forEach((sample) => sample(time));
}

function rupture(ship: T.Group, index: number) {
  const { frame, x } = contacts[index];
  const seam = joint(ship, "Rupture" + index, [x > 0 ? 24 : -24, -2.85, -7.02]);
  const burned = new T.MeshStandardMaterial({ color: 0x211b1a, roughness: 1 });
  const molten = new T.MeshStandardMaterial({
    emissive: 0xff3706,
    emissiveIntensity: 6,
  });

  for (let i = 0; i < 17; i++) {
    const offset = Math.sin(i * 4.1) * 0.42;
    const edge = new T.OctahedronGeometry(1).scale(
      0.56,
      0.28 + 0.15 * Math.cos(i),
      0.18,
    );
    part(seam, edge, burned, [i * 0.26 - 2, offset, 0]).rotation.z = i;
    if (i % 3 !== 0)
      part(seam, edge, molten, [i * 0.26 - 2, offset, -0.18]).scale.set(
        0.6,
        0.26,
        0.45,
      );
  }
  return (time: number) =>
    seam.scale.setScalar(
      T.MathUtils.clamp((time - frame / fps) * 5, 0.00001, 1),
    );
}

export function impact(root: T.Group, ship: T.Group) {
  const damage = [rupture(ship, 1), rupture(ship, 2)];
  const sprays = contacts.map((_, i) => spray(root, i));
  const sand = new T.MeshStandardMaterial({
    color: 0xe4b583,
    map: plumeTexture(),
    transparent: true,
    opacity: 0.86,
    depthWrite: false,
    side: T.DoubleSide,
  });
  const sheet = new T.PlaneGeometry(1, 1);

  const clouds = Array.from({ length: 60 }, (_, i) => {
    const node = part(root, sheet, sand);
    node.name = "Dust" + i;
    const { frame, x, width } = contacts[i % contacts.length];

    return (time: number, camera: T.Camera) => {
      const age = Math.max(0, time - frame / fps - (i % 11) * 0.024);
      const drift = Math.sqrt(age) * (3 + Math.cos(i) * 2);
      node.position.set(
        x + width * Math.sin(i * 41) + Math.sign(x) * drift,
        lakeFloor + age * (2 + Math.sin(i) * 1.5),
        (i % 4 ? -1 : 1) * (5 + drift),
      );

      node.scale.setScalar(0.00001 + Math.min(1, age * 4) * (8 + drift * 2));
      node.quaternion.copy(camera.quaternion);
      node.rotateZ(i + age * 0.25);
    };
  });

  return (time: number, camera: T.Camera) => {
    for (const sample of damage) sample(time);
    for (const sample of sprays) sample(time);
    for (const sample of clouds) sample(time, camera);
  };
}
