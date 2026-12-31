"""Download the CC0 scans, skies and base meshes the shots use."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

API = "https://api.polyhaven.com/files/"
AGENT = {"User-Agent": "formero-assets/1"}
STORE = Path("dist/assets")

MODELS = {
    "coastal_cliff_02": "4k",
    "coastal_cliff_04": "4k",
    "namaqualand_cliff_01": "1k",
    "namaqualand_cliff_02": "2k",
    "namaqualand_boulder_02": "1k",
    "namaqualand_boulder_03": "1k",
    "namaqualand_boulder_05": "2k",
    "namaqualand_boulders_01": "1k",
    "namaqualand_stones_01": "1k",
    "namaqualand_rocks_01": "1k",
    "dry_branches_medium_01": "1k",
    "shrub_04": "1k",
}
TEXTURES = {
    "gravelly_sand": "2k",
    "rocky_trail_02": "2k",
    "mud_cracked_dry_03": "2k",
    "asphalt_02": "2k",
    "concrete_pavement": "2k",
    "distressed_painted_planks": "2k",
    "brown_planks_03": "2k",
    "bark_brown_02": "2k",
}
MAPS = {
    "Diffuse": "diffuse",
    "nor_gl": "normal",
    "Rough": "rough",
    "Displacement": "height",
}
SKIES = {"kloppenheim_06_puresky": "2k", "german_town_street": "4k"}

# Blender's own human base meshes, for the pilot's hand.
HUMAN = "human-base-meshes-bundle-v1.4.1"
HUMAN_URL = (
    f"https://download.blender.org/demo/asset-bundles/human-base-meshes/{HUMAN}.zip"
)
HUMAN_SHA256 = "811f43accbb31a88266d932f8f5563b2d13586fca0ba2693aad1f5fe582b3515"
HUMAN_FILE = "human_base_meshes_bundle.blend"


def request(url):
    with urlopen(Request(url, headers=AGENT), timeout=60) as reply:
        return reply.read()


def save(item, path):
    if path.exists():
        return
    data = request(item["url"])
    if hashlib.md5(data).hexdigest() != item["md5"]:
        raise RuntimeError(f"{item['url']} does not match its published checksum")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def model_files(name, size):
    entry = json.loads(request(API + name))["gltf"][size]["gltf"]
    folder = STORE / name
    yield entry, folder / f"{name}.gltf"
    for relative, item in entry["include"].items():
        target = (folder / relative).resolve()
        if folder.resolve() not in target.parents:
            raise RuntimeError(f"{name} names a file outside its folder: {relative}")
        yield item, target


def texture_files(name, size):
    entry = json.loads(request(API + name))
    for source, short in MAPS.items():
        yield entry[source][size]["jpg"], STORE / name / f"{short}.jpg"


def sky_files(name, size):
    entry = json.loads(request(API + name))
    yield entry["hdri"][size]["hdr"], STORE / f"{name}.hdr"


def fetch_human():
    path = STORE / "human" / HUMAN_FILE
    if path.exists():
        return
    data = request(HUMAN_URL)
    if hashlib.sha256(data).hexdigest() != HUMAN_SHA256:
        raise RuntimeError(f"{HUMAN_URL} does not match its known checksum")

    with ZipFile(BytesIO(data)) as bundle:
        content = bundle.read(f"{HUMAN}/{HUMAN_FILE}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def fetch():
    sources = ((model_files, MODELS), (texture_files, TEXTURES), (sky_files, SKIES))
    with ThreadPoolExecutor(8) as pool:
        listings = [
            pool.submit(lambda read=read, name=name, size=size: list(read(name, size)))
            for read, names in sources
            for name, size in names.items()
        ]
        files = [file for listing in listings for file in listing.result()]
        list(pool.map(lambda file: save(*file), files))
    fetch_human()
    print(len(files), "asset files in", STORE)


if __name__ == "__main__":
    fetch()
