import * as T from "three";

const resolution = 512;

function noise(x: number, y: number) {
  const value = Math.sin(x * 31.7 + y * 15.91) * 41352.179;
  return value - Math.floor(value);
}

function coating(x: number, y: number) {
  const column = Math.floor(x / 128);
  const v = (y + column * 64) % 256;
  const u = x % 128;
  const edge = Math.min(u, 128 - u, v, 256 - v);
  const grain = noise(x, y);
  const stain = noise(x, Math.floor(y / 20));
  const fastener = Math.hypot(Math.min(u, 128 - u) - 6, (v % 32) - 16) < 1.7;
  const chip = edge < 6 && stain > 0.78 && grain > 0.42;

  if (edge < 1 || fastener) return 76;
  if (chip) return 147;
  if (edge === 1) return 255;
  const panel = noise(column, Math.floor((y + column * 64) / 256) % 2);
  return Math.round(191 + panel * 29 + grain * 25 + stain * 9);
}

function panelTexture() {
  const data = new Uint8Array(resolution * resolution * 4);
  for (let i = 0; i < data.length; i += 4) {
    const value = coating((i / 4) % resolution, Math.floor(i / 4 / resolution));
    data.set([value, value - 2, value - 5, 255], i);
  }

  const texture = new T.DataTexture(data, resolution, resolution);
  texture.name = "Sand worn enamel";
  texture.colorSpace = T.SRGBColorSpace;
  texture.wrapS = texture.wrapT = T.RepeatWrapping;
  texture.magFilter = T.LinearFilter;
  texture.minFilter = T.LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  return texture;
}

const enamel = panelTexture();

// Project each flat triangle onto its dominant plane at the same physical scale.
export function clad(mesh: T.Mesh<T.BufferGeometry, T.MeshStandardMaterial>) {
  const geometry = mesh.geometry;
  const { position, normal } = geometry.attributes;
  const coordinates = [];
  for (let i = 0; i < position.count; i++) {
    const x = Math.abs(normal.getX(i)),
      y = Math.abs(normal.getY(i)),
      z = Math.abs(normal.getZ(i));
    const u = x > y && x > z ? position.getY(i) : position.getX(i);
    const v = z > x && z > y ? position.getY(i) : position.getZ(i);
    coordinates.push(u / 2.8 + 0.12, v / 2.8 + 0.37);
  }

  geometry.setAttribute("uv", new T.Float32BufferAttribute(coordinates, 2));
  mesh.material.map = enamel;
}
