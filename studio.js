import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";

function geometry({ vertices, faces }) {
  const positions = vertices.flat();
  const triangles = [];
  for (const [a, b, c, d] of faces.slice(0, -2))
    triangles.push(a, b, c, a, c, d);
  // Separate cap normals keep the planar ends flat under grazing light.
  for (const face of faces.slice(-2)) {
    const base = positions.length / 3;
    for (const index of face) positions.push(...vertices[index]);
    for (let i = 1; i < face.length - 1; i++)
      triangles.push(base, base + i, base + i + 1);
  }

  const result = new T.BufferGeometry();
  result.setAttribute("position", new T.Float32BufferAttribute(positions, 3));
  result.setIndex(triangles);
  result.computeVertexNormals();
  return result;
}

export function studio(host) {
  const renderer = new T.WebGLRenderer({ alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = T.ACESFilmicToneMapping;
  host.append(renderer.domElement);

  const scene = new T.Scene();
  const environment = new RoomEnvironment();
  const generator = new T.PMREMGenerator(renderer);
  scene.environment = generator.fromScene(environment, 0.04).texture;
  generator.dispose();
  environment.dispose();

  const camera = new T.PerspectiveCamera(32, 1, 0.01, 100);
  camera.position.set(1.1, 0.68, 2.2);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enablePan = false;
  controls.update();
  const render = () => renderer.render(scene, camera);
  controls.addEventListener("change", render);

  const model = new T.Mesh(
    new T.BufferGeometry(),
    new T.MeshStandardMaterial(),
  );
  scene.add(model);
  new ResizeObserver(() => {
    camera.aspect = host.clientWidth / host.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(host.clientWidth, host.clientHeight);
    render();
  }).observe(host);

  function update(spec, mesh) {
    model.geometry.dispose();
    model.geometry = geometry(mesh);
    model.material.color.set(spec.color);
    model.material.roughness = spec.roughness;
    model.material.metalness = spec.metal;
    model.material.wireframe = spec.wire;
    model.scale.setScalar(1000 / spec.mm);
    model.position.y = -0.5;
    render();
  }

  async function exportGLB() {
    const asset = new T.Mesh(model.geometry, model.material.clone());
    asset.material.wireframe = false;
    return new GLTFExporter().parseAsync(asset, { binary: true });
  }
  return { update, exportGLB };
}
