"""Download the CC0 scans and skies the shots use from Poly Haven."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.polyhaven.com/files/"
AGENT = {"User-Agent": "formero-assets/1"}
STORE = Path("dist/assets")

MODELS = {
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
TEXTURES = {"gravelly_sand": "2k", "rocky_trail_02": "2k"}
MAPS = {
    "Diffuse": "diffuse",
    "nor_gl": "normal",
    "Rough": "rough",
    "Displacement": "height",
}
SKIES = {"kloppenheim_06_puresky": "2k"}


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
    print(len(files), "asset files in", STORE)


if __name__ == "__main__":
    fetch()
