import { expect, test } from "bun:test";
import { DirectionalLight, Scene, Vector3 } from "three";
import { desert, sand, lakeFloor } from "../src/scene/desert";

test("the sun stays put as terrain moves and clears in inspection mode", () => {
  const scene = new Scene();
  const move = desert(scene);
  const sun = scene.getObjectByProperty(
    "type",
    "DirectionalLight",
  ) as DirectionalLight;
  move(0, true);
  const origin = sun.getWorldPosition(new Vector3());

  move(4, true);
  expect(sun.getWorldPosition(new Vector3()).equals(origin)).toBeTrue();
  expect(sun.castShadow).toBeTrue();
  expect(scene.fog).not.toBeNull();

  move(8, false);
  expect(scene.fog).toBeNull();
  const visible: string[] = [];
  scene.traverseVisible((node) => visible.push(node.type));
  expect(visible).toEqual(["Scene"]);
});

test("the triangulated landing area stays flat under the entire rolling hull", () => {
  const vertices = sand().geometry.attributes.position;
  const heights = new Set<number>();
  for (let i = 0; i < vertices.count; i++) {
    if (Math.abs(vertices.getX(i)) < 42 && Math.abs(vertices.getZ(i)) < 18)
      heights.add(lakeFloor + vertices.getY(i));
  }
  expect([...heights]).toEqual([-8]);
});
