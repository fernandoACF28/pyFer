import os
import numpy as np
import pandas as pd
import rioxarray as rxr
from pyproj import CRS, Transformer
from datetime import datetime, timedelta
from concurrent.futures import ProcessPoolExecutor, as_completed
BITMASKS = {
    "Cloud Mask": {
        "bit_offset": 0,
        "bit_length": 3,
        "values": {
            "undefined": 0b000,
            "clear": 0b001,
            "possibly_cloudy": 0b010,
            "cloudy": 0b011,
            "cloud_shadow": 0b101,
            "hot_spot": 0b110,
            "water_sediments": 0b111,
        },
    },
    "Land/Water Mask": {
        "bit_offset": 3,
        "bit_length": 2,
        "values": {
            "land": 0b00,
            "water": 0b01,
            "snow": 0b10,
            "ice": 0b11,
        },
    },
    "Glint Mask": {
        "bit_offset": 12,
        "bit_length": 1,
        "values": {
            "no_glint": 0b0,
            "glint": 0b1,
        },
    },
    "QA AOD": {
        "bit_offset": 8,
        "bit_length": 4,
        "values": {
            "best_quality": 0b0000,
            "Water_sediments":0b0001,
            "neighbor_cloud_one":0b0011,
            "neighbor_cloud_taller_one":0b0100,
            "no_retrieval_cloudy":0b0101,
            "aod_retrieved_CM_cloudy": 0b1011
        },
    },
    }

def lat_to_Sinusoidal(coor: tuple[float, float]):
    """
    Converte coordenadas geográficas (lat, lon) para projeção sinusoidal (x, y em metros)
    """
    wkt = """PROJCS["unnamed",GEOGCS["Unknown datum based upon the custom spheroid",
        DATUM["Not specified (based on custom spheroid)",
        SPHEROID["Custom spheroid",6371007.181,0]],
        PRIMEM["Greenwich",0],
        UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]]],
        PROJECTION["Sinusoidal"],
        PARAMETER["longitude_of_center",0],
        PARAMETER["false_easting",0],
        PARAMETER["false_northing",0],
        UNIT["Meter",1],
        AXIS["Easting",EAST],
        AXIS["Northing",NORTH]]"""
        
    crs_sinu = CRS.from_wkt(wkt)
    crs_geo = CRS.from_proj4("+proj=longlat +datum=WGS84 +no_defs")
    transformer = Transformer.from_crs(crs_geo, crs_sinu, always_xy=True)
    
    # Transformer com always_xy=True recebe (lon, lat) e retorna (x_meters, y_meters)
    lon, lat = coor[1], coor[0]
    x_meters, y_meters = transformer.transform(lon, lat)
    
    return x_meters, y_meters

def extract_time(data_str: str):
    """Otimizado com matemática direta de datetime"""
    year = int(data_str[:4])
    julian_day = int(data_str[4:7])
    hour = int(data_str[7:9])
    minute = int(data_str[9:11]) 
    
    # Retorna o objeto datetime nativo
    return datetime(year, 1, 1) + timedelta(days=julian_day - 1, hours=hour, minutes=minute)

def valid_windows(number):
    number += 2  
    return int((number**2 - 1) / 2)

def select_pixels(ds, x_target: float, y_target: float, window_size: int):
    """Operando estritamente em 'x' e 'y' originais do HDF4"""
    # Usando o numpy direto nos valores do xarray para achar o índice mais rápido
    x_idx = np.abs(ds.x.values - x_target).argmin()
    y_idx = np.abs(ds.y.values - y_target).argmin()
    
    y_start = max(0, y_idx - window_size)
    y_end = min(len(ds.y), y_idx + window_size + 1)
    x_start = max(0, x_idx - window_size)
    x_end = min(len(ds.x), x_idx + window_size + 1)
    
    # Note que no rioxarray a ordem natural das matrizes espaciais é (y, x)
    return ds.isel(y=slice(y_start, y_end), x=slice(x_start, x_end))

def filter_data(path_hdf, var, fillValue, scale_factor, index_hdf):
    ds = rxr.open_rasterio(path_hdf)[index_hdf]
    new_ds = ds[var].where(ds[var] != fillValue) * scale_factor
    if 'AOD_QA' in ds.data_vars:
        qa = ds['AOD_QA']
        qa_aod = ((qa >> 8) & 0b1111) == 0b0000
        cloud_clear = (qa & 0b00000111) == 0b001
        no_glint = ((qa >> 12) & 0b1) == 0
        on_land = ((qa >> 3) & 0b11) == 0b00
        mask_ideal = qa_aod & cloud_clear & no_glint & on_land
        new_ds = new_ds.where(mask_ideal)
    lista = ds.attrs.get('Orbit_time_stamp').split(' ')
    lista_datas = [extract_time(k[:-1]) for k in lista if len(k) > 0]
    
    new_ds = new_ds.assign_coords(band=("band", lista_datas))
    new_ds = new_ds.rename({'band': 'time'})
    
    return new_ds

def pipeline_multiple_files(path_HDF: str, var_ds: str, hdf_index: int, coordinate_time: str,
                            dict_stations: dict, window_sizes: list[int], year: str, 
                            index_iteraction: str, product_name: str, _FillValue: int, scale_factor: float):
    
    ds = filter_data(path_HDF, var_ds, _FillValue, scale_factor, hdf_index)
    data_list = []
    size_time = len(ds.time)
    
    for station_name, coords in dict_stations.items():
        # Pegamos o X e Y em metros da projeção Sinusoidal
        x_station, y_station = lat_to_Sinusoidal(coords)
        
        for i_time in range(size_time):
            dictionary_station = {
                'station': station_name,
                coordinate_time: ds[coordinate_time].values[i_time]
            }
            
            sequence_broken = False
            for win in sorted(window_sizes):
                if sequence_broken:
                    dictionary_station[f'mean_px_{win}x{win}'] = np.nan
                    dictionary_station[f'std_px_{win}x{win}'] = np.nan
                    continue
                
                ds_filled = select_pixels(ds, x_station, y_station, win)
                arr = ds_filled.isel(time=i_time).values
                
                # count_nonzero é mais rápido que np.sum() para matrizes booleanas
                valid_pixels = np.count_nonzero(~np.isnan(arr))
                valid_win = valid_windows(win)
                
                # O valor central na matriz extraída sempre estará no índice [win, win]
                center_value = arr[win, win]
                
                if not np.isnan(center_value):
                    dictionary_station[var_ds] = center_value
                    if valid_pixels >= valid_win:
                        # Cálculo ultrarrápido ignorando o Xarray
                        dictionary_station[f'{var_ds}_mean_px_{win}x{win}'] = np.nanmean(arr)
                        dictionary_station[f'{var_ds}_std_px_{win}x{win}'] = np.nanstd(arr)
                
            data_list.append(dictionary_station)
    
    # Só salva o parquet se houver dados
    if data_list:
        df = pd.DataFrame(data_list)
        os.makedirs('Parquet_datas', exist_ok=True)     
        df.to_parquet(f'Parquet_datas/{product_name}_{year}_{index_iteraction}.parquet', index=False)