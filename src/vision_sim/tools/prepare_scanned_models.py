"""Prepare local copies of the GoogleResearch scanned objects used in room_world.sdf.

Why: the Fuel versions have two problems in Gazebo Harmonic.
  1. Their model.mtl looks for texture.png next to the mesh, but the file is in
     materials/textures/, so the objects render as flat colours.
  2. Their textures are 4096 x 4096 (about 85 MB of GPU memory each).
This script puts the texture next to the mesh, resizes it to 1024 x 1024, adds a
simple box collision, and writes one Gazebo model folder per object into
src/vision_sim/models/ (ignored by Git; re-run this script after a fresh clone).

Usage (from the repo root, internet needed unless the models are in ~/.gz/fuel):
  python3 src/vision_sim/tools/prepare_scanned_models.py
  python3 src/vision_sim/tools/prepare_scanned_models.py --out /some/other/dir
Then rebuild (cb) so the models are installed.

The scanned models are by Google LLC, licensed CC-BY 4.0:
https://creativecommons.org/licenses/by/4.0/
"""
import argparse
import os
import shutil
import urllib.parse
import urllib.request

import cv2

FUEL = 'https://fuel.gazebosim.org/1.0/GoogleResearch/models'
CACHE = os.path.expanduser('~/.gz/fuel/fuel.gazebosim.org/googleresearch/models')
VERSION = '1'
TEXTURE_SIZE = 1024

# local name: (Fuel model name, mesh bounds (min x, min y, max x, max y, height) in metres)
MODELS = {
    'backpack_blue': ('Jansport_School_Backpack_Blue_Streak',
                      (-0.167, -0.182, 0.191, 0.187, 0.44)),
    'backpack_dino': ('Olive_Kids_Dinosaur_Land_Sidekick_Backpack',
                      (-0.155, -0.146, 0.155, 0.146, 0.38)),
    'basket_wicker_large': ('Target_Basket_Medium',
                            (-0.135, -0.134, 0.135, 0.134, 0.217)),
    'basket_wicker_small': ('Threshold_Basket_Natural_Finish_Fabric_Liner_Small',
                            (-0.12, -0.081, 0.12, 0.081, 0.148)),
    'pot_red': ('Down_To_Earth_Orchid_Pot_Ceramic_Red',
                (-0.065, -0.066, 0.065, 0.066, 0.12)),
    'pot_urn': ('Ecoforms_Plant_Container_URN_NAT',
                (-0.074, -0.074, 0.074, 0.074, 0.16)),
    'pot_turquoise': ('Ecoforms_Garden_Pot_GP16ATurquois',
                      (-0.082, -0.082, 0.082, 0.082, 0.161)),
    'waste_basket': ('Hefty_Waste_Basket_Decorative_Bronze_85_liter',
                     (-0.135, -0.102, 0.136, 0.102, 0.3)),
}

FILES = ['meshes/model.obj', 'meshes/model.mtl', 'materials/textures/texture.png']


def fetch(fuel_name, rel_path, dst):
    """Copy one model file from the local Fuel cache, or download it."""
    cached = os.path.join(CACHE, fuel_name.lower(), VERSION, rel_path)
    if os.path.isfile(cached):
        shutil.copyfile(cached, dst)
        return 'cache'
    url = f'{FUEL}/{urllib.parse.quote(fuel_name)}/{VERSION}/files/{rel_path}'
    with urllib.request.urlopen(url, timeout=60) as r, open(dst, 'wb') as f:
        shutil.copyfileobj(r, f)
    return 'download'


def model_sdf(name, fuel_name, bounds):
    x0, y0, x1, y1, h = bounds
    return f"""<?xml version="1.0" ?>
<sdf version="1.11">
  <!-- {fuel_name}, 3D scan by Google LLC, CC-BY 4.0.
       Local copy: texture next to the mesh, resized to {TEXTURE_SIZE} px, box collision. -->
  <model name="{name}">
    <static>true</static>
    <link name="link">
      <visual name="visual">
        <geometry><mesh><uri>meshes/model.obj</uri></mesh></geometry>
      </visual>
      <collision name="collision">
        <pose>{(x0 + x1) / 2:.3f} {(y0 + y1) / 2:.3f} {h / 2:.3f} 0 0 0</pose>
        <geometry><box><size>{x1 - x0:.3f} {y1 - y0:.3f} {h:.3f}</size></box></geometry>
      </collision>
    </link>
  </model>
</sdf>
"""


def model_config(name, fuel_name):
    return f"""<?xml version="1.0" ?>
<model>
  <name>{name}</name>
  <version>1.0</version>
  <sdf version="1.11">model.sdf</sdf>
  <author><name>Google LLC (scan); local copy for ros2-vision-autonomy</name></author>
  <description>Local copy of {FUEL}/{fuel_name} with a {TEXTURE_SIZE} px texture.
License: CC-BY 4.0 (https://creativecommons.org/licenses/by/4.0/).</description>
</model>
"""


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=os.path.join(here, '..', 'models'))
    args = parser.parse_args()
    out = os.path.abspath(args.out)

    for name, (fuel_name, bounds) in MODELS.items():
        mdir = os.path.join(out, name)
        meshes = os.path.join(mdir, 'meshes')
        os.makedirs(meshes, exist_ok=True)

        src_obj = fetch(fuel_name, FILES[0], os.path.join(meshes, 'model.obj'))
        fetch(fuel_name, FILES[1], os.path.join(meshes, 'model.mtl'))
        tmp_tex = os.path.join(meshes, 'texture_full.png')
        fetch(fuel_name, FILES[2], tmp_tex)

        img = cv2.imread(tmp_tex, cv2.IMREAD_COLOR)
        if img is None:
            raise SystemExit(f'Could not read texture for {fuel_name}')
        small = cv2.resize(img, (TEXTURE_SIZE, TEXTURE_SIZE), interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(meshes, 'texture.png'), small)
        os.remove(tmp_tex)

        with open(os.path.join(mdir, 'model.sdf'), 'w') as f:
            f.write(model_sdf(name, fuel_name, bounds))
        with open(os.path.join(mdir, 'model.config'), 'w') as f:
            f.write(model_config(name, fuel_name))
        print(f'{name:22s} <- {fuel_name} ({src_obj}), texture {img.shape[1]} -> {TEXTURE_SIZE} px')

    print(f'\nWrote {len(MODELS)} models to {out}')


if __name__ == '__main__':
    main()
