import * as T from "three";

export const lakeFloor = -8;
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
  const shore = Math.max(Math.abs(x) - 42, Math.abs(z) - 18);
  return (
    (dunes + wall + 0.4 * Math.sin(0.59 * x + 11 * v)) *
    T.MathUtils.smoothstep(shore, 0, 18)
  );
}

export function sand() {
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
    const tone = new T.Color("#764934").lerp(
      new T.Color("#c99a70"),
      0.38 + 0.24 * Math.sin(y * 1.4 + x * 0.21),
    );
    colors.push(...tone.toArray());
  }
  geometry.setAttribute("color", new T.Float32BufferAttribute(colors, 3));
  geometry.computeVertexNormals();
  const material = new T.MeshStandardMaterial({
    vertexColors: true,
    flatShading: false,
    roughness: 1,
  });
  material.name = "Sandstone";
  const terrain = new T.Mesh(geometry, material);
  terrain.receiveShadow = true;
  return terrain;
}

function outcrops() {
  const rock = new T.IcosahedronGeometry(1, 3);
  const points = rock.attributes.position;
  for (let i = 0; i < points.count; i++) {
    const x = points.getX(i),
      y = points.getY(i),
      z = points.getZ(i);
    const strata =
      1 + 0.08 * Math.sin(21 * y + x) + 0.035 * Math.sin(42 * y + z);
    const block = (n: number) => Math.sign(n) * Math.pow(Math.abs(n), 0.6);
    points.setXYZ(i, block(x) * strata, block(y), block(z) * strata);
  }
  rock.computeVertexNormals();
  const material = new T.MeshStandardMaterial({
    color: "#694032",
    flatShading: true,
  });
  const field = new T.InstancedMesh(rock, material, 240);
  const pose = new T.Object3D();
  for (let i = 0; i < field.count; i++) {
    const x = (i % 2 ? 1 : -1) * (12 + Math.abs(Math.sin(i * 78.2)) * 45);
    let z = ((i * 71.34) % period) - period / 2;
    if (Math.abs(z) < 34) z += z < 0 ? -34 : 34;
    const size =
      (Math.abs(x) - 10) * (0.08 + 0.17 * Math.abs(Math.sin(i * 22)));
    pose.position.set(x, elevation(x, z) - 0.6, z);
    pose.rotation.set(0.2 * Math.sin(i), i, 0.2 * Math.cos(i));
    pose.scale.set(size, size * (1.6 + Math.cos(i)), size * 1.2);
    pose.updateMatrix();
    field.setMatrixAt(i, pose.matrix);
  }
  field.receiveShadow = true;
  field.castShadow = true;
  field.receiveShadow = true;
  return field;
}

export function plumeTexture() {
  const size = 64;
  const pixels = new Uint8Array(size * size * 4);
  for (let i = 0; i < pixels.length; i += 4) {
    const x = ((i / 4) % size) - 32,
      y = Math.floor(i / 4 / size) - 32;
    const eddy =
      Math.sin(x * 0.63 + y * 0.21) +
      Math.cos(y * 0.49 - x * 0.27) +
      0.45 * Math.sin(x * 1.6 + y);
    const density = Math.exp(-(x * x + y * y) / 150) * (0.63 + 0.14 * eddy);
    pixels.set([255, 255, 255, Math.round(255 * density)], i);
  }
  const puff = new T.DataTexture(pixels, size, size);
  puff.magFilter = T.LinearFilter;
  puff.needsUpdate = true;

  return puff;
}

function dust() {
  const centers = [];
  for (let i = 0; i < 260; i++) {
    const x = 33 * Math.sin(i * 41.8);
    const z = ((i * 17.37) % period) - period / 2;
    const y = elevation(x, z) + 2.4 + 1.9 * Math.cos(i * 8);
    centers.push(x, y, z);
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.Float32BufferAttribute(centers, 3));
  const material = new T.PointsMaterial({
    map: plumeTexture(),
    color: "#ffcea0",
    opacity: 0.32,
    size: 15,
    transparent: true,
    depthWrite: false,
  });
  return new T.Points(geometry, material);
}

function sunlight() {
  const sun = new T.DirectionalLight("#ffdfa9", 3.6);
  sun.position.set(18, 22, -14);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, {
    left: -16,
    right: 16,
    top: 16,
    bottom: -16,
    near: 1,
    far: 65,
  });
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.normalBias = 0.025;
  sun.shadow.bias = -0.00018;
  return sun;
}

export const tileOffsets = [-2, -1, 0, 1].map((index) => index * period);

export function desert(scene: T.Scene) {
  const world = new T.Group();
  const tile = new T.Group();
  tile.add(sand(), outcrops(), dust());
  for (const offset of tileOffsets) {
    const copy = tile.clone();
    copy.position.z = offset;
    world.add(copy);
  }

  const lighting = new T.Group();
  const sun = sunlight();
  lighting.add(
    sun,
    sun.target,
    new T.HemisphereLight("#c4ddff", "#cb7c47", 0.64),
  );
  scene.add(world, lighting);
  const haze = new T.FogExp2("#dbc1ab", 0.019);
  function move(seconds: number, visible: boolean, follow?: T.Vector3) {
    sun.target.position.copy(follow ?? new T.Vector3());
    const wide = follow && Math.abs(follow.z) < 1;
    const radius = wide ? 54 : 20;
    const lens = sun.shadow.camera;
    Object.assign(lens, {
      left: -radius,
      right: radius,
      top: radius,
      bottom: -radius,
      far: 210,
    });
    lens.updateProjectionMatrix();
    sun.position.set(65, 49, 60).add(sun.target.position);
    haze.density = follow ? 0.009 : 0.019;
    world.visible = visible;
    lighting.visible = visible;
    world.position.set(0, lakeFloor, (-period * seconds) / 8);
    scene.fog = visible ? haze : null;
    scene.environmentIntensity = visible ? 0.3 : 1;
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
