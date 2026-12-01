########################################################################################################
########################################################################################################
########################################################################################################
########################################################################################################
################# This functions is useful METRIC GET ACCURRACY OF a product of RETRIEVAL  #############
def EE(aod_station, 
                       aod_estimated,
                       val_percent=0.15):
    """
    aod_station: insert aod_reference_station
    aod_estimed: insert aod_estimated
    val_percent: the percent of error
    Checking the envelope of AOD estimated between the expected error (EE),
    about this criteria: AOD - EE <= AOD_modelo <= AOD + EE
    where EE = 0.05 + 0.1 * AOD. https://darktarget.gsfc.nasa.gov/content/what-estimated-error-aod-dark-target-product
    """
    aod_station,aod_estimated = aod_station,aod_estimated
    expected_error = 0.05 + val_percent * aod_station
    lower_bound = aod_station - expected_error
    upper_bound = aod_station + expected_error
    within_envelope = (aod_estimated >= lower_bound) & (aod_estimated <= upper_bound)
    proportion_within_envelope = within_envelope.sum() / len(within_envelope)
    return proportion_within_envelope*100
########################################################################################################
########################################################################################################
########################################################################################################
########################################################################################################
############################## RMSE METRIC #############################################################
import numpy as np
def RMSE(x, y):
    return float(np.sqrt(np.mean((x - y) ** 2)))
########################################################################################################
########################################################################################################
########################################################################################################
########################################################################################################