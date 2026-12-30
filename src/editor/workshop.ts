import { glb } from "@risinghq/ui/space";
import { crosswind, duration } from "../scene/crosswind";
import { bake } from "../scene/timeline";
import { desert, lakeFloor, track, sand, tileOffsets } from "../scene/desert";
import * as T from "three";
import { kestrel } from "../models/kestrel";
import { viewport } from "../scene/studio";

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
  const sky = new T.Color("#dbc1ab");

  let model = aircraft();
  let fighter: ReturnType<typeof aircraft>;
  let film: ReturnType<typeof crosswind>;
  const movie = input("movie");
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
    const flying = input("flight").checked || movie.checked;
    film.root.visible = movie.checked;
    model.root.visible = !movie.checked;
    controls.enabled = !flying;
    scene.background = flying ? sky : null;
    if (movie.checked) {
      element("shot").textContent = film.sample(seconds);
      ground(
        0,
        true,
        seconds >= 12.5 ? film.ship.position : film.fighter.position,
      );
      film.camera.aspect = camera.aspect;
      film.camera.updateProjectionMatrix();
      renderer.render(scene, film.camera);
      return;
    }
    element("shot").textContent = "Flyby";
    ground(seconds, flying);

    if (flying) track(camera, seconds, input("span").valueAsNumber);
    render();
  }

  function pose() {
    sample(time.valueAsNumber);
    element("clock").textContent = time.valueAsNumber.toFixed(2) + " s";
  }

  function inspect() {
    const groups = ["Engine", "Sweep", "Fin"];
    for (const { root } of [model, fighter])
      root.traverse((node) => {
        if (node instanceof T.Mesh)
          node.material.wireframe = input("edges").checked;
      });

    model.root.traverse((node) => {
      const index = groups.findIndex((name) => node.name.startsWith(name));
      if (index >= 0) node.visible = index < stage.selectedIndex;
    });
    pose();
  }

  function install() {
    // The clip finds parts by uuid, so the film needs an aircraft, not a clone.
    fighter = aircraft();
    film = crosswind(fighter.root);
    scene.add(model.root, film.root);
    mixer = new T.AnimationMixer(model.root);
    mixer.clipAction(model.clip).play();
    mixer.clipAction(fighter.clip, fighter.root).play();
    inspect();
  }

  function rebuild() {
    release(film.root);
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
      time.valueAsNumber = ((now - origin) / 1000) % Number(time.max);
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
    pause();
    time.max = String(movie.checked ? duration : 8);
    if (!input("flight").checked && !movie.checked) reset();
    pose();
  }
  input("flight").onchange = () => {
    movie.checked = false;
    switchView();
  };
  movie.onchange = () => {
    input("flight").checked = false;
    time.value = "0";
    switchView();
  };
  element("reset").onclick = () => {
    movie.checked = false;
    input("flight").checked = false;
    switchView();
  };

  Object.assign(window, {
    duration,
    flightFrame(seconds: number, sequence = false, width = 1280) {
      movie.checked = sequence;
      input("flight").checked = true;
      camera.aspect = 16 / 9;
      camera.updateProjectionMatrix();
      renderer.setSize(width, (width * 9) / 16, false);
      sample(seconds);
      return renderer.domElement.toDataURL("image/jpeg", 0.96);
    },
  });

  element("flightExport").onclick = async () => {
    const asset = aircraft();

    try {
      if (movie.checked) {
        const sequence = crosswind(asset.root);
        const motion = new T.AnimationMixer(asset.root);
        motion.clipAction(asset.clip).play();
        const clip = bake(sequence.root, duration, (t) => {
          motion.setTime(t);
          sequence.sample(t);
        });

        const tile = sand();
        for (const offset of tileOffsets) {
          const ground = tile.clone();
          ground.name = "Basin" + offset;
          ground.position.set(0, lakeFloor, offset);
          sequence.root.add(ground);
        }

        download(await glb(sequence.root, [clip]), "glb");
        release(sequence.root);
        return;
      }
      download(await glb(asset.root, [asset.clip]), "glb");
    } finally {
      release(asset.root);
      inspect();
    }
  };

  install();
  new ResizeObserver(pose).observe(element("hangar"));
  requestAnimationFrame(reset);
  return { pause };
}
