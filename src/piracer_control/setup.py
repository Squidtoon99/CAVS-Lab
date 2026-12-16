from setuptools import find_packages, setup

package_name = 'piracer_control'
setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='CAVS Lab',
    maintainer_email='maintainer@example.com',
    description='PiRacer Pro ROS 2 drive command subscriber',
    license='MIT',
    entry_points={'console_scripts': [
        'drive_subscriber = piracer_control.node:main',
        'command_sender = piracer_control.relay:sender_main',
        'command_receiver = piracer_control.relay:receiver_main',
        'scalexio_adapter = piracer_control.scalexio_adapter:main',
        'track_adapter = piracer_control.track_adapter:main',
    ]},
)
