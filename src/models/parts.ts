import * as T from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

type XYZ = [number, number, number];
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
