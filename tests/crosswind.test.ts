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

test("carrier stays above the dry lake and settles on it in both players", () => {
  const film = setup();
  const baked = film.root.clone();
  const mixer = new T.AnimationMixer(baked);
  mixer.clipAction(bake(film.root, duration, film.sample)).play();
  const bounds = new T.Box3();
  for (let frame = 12 * fps; frame < duration * fps; frame += 0.5) {
    const time = frame / fps;
    film.sample(time);
    mixer.setTime(time);
    for (const root of [film.root, baked]) {
      const ship = root.getObjectByName("Citadel")!;
      const box = bounds.setFromObject(ship, true);
      expect(box.min.y).toBeGreaterThanOrEqual(-8);
      expect(Math.max(-box.min.x, box.max.x)).toBeLessThan(40);
      expect(Math.max(-box.min.z, box.max.z)).toBeLessThan(16);
      if (time >= 16) expect(box.min.y).toBeLessThan(-7.98);
    }
  }
}, 30000);

test("ejected shields tumble independently and settle above the lake floor", () => {
  const film = setup();
  const shields = film.root.children.filter((node) =>
    node.name.startsWith("Shield"),
  );
  expect(shields.length).toBe(8);
  film.sample(11);
  expect(shields[0].position.y).toBeGreaterThan(shields[4].position.y);
  const bounds = new T.Box3();
  for (let frame = 13 * fps; frame < duration * fps; frame++) {
    film.sample(frame / fps);
    for (const panel of shields) {
      bounds.setFromObject(panel, true);
      expect(bounds.min.y).toBeGreaterThanOrEqual(-8);
      expect(bounds.min.z).toBeGreaterThan(-18);
      if (frame > 16 * fps) expect(bounds.min.y).toBeLessThan(-7.98);
    }
  }
}, 15000);

test("each contact throws gravel and dust only after that end hits", () => {
  const film = setup();
  for (const [index, frame] of [345, 365, 380].entries()) {
    const chips = film.root.children.filter((node) =>
      node.name.startsWith("Spall" + index + "_"),
    );
    const dust = film.root.getObjectByName("Dust" + index)!;
    expect(chips.length).toBeGreaterThan(0);
    film.sample((frame + 6) / fps);
    expect(dust.scale.x).toBeGreaterThan(1);
    for (const chip of chips) {
      expect(chip.scale.x).toBeGreaterThan(0.001);
      expect(chip.position.y - chip.scale.x).toBeGreaterThanOrEqual(-8);
    }

    film.sample((frame - 1) / fps);
    expect(dust.scale.x).toBeLessThan(0.001);
    for (const chip of chips) expect(chip.scale.x).toBeLessThan(0.001);
  }
});
