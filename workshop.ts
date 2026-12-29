import { desert, track } from "./desert";
import * as T from "three";
import { kestrel } from "./kestrel";
import { binary } from "./parts";
import { viewport } from "./studio";

function element(id: string) {
  return document.getElementById(id)!;
}
function input(id: string) {
  return element(id) as HTMLInputElement;
}

function aircraft() {
  return kestrel({
    span: input("span").valueAsNumber,
    sweep: input("sweep").valueAsNumber,
    color: input("paint").value,
  });
}

function release(root: T.Group) {
  root.removeFromParent();
  const materials = new Set<T.Material>();
  root.traverse((node) => {
    if (node instanceof T.Mesh) {
      node.geometry.dispose();
      materials.add(node.material);
    }
  });
  materials.forEach((material) => material.dispose());
}

export function workshop(
  download: (data: BlobPart, extension: string) => void,
) {
  const { scene, camera, controls, render, renderer } = viewport(
    element("hangar"),
  );
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const ground = desert(scene);
  const sky = new T.Color("#f7cea1");
  let model = aircraft();
  let mixer: T.AnimationMixer;
  let frame = 0;
  const time = input("time");
  const stage = element("stage") as HTMLSelectElement;
  const play = element("play");

  function reset() {
    camera.position.set(9, 6, 12).setLength(Math.max(15, 19 / camera.aspect));
    controls.update();
    render();
  }

  function sample(seconds: number) {
    mixer.setTime(seconds);
    const flying = input("flight").checked;
    ground(seconds, flying);
    scene.background = flying ? sky : null;
    controls.enabled = !flying;
    if (flying) track(camera, seconds, input("span").valueAsNumber);
    render();
  }

  function pose() {
    sample(time.valueAsNumber);
    element("clock").textContent = time.valueAsNumber.toFixed(2) + " s";
  }

  function inspect() {
    const groups = ["Engine", "Sweep", "Fin"];
    model.root.traverse((node) => {
      if (node instanceof T.Mesh)
        node.material.wireframe = input("edges").checked;
      const index = groups.findIndex((name) => node.name.startsWith(name));
      if (index >= 0) node.visible = index < stage.selectedIndex;
    });
    pose();
  }

  function install() {
    scene.add(model.root);
    mixer = new T.AnimationMixer(model.root);
    mixer.clipAction(model.clip).play();
    inspect();
  }

  function rebuild() {
    release(model.root);
    model = aircraft();
    install();
  }

  function pause() {
    cancelAnimationFrame(frame);
    frame = 0;
    play.textContent = "Play";
  }

  function start() {
    const origin = performance.now() - time.valueAsNumber * 1000;
    function tick(now: number) {
      time.valueAsNumber = ((now - origin) / 1000) % 8;
      pose();
      frame = requestAnimationFrame(tick);
    }
    play.textContent = "Pause";
    frame = requestAnimationFrame(tick);
  }

  for (const key of ["span", "sweep", "paint"]) input(key).oninput = rebuild;
  input("edges").onchange = inspect;
  stage.onchange = inspect;
  time.oninput = () => {
    pause();
    pose();
  };
  play.onclick = () => (frame ? pause() : start());

  function switchView() {
    if (!input("flight").checked) reset();
    pose();
  }
  input("flight").onchange = switchView;
  element("reset").onclick = () => {
    input("flight").checked = false;
    switchView();
  };

  Object.assign(window, {
    flightFrame(seconds: number) {
      input("flight").checked = true;
      camera.aspect = 16 / 9;
      camera.updateProjectionMatrix();
      renderer.setSize(1280, 720, false);
      sample(seconds);
      return renderer.domElement.toDataURL("image/jpeg", 0.96);
    },
  });

  element("flightExport").onclick = async () => {
    const asset = aircraft();

    try {
      download(await binary(asset.root, [asset.clip]), "glb");
    } finally {
      release(asset.root);
      inspect();
    }
  };

  install();
  requestAnimationFrame(reset);
  return { pause };
}
