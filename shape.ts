export type Point = [number, number];
export interface Profile {
  points: Point[];
  mm: number;
  depth: number;
  power: number;
  smoothing?: number;
}
export interface State extends Profile {
  preset: string;
  color: string;
  roughness: number;
  metal: number;
  smoothing: number;
}
export const presets: Record<string, Point[]> = {
  Flask: [
    [40, 0],
    [45, 2],
    [47, 6],
    [48, 14],
    [48, 123],
    [47, 134],
    [43, 144],
    [36, 153],
    [24, 162],
    [19, 169],
    [18, 176],
    [18, 188],
    [21, 190],
    [21, 197],
    [19, 200],
  ],
  Spindle: [
    [42, 0],
    [52, 4],
    [54, 10],
    [55, 20],
    [51, 34],
    [31, 60],
    [23, 81],
    [23, 97],
    [29, 112],
    [58, 147],
    [63, 160],
    [62, 171],
    [54, 183],
    [38, 193],
    [12, 200],
  ],
  Case: [
    [48, 0],
    [55, 3],
    [58, 9],
    [59, 18],
    [59, 152],
    [58, 156],
    [56, 158],
    [58, 160],
    [59, 164],
    [59, 183],
    [57, 192],
    [53, 197],
    [45, 200],
  ],
};

export const segments = 64;

function ring([radius, height]: Point, { depth, power, mm }: Profile) {
  const scale = mm / 200000;
  const bend = (value: number) =>
    Math.sign(value) * Math.abs(value) ** (2 / power);
  return Array.from({ length: segments }, (_, index) => {
    const angle = (-2 * Math.PI * index) / segments;
    return [
      radius * bend(Math.cos(angle)) * scale,
      height * scale,
      radius * depth * bend(Math.sin(angle)) * scale,
    ];
  });
}

export function loft(spec: Profile) {
  let points = spec.points;
  for (let pass = 0; pass < (spec.smoothing ?? 0); pass++)
    points = soften(points);
  const vertices = points.flatMap((point) => ring(point, spec));
  const faces = [];
  for (let row = 0; row < points.length - 1; row++) {
    for (let col = 0; col < segments; col++) {
      const start = row * segments + col;
      const next = row * segments + ((col + 1) % segments);
      faces.push([start, next, next + segments, start + segments]);
    }
  }

  const bottom = Array.from({ length: segments }, (_, index) => index);
  const top = bottom.map((index) => vertices.length - segments + index);
  faces.push(bottom.reverse(), top);
  return { vertices, faces };
}

function soften(points: Point[]) {
  const result = [points[0]];
  for (let i = 1; i < points.length; i++) {
    const [startRadius, startHeight] = points[i - 1];
    const [endRadius, endHeight] = points[i];
    for (const fraction of [0.25, 0.75]) {
      result.push([
        startRadius + (endRadius - startRadius) * fraction,
        startHeight + (endHeight - startHeight) * fraction,
      ]);
    }
  }
  result.push(points.at(-1)!);
  return result;
}
