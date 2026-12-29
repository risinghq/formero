import * as T from "three";

const period = 240;
const tau = 2 * Math.PI;

// All waves repeat after one tile so the ground loops with the eight-second clip.
function elevation(x: number, z: number) {
  const v = (z * tau) / period;
  const ridge = Math.sin(0.17 * x + 4 * v + 0.7 * Math.cos(6 * v));
  const dunes =
    1.9 * ridge +
    0.64 * Math.sin(0.38 * x + 9 * v) +
    0.23 * Math.cos(1.5 * x + 18 * v);
  const bank = Math.max(0, Math.abs(x) - 17);
  const wall =
    Math.min(14, bank * 0.66) * (1 + 0.36 * Math.sin(3 * v + x * 0.08));
  return dunes + wall + 0.4 * Math.sin(0.59 * x + 11 * v);
}

function sand() {
  const geometry = new T.PlaneGeometry(260, period, 220, 240).rotateX(
    -Math.PI / 2,
  );
  const position = geometry.attributes.position;
  const colors = [];
  for (let i = 0; i < position.count; i++) {
    const x = position.getX(i),
      z = position.getZ(i);
    const y = elevation(x, z);
    position.setY(i, y);
    const tone = new T.Color("#b96a39").lerp(
      new T.Color("#f6c48c"),
      0.38 + 0.24 * Math.sin(y * 1.4 + x * 0.21),
    );
    colors.push(...tone.toArray());
  }
  geometry.setAttribute("color", new T.Float32BufferAttribute(colors, 3));
  geometry.computeVertexNormals();
  const material = new T.MeshStandardMaterial({
    vertexColors: true,
    flatShading: true,
    roughness: 1,
  });
  return new T.Mesh(geometry, material);
}

function outcrops() {
  const rock = new T.DodecahedronGeometry(1, 0);
  const material = new T.MeshStandardMaterial({
    color: "#874126",
    flatShading: true,
  });
  const field = new T.InstancedMesh(rock, material, 460);
  const pose = new T.Object3D();
  for (let i = 0; i < field.count; i++) {
    const x = (i % 2 ? 1 : -1) * (12 + Math.abs(Math.sin(i * 78.2)) * 45);
    const z = ((i * 71.34) % period) - period / 2;
    const size =
      (Math.abs(x) - 10) * (0.08 + 0.17 * Math.abs(Math.sin(i * 22)));
    pose.position.set(x, elevation(x, z) - 0.6, z);
    pose.rotation.set(0.2 * Math.sin(i), i, 0.2 * Math.cos(i));
    pose.scale.set(size, size * (1.6 + Math.cos(i)), size * 1.2);
    pose.updateMatrix();
    field.setMatrixAt(i, pose.matrix);
  }
  return field;
}

export function desert(scene: T.Scene) {
  const world = new T.Group();
  const tile = new T.Group();
  tile.add(sand(), outcrops());
  for (const index of [-1, 0, 1]) {
    const copy = tile.clone();
    copy.position.z = index * period;
    world.add(copy);
  }

  const sun = new T.DirectionalLight("#ffdbaf", 3.2);
  sun.position.set(-12, 6, 4);
  world.add(sun);
  scene.add(world);
  const haze = new T.FogExp2("#f7cea1", 0.016);
  function move(seconds: number, visible: boolean) {
    world.visible = visible;
    world.position.set(0, -8, (-period * seconds) / 8);
    scene.fog = visible ? haze : null;
    scene.environmentIntensity = visible ? 0.48 : 1;
  }
  return move;
}

export function track(
  camera: T.PerspectiveCamera,
  seconds: number,
  span: number,
) {
  const angle = (seconds * Math.PI) / 4;
  const azimuth = 1.48 - 1.02 * Math.cos(angle);
  const radius =
    Math.max(16.2, 22 / camera.aspect) * Math.max(1, span) +
    0.65 * Math.cos(angle * 2);
  camera.position.set(
    radius * Math.sin(azimuth),
    2.4 + 2 * Math.sin(angle),
    radius * Math.cos(azimuth),
  );
  camera.lookAt(0, 0.12, 0);
  camera.updateMatrixWorld();
}
