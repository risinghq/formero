import { workshop } from "./workshop";
import { type State, type Point, presets, loft } from "../models/shape.js";
import { studio } from "../scene/studio.js";

function get(id: "preset"): HTMLSelectElement;
function get(
  id:
    | "profiles"
    | "aircraft"
    | "undo"
    | "remove"
    | "trace"
    | "save"
    | "export"
    | "load",
): HTMLButtonElement;
function get(id: "preview" | "size"): HTMLElement;
function get(id: string): HTMLInputElement;
function get(id: string): HTMLElement {
  return document.getElementById(id)!;
}
const view = studio(get("preview"));
const svg = document.querySelector("svg")!;
const controls = [
  "mm",
  "depth",
  "power",
  "smoothing",
  "color",
  "roughness",
  "metal",
] as const;
const history: State[] = [];
let points = structuredClone(presets.Flask);
let selected = 0;
let dragging: number | null = null;

function spec(): State {
  return {
    mm: get("mm").valueAsNumber,
    depth: get("depth").valueAsNumber,
    power: get("power").valueAsNumber,
    smoothing: get("smoothing").valueAsNumber,
    roughness: get("roughness").valueAsNumber,
    metal: get("metal").valueAsNumber,
    color: get("color").value,
    points,
    preset: get("preset").value,
  };
}

function remember() {
  history.push(structuredClone(spec()));
  if (history.length > 100) history.shift();
}

function restore(state: State) {
  points = state.points;
  for (const key of [...controls, "preset"] as const)
    get(key).value = String(state[key]);
  selected = 0;
  draw();
}

function draw() {
  const state = spec();
  const mirror = points.map(([x, y]) => [-x, y]).reverse();
  svg
    .querySelector("polygon")!
    .setAttribute(
      "points",
      [...points, ...mirror].map(([x, y]) => [x, 200 - y]).join(" "),
    );
  svg.querySelector("g")!.innerHTML = points
    .map(
      ([x, y], index) =>
        `<circle data-index="${index}" cx="${x}" cy="${200 - y}" r="3" stroke="#bc3f13" fill="${index === selected ? "#bc3f13" : "white"}"/>`,
    )
    .join("");
  get("remove").disabled = selected === 0 || selected === points.length - 1;
  get("undo").disabled = !history.length;

  const mesh = loft(state);
  const width = mesh.vertices.reduce((max, [x]) => Math.max(max, x * 2000), 0);
  get("size").textContent =
    [width, width * state.depth, state.mm]
      .map((value) => +value.toFixed(1))
      .join(" × ") + " mm";
  view.update({ ...state, wire: get("wire").checked }, mesh);
}

function position(event: PointerEvent): Point {
  const local = new DOMPoint(event.clientX, event.clientY).matrixTransform(
    svg.getScreenCTM()!.inverse(),
  );
  return [
    Math.min(95, Math.max(1, Math.round(Math.abs(local.x)))),
    200 - Math.round(local.y),
  ];
}

svg.onpointerdown = (event) => {
  if (dragging !== null) return;
  if (!(event.target instanceof SVGElement)) return;

  const index = event.target.dataset.index;
  if (index === undefined) {
    if (event.target.tagName !== "polygon") return;
    const point = position(event);
    const above = points.findIndex(([, height]) => height >= point[1]);
    if (above < 1 || points[above][1] === point[1]) return;

    remember();
    selected = above;
    points.splice(above, 0, point);
  } else {
    remember();
    selected = Number(index);
  }

  dragging = event.pointerId;
  svg.setPointerCapture(dragging);
  draw();
};

svg.onpointermove = (event) => {
  if (event.pointerId !== dragging) return;
  const [radius, height] = position(event);
  const before = points[selected - 1],
    after = points[selected + 1];
  points[selected][0] = radius;
  if (before && after)
    points[selected][1] = Math.max(
      before[1] + 1,
      Math.min(after[1] - 1, height),
    );
  draw();
};

svg.onlostpointercapture = () => {
  dragging = null;
};

