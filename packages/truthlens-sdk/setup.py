from setuptools import setup, find_packages

setup(
    name="truthlens",
    version="4.5.0",  # keep in sync with the repo-root VERSION file
    description="TruthLens Deepfake Detection SDK",
    author="WDLAB",
    license="WDLAB Commercial Software License",
    license_files=[],
    classifiers=["License :: Other/Proprietary License"],
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=["httpx>=0.25.0"],
)
