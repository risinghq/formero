import { clip, hull, plate, slide, turn } from "@risinghq/ui/space";
import * as T from "three";
import { box, joint, part } from "./parts";
import { clad } from "./skin";

const plateBevel = 0.018;

function finish(
  color: string,
  metalness = 0.45,
  roughness = 0.38,
  emissive = "#000000",
) {
  return new T.MeshStandardMaterial({ color, metalness, roughness, emissive });
}

const graphite = finish("#262935", 0.68);
const ceramic = finish("#d5c5a8", 0.28);
const steel = finish("#797979", 0.82, 0.29);
const windowGlass = finish("#0a2632", 0.53, 0.12);
const light = finish("#a9ffff", 0.1, 0.28, "#41d8ff");
const dark = finish("#0b0d11", 0.25);
type Paint = ReturnType<typeof finish>;
type Side = 1 | -1;

function fuselage(body: T.Group, paint: Paint) {
  part(
    body,
    hull([
      [-3.8, 1.2, 0.66, 0.04],
      [-2.7, 1.85, 1.08, 0],
      [-0.3, 2.12, 1.32, 0],
      [1.8, 1.58, 1.1, -0.05],
      [3.65, 0.76, 0.56, -0.17],
      [4.25, 0.23, 0.22, -0.21],
    ]),
    ceramic,
  );
  part(
    body,
    hull([
      [-3.85, 0.98, 0.4, -0.16],
      [-2, 1.6, 0.67, -0.31],
      [0.4, 1.7, 0.68, -0.42],
      [3.64, 0.6, 0.24, -0.37],
    ]),
    graphite,
  );
  part(
    body,
    hull([
      [-3.83, 0.74, 0.2, 0.4],
      [-1.25, 1.15, 0.37, 0.63],
      [0.24, 1.15, 0.38, 0.64],
      [2.6, 0.56, 0.18, 0.27],
    ]),
    graphite,
  );
  part(
    body,
    hull([
      [-0.64, 1.16, 0.4, 0.69],
      [0.24, 1.17, 0.68, 0.8],
      [1.16, 1, 0.59, 0.74],
      [2.72, 0.43, 0.18, 0.29],
    ]),
    windowGlass,
  );
  part(
    body,
    hull([
      [0.14, 1.21, 0.71, 0.8],
      [0.23, 1.21, 0.72, 0.8],
    ]),
    steel,
  );
  part(
    body,
    hull([
      [1.09, 1.05, 0.63, 0.75],
      [1.16, 1.05, 0.63, 0.74],
    ]),
    graphite,
  );
  part(
    body,
    hull([
      [2.7, 0.39, 0.12, 0.22],
      [3.67, 0.23, 0.09, 0.08],
      [4.18, 0.12, 0.07, -0.086],
    ]),
    paint,
  );
  for (let row = 0; row < 8; row++) {
    box(
      body,
      steel,
      [0, 0.787 - row * 0.038, -1.46 - row * 0.25],
      [0.64, 0.046, 0.095],
    );
  }
  for (const side of [-1, 1]) {
    const rail = box(
      body,
      graphite,
      [side * 0.634, 0.409, 1.37],
      [0.078, 0.075, 2.53],
    );
    rail.rotation.set(0.19, -side * 0.155, 0);
    const slit = box(
      body,
      light,
      [side * 0.35, -0.154, 3.68],
      [0.044, 0.076, 0.49],
    );
    slit.rotation.y = -side * 0.356;
  }
}

function disk(
  parent: T.Group,
  material: Paint,
  radius: number,
  length: number,
  z: number,
) {
  const mesh = part(
    parent,
    new T.CylinderGeometry(radius, radius, length, 32),
    material,
    [0, 0, z],
  );
  mesh.rotation.x = Math.PI / 2;
  return mesh;
}

function turbine(parent: T.Group, side: Side, paint: Paint) {
  const pod = joint(parent, "Engine" + side, [side * 1.43, 0, -1.1]);
  part(
    pod,
    hull([
      [-2.54, 0.92, 0.89, 0],
      [-2.18, 1.18, 1.2, 0],
      [-0.4, 1.27, 1.35, 0],
      [1.35, 1.07, 1.06, 0],
    ]),
    graphite,
  );
  part(
    pod,
    hull([
      [-2.17, 1.23, 0.65, 0.31],
      [-0.42, 1.3, 0.71, 0.34],
      [1.28, 1.13, 0.55, 0.28],
    ]),
    ceramic,
  );
  part(
    pod,
    hull([
      [0.78, 1.21, 0.63, 0.29],
      [1.05, 1.19, 0.6, 0.29],
    ]),
    paint,
  );
  for (let row = 0; row < 7; row++) {
    const z = -1.76 + row * 0.17;
    const louver = box(
      pod,
      steel,
      [0, 0.68 + row * 0.005, z],
      [0.73, 0.06, 0.09],
      0.012,
    );
    louver.rotation.x = 0.38;
  }
  box(pod, paint, [side * 0.61, 0.12, -0.88], [0.08, 0.17, 1.96], 0.025);
  disk(pod, dark, 0.52, 0.12, 1.4);
  part(pod, new T.TorusGeometry(0.48, 0.066, 8, 40), steel, [0, 0, 1.48]);
  const fan = joint(pod, "Intake" + side, [0, 0, 1.475]);
  for (let blade = 0; blade < 14; blade++) {
    const spoke = joint(fan, "Blade" + side + "_" + blade, [0, 0, 0]);
    spoke.rotation.z = (blade * Math.PI) / 7;
    box(spoke, steel, [0, 0.282, 0], [0.071, 0.304, 0.025], 0.008).rotation.y =
      0.55;
  }
  disk(fan, graphite, 0.15, 0.12, 0.066);
  disk(fan, paint, 0.08, 0.025, 0.134);
  disk(pod, steel, 0.48, 0.44, -2.7);
  disk(pod, dark, 0.43, 0.06, -2.94);
  part(pod, new T.TorusGeometry(0.302, 0.042, 8, 32), light, [0, 0, -2.982]);
  for (let i = 0; i < 12; i++) {
    const angle = (i * Math.PI) / 6;
    box(
      pod,
      graphite,
      [0.475 * Math.cos(angle), 0.475 * Math.sin(angle), -2.78],
      [0.056, 0.206, 0.44],
    ).rotation.z = angle;
  }
  return fan;
}

