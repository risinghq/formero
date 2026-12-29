import * as T from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";

type XYZ = [number, number, number];
type Station = [z: number, width: number, height: number, centerY: number];
type Surface = T.MeshStandardMaterial;

export function joint(parent: T.Object3D, name: string, at: XYZ) {
  const pivot = new T.Group();
  pivot.name = name;
  pivot.position.set(...at);
  parent.add(pivot);
  return pivot;
}

export function part(
  parent: T.Object3D,
  geometry: T.BufferGeometry,
  finish: Surface,
  at: XYZ = [0, 0, 0],
) {
  const mesh = new T.Mesh(geometry, finish);
  mesh.position.set(...at);
  parent.add(mesh);
  return mesh;
}

export function box(
  parent: T.Object3D,
  finish: Surface,
  at: XYZ,
  size: XYZ,
  radius = 0.025,
) {
  return part(parent, new RoundedBoxGeometry(...size, 1, radius), finish, at);
}

// Stations run aft to nose along +Z. The section is a chamfered rectangle.
export function hull(stations: Station[]) {
  const section = [
    [-0.68, -1],
    [0.68, -1],
    [1, -0.46],
    [1, 0.42],
    [0.69, 1],
    [-0.69, 1],
    [-1, 0.42],
    [-1, -0.46],
  ];
  const positions: number[] = [];
  const indices: number[] = [];
  if (stations.length < 2) throw Error("A hull needs two or more stations");
  stations.forEach(([z, width, height, y], row) => {
    if (
      ![z, width, height, y].every(Number.isFinite) ||
      width <= 0 ||
      height <= 0 ||
      (row && z <= stations[row - 1][0])
    )
      throw Error("Check station dimensions and order");
    for (const [u, v] of section)
      positions.push((u * width) / 2, y + (v * height) / 2, z);
    if (!row) return;
    const offset = (row - 1) * section.length;
    for (let i = 0; i < section.length; i++) {
      const a = offset + i,
        b = offset + ((i + 1) % section.length);
      const stride = section.length;
      indices.push(a, b, b + stride, a, b + stride, a + stride);
    }
  });

  const last = positions.length / 3 - section.length;
  for (let i = 1; i < section.length - 1; i++)
    indices.push(0, i + 1, i, last, last + i, last + i + 1);
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  const flat = geometry.toNonIndexed();
  flat.computeVertexNormals();
  return flat;
}

export function plate(
  outline: [number, number][],
  thickness: number,
  bevel = 0.018,
) {
  const shape = new T.Shape(outline.map(([x, z]) => new T.Vector2(x, -z)));
  const solid = new T.ExtrudeGeometry(shape, {
    depth: thickness,
    bevelSegments: 2,
    bevelSize: bevel,
    bevelThickness: bevel,
  });
  return solid.rotateX(-Math.PI / 2).translate(0, -thickness / 2, 0);
}

export function turn(
  target: T.Object3D,
  axis: "x" | "y" | "z",
  keys: [number, number][],
) {
  const direction = new T.Vector3();
  direction[axis] = 1;
  const samples = keys.flatMap(([, degrees]) =>
    new T.Quaternion()
      .setFromAxisAngle(direction, T.MathUtils.degToRad(degrees))
      .toArray(),
  );
  return new T.QuaternionKeyframeTrack(
    target.name + ".quaternion",
    keys.map(([time]) => time),
    samples,
  );
}

export async function binary(
  asset: T.Object3D,
  animations: T.AnimationClip[] = [],
) {
  const result = await new GLTFExporter().parseAsync(asset, {
    binary: true,
    animations,
  });
  if (!(result instanceof ArrayBuffer))
    throw Error("GLB export did not produce binary data");
  return result;
}
