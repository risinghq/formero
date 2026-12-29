import { presets, loft } from "./shape.js";
import { studio } from "./studio.js";

const get = (id) => document.getElementById(id);
const view = studio(get("preview"));
const svg = document.querySelector("svg");
const controls = [
  "mm",
  "depth",
  "power",
  "smoothing",
  "color",
  "roughness",
  "metal",
];
const history = [];
let points = structuredClone(presets.Flask);
let selected = 0;
let dragging = null;

function spec() {
  const settings = Object.fromEntries(
    controls.map((key) => [
      key,
      key === "color" ? get(key).value : get(key).valueAsNumber,
    ]),
  );
  return { ...settings, points, preset: get("preset").value };
}

function remember() {
  history.push(structuredClone(spec()));
  if (history.length > 100) history.shift();
}

function restore(state) {
  points = state.points;
  for (const key of [...controls, "preset"]) get(key).value = state[key];
  selected = 0;
  draw();
}

function draw() {
  const state = spec();
  const mirror = points.map(([x, y]) => [-x, y]).reverse();
  svg
    .querySelector("polygon")
    .setAttribute(
      "points",
      [...points, ...mirror].map(([x, y]) => [x, 200 - y]).join(" "),
    );
  svg.querySelector("g").innerHTML = points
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

function position(event) {
  const local = new DOMPoint(event.clientX, event.clientY).matrixTransform(
    svg.getScreenCTM().inverse(),
  );
  return [
    Math.min(95, Math.max(1, Math.round(Math.abs(local.x)))),
    200 - Math.round(local.y),
  ];
}

svg.onpointerdown = (event) => {
  if (dragging !== null) return;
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
get("undo").onclick = () => restore(history.pop());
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
  get("power").value = name === "Case" ? 5 : 2;
  get("depth").value = name === "Case" ? 0.52 : 1;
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
      input.value = 240;
      draw();
    }
  };
}
get("wire").onchange = draw;
get("trace").onclick = () => {
  const image = svg.querySelector("image");
  if (image.hasAttribute("href")) {
    image.removeAttribute("href");
    get("trace").textContent = "+ Reference";
  } else get("photo").click();
};
get("photo").onchange = (event) => {
  const reader = new FileReader();
  reader.onload = () => {
    svg.querySelector("image").setAttribute("href", reader.result);
    get("trace").textContent = "Remove reference";
  };
  reader.readAsDataURL(event.target.files[0]);
  event.target.value = "";
};

function download(data, extension) {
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
    const { state } = JSON.parse(await event.target.files[0].text());
    if (!valid(state)) throw Error();
    remember();
    restore(state);
  } catch {
    alert("Choose a Formero source JSON file.");
  }
  event.target.value = "";
};
function valid(state) {
  const rows = state.points;
  if (
    !Array.isArray(rows) ||
    rows.length > 201 ||
    rows[0][1] !== 0 ||
    rows.at(-1)[1] !== 200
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
        Number.isFinite(value) &&
        value >= +get(key).min &&
        value <= +get(key).max
      );
    })
  );
}
draw();