function wing(parent: T.Group, side: Side, paint: Paint, span: number) {
  const pivot = joint(parent, "Sweep" + side, [side * 1.8, 0.08, -0.87]);
  const panel = joint(pivot, "Panel" + side, [0, 0, 0]);
  panel.scale.x = side * span;
  part(
    panel,
    plate(
      [
        [-0.23, 0.82],
        [0.44, 0.77],
        [3.65, -0.61],
        [3.52, -1.24],
        [0.38, -1.35],
        [-0.23, -1.24],
      ],
      0.19,
      plateBevel,
    ),
    graphite,
  );
  part(
    panel,
    plate(
      [
        [0, 0.75],
        [0.44, 0.7],
        [2.98, -0.4],
        [2.89, -0.98],
        [0.16, -1.09],
      ],
      0.06,
      plateBevel,
    ),
    ceramic,
    [0, 0.136, 0],
  );
  part(
    panel,
    plate(
      [
        [2.66, -0.29],
        [2.91, -0.397],
        [2.8, -0.95],
        [2.56, -0.96],
      ],
      0.012,
      0.006,
    ),
    paint,
    [0, 0.194, 0],
  );
  part(
    panel,
    plate(
      [
        [3.09, -0.45],
        [3.56, -0.65],
        [3.46, -1.17],
        [2.99, -1.19],
      ],
      0.045,
      plateBevel,
    ),
    paint,
    [0, 0.13, 0],
  );
  for (let i = 0; i < 3; i++) {
    box(
      panel,
      steel,
      [0.73 + i * 0.89, 0.123, -1.222 + i * 0.035],
      [0.84, 0.063, 0.181],
    ).rotation.y = -0.04;
  }
  for (let i = 0; i < 5; i++)
    box(
      panel,
      graphite,
      [0.58 + i * 0.116, 0.192, -0.49],
      [0.047, 0.024, 0.63],
    ).rotation.y = 0.19;
  box(panel, light, [3.589, 0.011, -0.912], [0.057, 0.069, 0.4]).rotation.y =
    0.19;
  return pivot;
}

function rudder(body: T.Group, side: Side, paint: Paint) {
  const fin = joint(body, "Fin" + side, [side * 1.41, 0.48, -2.78]);
  fin.rotation.z = side * 1.18;
  part(
    fin,
    plate(
      [
        [0, 1.31],
        [side * 1.34, -0.42],
        [side * 1.28, -1.1],
        [0, -0.47],
      ],
      0.1,
      plateBevel,
    ),
    ceramic,
  );
  part(
    fin,
    plate(
      [
        [side * 1.04, -0.09],
        [side * 1.32, -0.45],
        [side * 1.26, -1.06],
        [side * 0.99, -0.92],
      ],
      0.12,
      plateBevel,
    ),
    paint,
  );
}

export interface Aircraft {
  span: number;
  sweep: number;
  color: string;
}

export function kestrel({ span, sweep, color }: Aircraft) {
  const root = new T.Group();
  root.name = "Kestrel";
  const body = joint(root, "Airframe", [0, 0, 0]);
  const paint = finish(color, 0.26);
  fuselage(body, paint);
  const tracks: T.KeyframeTrack[] = [];
  for (const side of [-1, 1] as const) {
    const blade = turbine(body, side, paint);
    const hinge = wing(body, side, paint, span);
    rudder(body, side, paint);
    tracks.push(
      turn(hinge, "y", [
        [0, 0],
        [1, 0],
        [2.7, side * sweep],
        [5, side * sweep],
        [7, 0],
        [8, 0],
      ]),
    );
    tracks.push(
      turn(
        blade,
        "z",
        Array.from({ length: 97 }, (_, i) => [i / 12, side * i * 90]),
      ),
    );
  }

  tracks.push(
    turn(body, "z", [
      [0, 0],
      [1, 0],
      [3, -24],
      [4, -14],
      [5.6, 18],
      [7, 0],
      [8, 0],
    ]),
  );
  tracks.push(
    slide(body, [
      [0, [0, 0, 0]],
      [1, [0, 0.08, 0]],
      [3, [0, 0.47, 0]],
      [5, [0, 0.29, 0]],
      [7, [0, 0.08, 0]],
      [8, [0, 0, 0]],
    ]),
  );

  // Each preview owns its materials. Wireframe edits must stay out of exports.
  const finishes = new Map<Paint, Paint>();
  root.traverse((node) => {
    if (!(node instanceof T.Mesh)) return;
    const material = node.material as Paint;
    if (!finishes.has(material)) finishes.set(material, material.clone());
    node.material = finishes.get(material)!;
    if (material === ceramic || material === paint) clad(node);
    node.castShadow = true;
    node.receiveShadow = true;
  });
  return { root, clip: clip("Flyby", tracks) };
}
