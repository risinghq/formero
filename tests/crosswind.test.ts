import { test, expect } from "bun:test";
import * as T from "three";
import { crosswind, duration, shots } from "../src/scene/crosswind";
import { bake, fps } from "../src/scene/timeline";

function setup() {
  const fighter = new T.Group();
  fighter.name = "Pilot";
  return crosswind(fighter);
}

test("every shot is reachable and time scrubbing is deterministic", () => {
  const film = setup();
  const seen = new Set<string>();
  for (let frame = 0; frame < duration * fps; frame++)
    seen.add(film.sample(frame / fps));
  expect([...seen]).toEqual(shots);

  film.sample(7);
  const pose = film.camera.position.clone();
  film.sample(15);
  expect(film.sample(7)).toBe("Cockpit");
  expect(film.camera.position.equals(pose)).toBeTrue();
});

test("baked camera, canopy and flight follow live poses either side of cuts", () => {
  const film = setup();
  const clip = bake(film.root, duration, film.sample);
  const copy = film.root.clone();
  const mixer = new T.AnimationMixer(copy);
  mixer.clipAction(clip).play();

  for (const frame of [143, 144, 191, 192, 235, 311, 430]) {
    const time = frame / fps;
    film.sample(time);
    mixer.setTime(time);
    for (const name of [
      "Director",
      "Pilot",
      "Canopy",
      "Citadel",
      "Battery15",
      "Bolt4",
    ]) {
      const live = film.root.getObjectByName(name)!;
      const baked = copy.getObjectByName(name)!;
      expect(baked.position.distanceTo(live.position)).toBeLessThan(0.002);
      expect(baked.scale.distanceTo(live.scale)).toBeLessThan(0.001);
      expect(baked.quaternion.angleTo(live.quaternion)).toBeLessThan(0.002);
    }
  }
});
