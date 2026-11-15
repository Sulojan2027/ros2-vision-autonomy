from setuptools import find_packages, setup
import glob
import os

package_name = 'vision_sim'


def install_tree(src, dst):
    """data_files entries for every file under src, keeping the folder layout."""
    entries = []
    for root, _, files in os.walk(src):
        if files:
            rel = os.path.relpath(root, src)
            target = dst if rel == '.' else os.path.join(dst, rel)
            entries.append((target, [os.path.join(root, f) for f in files]))
    return entries

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob.glob("launch/*.launch.py")),
        ('share/' + package_name + '/config', glob.glob("config/*.yaml")),
        ('share/' + package_name + '/worlds', glob.glob("worlds/*.sdf")),
        ('share/' + package_name + '/worlds/textures', glob.glob("worlds/textures/*.png")),
        # Local Gazebo models (made by tools/prepare_scanned_models.py, not in Git)
        *install_tree('models', 'share/' + package_name + '/models'),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='sulojan',
    maintainer_email='sulojanrajkumar@gmail.com',
    description='Simulation Model package',
    license='Apache-2.0',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
        ],
    },
)
