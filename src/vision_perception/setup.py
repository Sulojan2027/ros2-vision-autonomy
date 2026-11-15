from setuptools import find_packages, setup

package_name = 'vision_perception'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='sulojan',
    maintainer_email='sulojanrajkumar@gmail.com',
    description='Color detecting package',
    license='Apache-2.0',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            "color_detector = vision_perception.color_detector:main",
            "yolo_detector = vision_perception.yolo_detector:main",
            "depth_probe = vision_perception.depth_probe:main",
        ],
    },
)
