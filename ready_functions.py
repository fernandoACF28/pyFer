# useful packages
import warnings
import earthaccess
import numpy as np 
import pandas as pd
import polars as pl
import seaborn as sns
from tqdm import tqdm
import matplotlib.pyplot as plt
from warnings import filterwarnings
from matplotlib.lines import Line2D
from concurrent.futures import ThreadPoolExecutor
from scipy.stats import linregress, t, gaussian_kde
########################################################################################################
filterwarnings('ignore')
########################################################################################################
# calculate AOD in 550nm using aeronet data ############################################################
def compute_AOD550nm(df,
                    columns_aod=['AOD_440nm', 'AOD_500nm', 'AOD_675nm'],
                    wavelenght_nm=[440, 500, 675],
                    return_columns=None):
    ''' 
    Interpolate AOD to 550 nm using Eck et al. (1999) quadratic log model
    (https://doi.org/10.1029/1999JD900923).
    
    equation: ln(AOD) = beta_2 * (ln lambda)^2 + beta_1 * (ln lambda) + beta_0 
    
    Parameters:
    - df: dataframe with columns of AOD
    - columns_aod: list with name of the AOD columns 
    - wavelenght_nm: list of corresponding wavelengths 
    - return_columns: list of columns to return (optional)
    
    Returns:
    - copy of dataframe with interpolated AOD 550nm: 'AOD_550nm'
    '''
    # 1. checking type
    is_pandas = isinstance(df, pd.DataFrame)
    if is_pandas:
        df = pl.from_pandas(df)
        
    # 2. replacing -999 to None
    df = df.with_columns(pl.col(columns_aod).replace({-999.0: None}))
    
    # 3.  calculate logarithm 
    list_ln_vars = [f'ln_{column}' for column in columns_aod]
    df_new = df.with_columns(
        [pl.col(column).log().alias(name) for column, name in zip(columns_aod, list_ln_vars)]
    )

    # 4. input constants in 
    ln_lambda,ln_target = np.log(wavelenght_nm), np.log(550)

    # Matrix to Polyfit
    y_matrix = df_new.select(pl.col(list_ln_vars)).to_numpy().T
    
    # 5. catching warnings in polyfit
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        coef = np.polyfit(ln_lambda, y_matrix, deg=2)
        
    # Calculate AOD in 550nm
    ln_aod_550 = coef[0] * (ln_target**2) + coef[1] * ln_target + coef[2]
    
    # 6. adding the columns of 550nm
    df_new = df_new.with_columns(pl.Series(name='AOD_550nm', values=np.exp(ln_aod_550)))
    
    # 7. return parameter
    if return_columns is not None: 
        df_new = df_new.select(pl.col(return_columns))
        
    return df_new.to_pandas() if is_pandas else df_new
########################################################################################################
# useful functions to create datetime and merge files with tolerance ###################################
def toDatetime_polars(df):
    if df['time'].dtype != pl.Datetime:
        df = df.with_columns(
            pl.col('time').str.to_datetime(format='%Y-%m-%d %H:%M:%S', strict=False)
        )
    return df
def mergeWith_Tolerance(firstDataframe,
                         secondDataframe,
                         tolerance='1m'):
    
    is_pandas_first = isinstance(firstDataframe,pd.DataFrame) 
    is_pandas_second = isinstance(secondDataframe,pd.DataFrame)
    if is_pandas_first: firstDataframe = pl.from_pandas(firstDataframe)
    if is_pandas_second: secondDataframe = pl.from_pandas(secondDataframe)

    firstDataframe,secondDataframe = toDatetime_polars(firstDataframe).sort('time'),toDatetime_polars(secondDataframe).sort('time')
    final_dataframe = firstDataframe.join_asof(secondDataframe,
                                               on='time',
                                               tolerance=tolerance)
    
    if is_pandas_first or is_pandas_second:   
        return final_dataframe.to_pandas()

    return final_dataframe
