from setuptools import setup, find_packages

setup(
    name="pyFer",
    version="0.1",
    packages=find_packages(),
    install_requires=['polars',
                      'pandas',
                      'h5py',
                      'numpy',
                      'seaborn',
                      'tqdm',
                      'ipywidgets'],
    author="Fernando Fernandes",
    author_email="fernando.allysson@usp.br",
    description="this is a package with util functions",
    url="https://github.com/fernandoACF28/pyFer",
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
    ],
)
