# Until Packages

This package provides utilities for downloading and extracting temporal series from HDF files, specifically for NASA data.

First it's necessary prepare your environment!!!!

Install in your virtual enviroment (use python version 3.11)
``` bash 
conda create -n name_your_enviroment python=3.11
```

First install the package manager ultra violet (uv) in your virtual environment.

``` bash 
pip install uv
```

For all the libraries:

``` bash 
uv pip install tqdm earthaccess seaborn pyarrow fastparquet polars ipykernel h5py
```
for the libraries gdal and libgdal-hdf4 you need install using conda.
``` bash 
conda install -c conda-forge --override-channels --force-reinstall rioxarray libgdal-hdf4
```

Install library
```
uv pip install git+https://github.com/fernandoACF28/pyFer.git

```