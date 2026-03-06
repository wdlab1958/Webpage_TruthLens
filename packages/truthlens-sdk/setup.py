from setuptools import setup, find_packages

setup(
    name="truthlens",
    version="1.0.0",
    description="TruthLens Deepfake Detection SDK",
    author="WDLab",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=["httpx>=0.25.0"],
)
