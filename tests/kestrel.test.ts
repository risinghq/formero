import { expect, test } from "bun:test";
import { AnimationMixer, Box3, Mesh, Vector3 } from "three";
import { kestrel } from "../src/models/kestrel";
import { hull } from "../src/models/parts";

const design = { span: 1, sweep: 32, color: "#ee521c" };

test("a reversed hull station cannot fold the skin over itself", () => {
  expect(() =>
    hull([
      [1, 1, 1, 0],
      [0, 1, 1, 0],
    ]),
  ).toThrow();
});

test("sweeping brings the tips aft and inboard with both hinges fixed", () => {
  const { root, clip } = kestrel(design);
  const mixer = new AnimationMixer(root);
  mixer.clipAction(clip).play();
  const right = root.getObjectByName("Sweep1")!;
  const left = root.getObjectByName("Sweep-1")!;
  const hinge = right.position.clone();
  const tip = new Vector3(3.5, 0, -1);
  mixer.setTime(3);
  const swept = tip.clone().applyQuaternion(right.quaternion);
  expect(swept.z).toBeLessThan(tip.z);
  expect(swept.x).toBeLessThan(tip.x);
  expect(right.position.equals(hinge)).toBeTrue();
  expect(right.quaternion.y).toBeCloseTo(-left.quaternion.y);
  mixer.setTime(8);
  expect(right.quaternion.y).toBeCloseTo(0);
});

test("span changes the assembled model without invalid vertices", () => {
  const size = (span: number) => {
    const { root } = kestrel({ ...design, span });
    root.traverse((node) => {
      if (node instanceof Mesh)
        expect(
          node.geometry.attributes.position.array.every(Number.isFinite),
        ).toBeTrue();
    });
    return new Box3().setFromObject(root).getSize(new Vector3());
  };
  const short = size(0.8),
    long = size(1.25);
  expect(long.x).toBeGreaterThan(short.x);
  expect(long.y).toBeCloseTo(short.y);
});

import { PerspectiveCamera } from "three";
import { track } from "../src/scene/desert";

test("the camera keeps both wingtips in frame throughout the flight", () => {
  for (const span of [1, 1.25]) {
    const { root, clip } = kestrel({ ...design, span });
    const mixer = new AnimationMixer(root);
    mixer.clipAction(clip).play();
    const camera = new PerspectiveCamera(32, 16 / 9, 0.01, 100);
    const point = new Vector3();
    let limit = 0;
    for (let frame = 0; frame < 192; frame++) {
      const seconds = frame / 24;
      mixer.setTime(seconds);
      root.updateMatrixWorld();
      track(camera, seconds, span);
      root.traverse((node) => {
        if (!(node instanceof Mesh)) return;
        const positions = node.geometry.attributes.position;
        for (let i = 0; i < positions.count; i++) {
          point
            .fromBufferAttribute(positions, i)
            .applyMatrix4(node.matrixWorld)
            .project(camera);
          limit = Math.max(limit, Math.abs(point.x), Math.abs(point.y));
        }
      });
    }
    expect(limit).toBeLessThan(0.95);
  }
});