get("remove").onclick = () => {
  remember();
  points.splice(selected, 1);
  selected--;
  draw();
};
get("undo").onclick = () => restore(history.pop()!);

for (const name of Object.keys(presets))
  get("preset").add(new Option(name, name));
let previous = structuredClone(spec());
get("preset").onfocus = () => {
  previous = structuredClone(spec());
};

get("preset").onchange = () => {
  history.push(previous);
  const name = get("preset").value;
  points = structuredClone(presets[name]);
  get("power").valueAsNumber = name === "Case" ? 5 : 2;
  get("depth").valueAsNumber = name === "Case" ? 0.52 : 1;
  selected = 0;
  draw();
  previous = structuredClone(spec());
};

for (const key of controls) {
  const input = get(key);
  input.onfocus = () => {
    previous = structuredClone(spec());
  };

  input.onchange = () => {
    if (!input.validity.valid || !input.value) return;
    history.push(previous);
    previous = structuredClone(spec());
    draw();
  };

  input.oninput = () => {
    if (input.validity.valid && input.value) draw();
  };
  input.onblur = () => {
    if (!input.validity.valid || !input.value) {
      input.value = "240";
      draw();
    }
  };
}

get("wire").onchange = draw;
get("trace").onclick = () => {
  const image = svg.querySelector("image")!;
  if (image.hasAttribute("href")) {
    image.removeAttribute("href");
    get("trace").textContent = "+ Reference";
  } else get("photo").click();
};

get("photo").onchange = (event) => {
  const reader = new FileReader();
  reader.onload = () => {
    svg.querySelector("image")!.setAttribute("href", String(reader.result));
    get("trace").textContent = "Remove reference";
  };
  reader.readAsDataURL((event.target as HTMLInputElement).files![0]);
  (event.target as HTMLInputElement).value = "";
};

function download(data: BlobPart, extension: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([data]));
  link.download = "formero." + extension;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

get("export").onclick = async () => download(await view.exportGLB(), "glb");
get("save").onclick = () => {
  const state = spec();
  download(JSON.stringify({ state, ...loft(state) }), "json");
};
get("load").onclick = () => get("source").click();
get("source").onchange = async (event) => {
  try {
    const { state } = JSON.parse(
      await (event.target as HTMLInputElement).files![0].text(),
    );
    if (!valid(state)) throw Error();
    remember();
    restore(state);
  } catch {
    alert("Choose a Formero source JSON file.");
  }
  (event.target as HTMLInputElement).value = "";
};

function valid(state: State) {
  const rows = state.points;
  if (
    !Array.isArray(rows) ||
    rows.length > 201 ||
    rows[0][1] !== 0 ||
    rows.at(-1)?.[1] !== 200
  )
    return false;
  if (
    !rows.every(
      ([x, y], i) =>
        Number.isInteger(x) &&
        x >= 1 &&
        x <= 95 &&
        Number.isInteger(y) &&
        (!i || y > rows[i - 1][1]),
    )
  )
    return false;
  return (
    Object.hasOwn(presets, state.preset) &&
    controls.every((key) => {
      const value = state[key];
      if (key === "color")
        return typeof value === "string" && /^#[a-f0-9]{6}$/i.test(value);
      return (
        typeof value === "number" &&
        Number.isFinite(value) &&
        value >= +get(key).min &&
        value <= +get(key).max
      );
    })
  );
}
draw();
let flight: ReturnType<typeof workshop> | undefined;
function mode(aircraft: boolean) {
  document.getElementById("profile")!.hidden = aircraft;
  document.getElementById("workshop")!.hidden = !aircraft;
  get("profiles").setAttribute("aria-pressed", String(!aircraft));
  get("aircraft").setAttribute("aria-pressed", String(aircraft));
  if (aircraft) flight ??= workshop(download);
  else flight?.pause();
}
get("profiles").onclick = () => mode(false);
get("aircraft").onclick = () => mode(true);
mode(location.hash === "#aircraft");