########################################################################################################
# Match up variables with condition time ###############################################################
def window_matchup_by_time(df_aeronet, 
                           df_satellite,
                           time_column,
                           target_cols=['AOD_550nm', '440-870_Angstrom_Exponent'],
                           window_radius='15min',
                           min_samples=2):
    
    # checking types
    is_pandas_aero = isinstance(df_aeronet, pd.DataFrame)
    is_pandas_sat = isinstance(df_satellite, pd.DataFrame)
    
    # formating target_cols as list to prevent errors
    if isinstance(target_cols, str):
        target_cols = [target_cols]
    
    if is_pandas_aero:
        df_aero_temp = df_aeronet.copy()
        df_aero_temp[time_column] = pd.to_datetime(df_aero_temp[time_column])
        df_aero = pl.from_pandas(df_aero_temp)
    else:
        df_aero = df_aeronet.clone()
        if df_aero[time_column].dtype != pl.Datetime:
            df_aero = df_aero.with_columns(pl.col(time_column).str.to_datetime(strict=False))

    if is_pandas_sat:
        df_sat_temp = df_satellite.copy()
        df_sat_temp[time_column] = pd.to_datetime(df_sat_temp[time_column])
        df_sat = pl.from_pandas(df_sat_temp)
    else:
        df_sat = df_satellite.clone()
        if df_sat[time_column].dtype != pl.Datetime:
            df_sat = df_sat.with_columns(pl.col(time_column).str.to_datetime(strict=False))

    # calculating radius in microseconds
    win_us = int(pd.Timedelta(window_radius).total_seconds() * 1e6)
    period_str, offset_str = f"{win_us * 2}us", f"-{win_us}us"
    
    # select variables dynamically
    df_aero_subset = df_aero.select([time_column] + target_cols)
    df_sat_times = df_sat.select([time_column])
    
    df_combined = pl.concat([df_aero_subset, df_sat_times], how='diagonal').sort(time_column)
    
    rolling_kwargs = dict(index_column=time_column,
                          period=period_str,
                          offset=offset_str,
                          closed='both')
    agg_exprs = []
    for col in target_cols:
        agg_exprs.append(pl.col(col).mean().alias(f'{col}_mean'))
        agg_exprs.append(pl.col(col).std().alias(f'{col}_std'))
    
    # use the first target column as the reference to count valid samples
    reference_col = target_cols[0]
    agg_exprs.append(pl.col(reference_col).drop_nulls().count().alias('n_samples'))
    # ------------------------------
    
    try:
        df_stats = df_combined.rolling(**rolling_kwargs).agg(agg_exprs)
    except AttributeError:
        df_stats = df_combined.group_by_rolling(**rolling_kwargs).agg(agg_exprs)

    # filter min samples
    df_stats = df_stats.filter(pl.col('n_samples') >= min_samples)
    
    # keeping only exact satellite times
    df_sat_times_unique = df_sat.select([time_column]).unique()
    df_stats = df_stats.join(df_sat_times_unique, on=time_column, how='inner').unique(subset=[time_column])

    # appending window boundaries
    df_stats = df_stats.with_columns([
        (pl.col(time_column) - pl.duration(microseconds=win_us)).alias('window_start'),
        (pl.col(time_column) + pl.duration(microseconds=win_us)).alias('window_end')
    ])

    df_merged = df_sat.join(df_stats, on=time_column, how='left')

    if is_pandas_aero or is_pandas_sat:
        return df_merged.to_pandas()
        
    return df_merged
########################################################################################################
# create datetime column if your data don't have datetime column #######################################
def add_column_time_AERONET(dataframe):
    is_pandas = isinstance(dataframe,pd.DataFrame)
    if is_pandas:
        dataframe = pl.from_pandas(dataframe)

    final_dataframe = dataframe.with_columns((pl.col('Date(dd:mm:yyyy)')+' '+pl.col('Time(hh:mm:ss)'))
                                .alias('time')
                                .str
                                .to_datetime(format='%d:%m:%Y %H:%M:%S'))
    
    return final_dataframe.to_pandas() if is_pandas else final_dataframe
########################################################################################################
# This function is useful for create a temporal series for do download.
########################################################################################################
def date_list_range(start_date,
                    end_date,
                    start_time,
                    end_time):
    dataframes_list = []
    date_range = pd.date_range(start=start_date,
                               end=end_date)
    for date in date_range:
        df = pd.DataFrame({
            'temporal_start': [f'{date.date()}T{start_time}'],
            'temporal_end': [f'{date.date()}T{end_time}']
        })
        dataframes_list.append(df)
    return dataframes_list
########################################################################################################
#  This fuction is useful for download of products from NASA. ##########################################
