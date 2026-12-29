import * as T from "three";

export const fps = 24;

export function shotAt(starts: readonly number[], seconds: number) {
  return Math.max(
    0,
    starts.findLastIndex((start) => start <= seconds),
  );
}

function channel(
  node: T.Object3D,
  property: "position" | "quaternion" | "scale",
) {
  const values: number[] = [];
  const value = node[property];
  const stride = value.toArray().length;
  function record() {
    values.push(...value.toArray());
  }
  function track(times: number[]) {
    if (values.every((v, i) => v === values[i % stride])) return [];
    const Track =
      property === "quaternion"
        ? T.QuaternionKeyframeTrack
        : T.VectorKeyframeTrack;
    return [new Track(node.name + "." + property, times, values)];
  }
  return { record, track };
}

export function bake(
  root: T.Object3D,
  seconds: number,
  sample: (t: number) => void,
) {
  const channels: ReturnType<typeof channel>[] = [];
  const names = new Set<string>();
  root.traverse((node) => {
    if (!node.name) return;
    if (names.has(node.name))
      throw Error("Duplicate animation target " + node.name);
    names.add(node.name);
    channels.push(
      channel(node, "position"),
      channel(node, "quaternion"),
      channel(node, "scale"),
    );
  });
  const times = Array.from(
    { length: seconds * fps + 1 },
    (_, frame) => frame / fps,
  );
  for (const time of times) {
    sample(time);
    for (const item of channels) item.record();
  }
  sample(0);
  return new T.AnimationClip(
    root.name || "Sequence",
    seconds,
    channels.flatMap((item) => item.track(times)),
  );
}
