from setuptools import find_packages, setup

setup(
    name="llmaudit",
    version="0.1.0",
    python_requires=">=3.10",
    packages=find_packages(include=["cli", "profiles", "benchmarks", "experiment", "experiment.*",
                                    "assessment", "assessment.*"]),
    package_data={"profiles": ["*.yaml"], "benchmarks": ["systems.yaml", "private/*.yaml"]},
    include_package_data=False,
    install_requires=["PyYAML>=6"],
    license_files=["LICENSE", "NOTICE", "licenses/*.txt"],
    entry_points={"console_scripts": ["llmaudit=cli.__main__:main"]},
)
