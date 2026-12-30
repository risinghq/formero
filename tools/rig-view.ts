/** Plays one exported rig for rig_web.py, which drives it through `window.rig`. */
import {
  AnimationMixer,
  Box3,
  Color,
  DirectionalLight,
  HemisphereLight,
  LoopOnce,
  type Object3D,
  PerspectiveCamera,
  Scene,
  Vector3,
  WebGLRenderer,
} from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

type Bounds = Record<string, [number[], number[]]>;

const scene = new Scene();
scene.background = new Color(0x8b97a3);
const sun = new DirectionalLight(0xffe2c4, 4);
sun.position.set(-4, 6, 5);
scene.add(sun, new HemisphereLight(0xcfe0ff, 0x7a6248, 2.5));

const camera = new PerspectiveCamera(35, innerWidth / innerHeight, 0.01, 100);
const renderer = new WebGLRenderer({ antialias: true });
renderer.setSize(innerWidth, innerHeight);
document.body.append(renderer.domElement);

let mixer: AnimationMixer;
let model: Object3D;

/** Load a rig and frame it from its front left. Returns its clip names. */
async function load(url: string): Promise<string[]> {
  const file = await new GLTFLoader().loadAsync(url);
  model = file.scene;
  scene.add(model);
  mixer = new AnimationMixer(model);
  for (const clip of file.animations) {
    const action = mixer.clipAction(clip).setLoop(LoopOnce, 1);
    action.clampWhenFinished = true;
    action.play();
  }

  const box = new Box3().setFromObject(model, true);
  const middle = box.getCenter(new Vector3());
  const size = box.getSize(new Vector3()).length();
  camera.position
    .copy(middle)
    .addScaledVector(new Vector3(-0.55, 0.22, 0.66), size);
  camera.lookAt(middle);
  return file.animations.map((clip) => clip.name);
}

/** Pose the rig, draw it, and measure the parts that carry these names. */
function seek(second: number, names: string[]): Bounds {
  mixer.setTime(second);
  scene.updateMatrixWorld(true);
  renderer.render(scene, camera);

  const wanted = new Set(names);
  const found: Bounds = {};
  model.traverse((node) => {
    const name = node.userData.name ?? node.name;
    if (!wanted.has(name)) return;
    const box = new Box3().setFromObject(node, true);
    found[name] = [box.min.toArray(), box.max.toArray()];
  });
  return found;
}

Object.assign(window, { rig: { load, seek } });
