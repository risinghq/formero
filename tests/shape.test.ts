import { test, expect } from "bun:test";
import { type Point, loft, presets, segments } from "../src/models/shape.js";

for (const [name, points] of Object.entries(presets)) {
  test(name + " has a closed, consistently wound surface in metres", () => {
    const { vertices, faces } = loft({ points, depth: 0.7, power: 5, mm: 320 });
    expect(Math.max(...vertices.map((point) => point[1]))).toBeCloseTo(0.32, 6);
    expect(faces.length).toBe((points.length - 1) * segments + 2);
    const edges = new Set<string>();
    for (const face of faces) {
      for (const [i, start] of face.entries()) {
        const end = face[(i + 1) % face.length];
        expect(start).toBeLessThan(vertices.length);
        expect(start).not.toBe(end);
        edges.add(start + "," + end);
      }
    }
    expect(edges.size).toBe((points.length * 2 - 1) * segments * 2);
    for (const edge of edges)
      expect(edges.has(edge.split(",").reverse().join(","))).toBe(true);
  });
}

test("smoothing keeps both end planes and the editable profile", () => {
  const points: Point[] = [
    [10, 0],
    [40, 100],
    [10, 200],
  ];
  const result = loft({ points, depth: 1, power: 2, mm: 200, smoothing: 2 });

  expect(points).toHaveLength(3);
  expect(result.vertices).toHaveLength(12 * segments);
  expect(result.vertices[0][1]).toBe(0);
  expect(result.vertices.at(-1)![1]).toBeCloseTo(0.2, 6);
  expect(Math.max(...result.vertices.map(([x]) => x))).toBeLessThan(0.04);
});
