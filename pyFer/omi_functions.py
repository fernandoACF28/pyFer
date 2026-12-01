import os
import re
import glob
from datetime import datetime
from functools import partial
from concurrent.futures import ProcessPoolExecutor, as_completed

import h5py
import numpy as np
import polars as pl
from scipy.spatial import cKDTree
from tqdm import tqdm

SWATH_BASE = "HDFEOS/SWATHS/Aerosol NearUV Swath"
GEO_GROUP = f"{SWATH_BASE}/Geolocation Fields"
DATA_GROUP = f"{SWATH_BASE}/Data Fields"

REGEX_DATA_OMI = re.compile(r"_(\d{4})m(\d{2})(\d{2})t(\d{2})(\d{2})")


def _calcular_bbox(estacoes, margem):
    coords = np.array(list(estacoes.values()), dtype=np.float64)
    return (
        coords[:, 0].min() - margem,
        coords[:, 0].max() + margem,
        coords[:, 1].min() - margem,
        coords[:, 1].max() + margem,
    )


def extrai_multiplas_estacoes(arquivo_he5, estacoes, dist_max_graus=0.25, bbox=None):
    """Worker: Filtra por bounding box, consulta todas as estações de uma vez e lê só o necessário."""
    match = REGEX_DATA_OMI.search(os.path.basename(arquivo_he5))
    if not match:
        return []

    ano, mes, dia, hora, minuto = map(int, match.groups())
    data_passagem = datetime(ano, mes, dia, hora, minuto, 0)

    if bbox is None:
        bbox = _calcular_bbox(estacoes, dist_max_graus)
    lat_min, lat_max, lon_min, lon_max = bbox

    nomes_estacoes = list(estacoes.keys())
    coords_alvo = np.array(list(estacoes.values()), dtype=np.float64)

    try:
        with h5py.File(arquivo_he5, "r") as f:
            geo = f[GEO_GROUP]

            # 1. Filtro rápido de Latitude (descarta ~50% das órbitas sem ler Longitude)
            lat_matrix = np.squeeze(geo["Latitude"][:])
            if lat_matrix.max() < lat_min or lat_matrix.min() > lat_max:
                return []

            # 2. Filtro rápido de Longitude (descarta o restante fora da área das estações)
            lon_matrix = np.squeeze(geo["Longitude"][:])
            if lon_matrix.max() < lon_min or lon_matrix.min() > lon_max:
                return []

            # 3. Consulta vetorizada de todas as estações simultaneamente
            coords_satelite = np.column_stack((lat_matrix.ravel(), lon_matrix.ravel()))
            arvore = cKDTree(coords_satelite)
            distancias, indices_1d = arvore.query(coords_alvo, k=1)

            estacoes_validas = np.where(distancias <= dist_max_graus)[0]
            if estacoes_validas.size == 0:
                return []

            # 4. Lê os arrays de dados apenas quando há pelo menos 1 estação na órbita
            data = f[DATA_GROUP]
            uvai_arr = np.squeeze(data["UVAerosolIndex"][:])
            qa_arr = np.squeeze(geo["GroundPixelQualityFlags"][:])
            ssa_arr = np.squeeze(data["FinalAerosolSingleScattAlb"][:])
            albedo_arr = np.squeeze(data["SurfaceAlbedo"][:])

            resultados = []
            for idx_est in estacoes_validas:
                linha, coluna = np.unravel_index(indices_1d[idx_est], lat_matrix.shape)

                uvai_bruto = uvai_arr[linha, coluna]
                ssa_bruto = ssa_arr[linha, coluna, 1]
                albedo_bruto = albedo_arr[linha, coluna, 1]
                qa_flag = qa_arr[linha, coluna]

                resultados.append({
                    "Estacao": nomes_estacoes[idx_est],
                    "time": data_passagem,
                    "UVAerosolIndex": float(uvai_bruto) if uvai_bruto > -1000 else None,
                    "SurfaceAlbedo_388": float(albedo_bruto) if albedo_bruto > -1000 else None,
                    "SSA_OMI_388": float(ssa_bruto) if ssa_bruto > -1000 else None,
                    "Distancia_Graus": float(distancias[idx_est]),
                    "QA_Flag": int(qa_flag),
                })

            return resultados

    except Exception as e:
        return [{"arquivo": arquivo_he5, "erro": str(e)}]


def pipeline_omi(caminho_dados, estacoes, dist_max_graus=0.25, pasta_saida=".", max_workers=None):
    """Extrai séries temporais do OMI em paralelo para múltiplas estações e salva em Parquet."""
    if isinstance(caminho_dados, (list, tuple)):
        arquivos_omi = sorted(caminho_dados)
    elif os.path.isdir(caminho_dados):
        arquivos_omi = sorted(glob.glob(os.path.join(caminho_dados, "**", "*.he5"), recursive=True))
    else:
        arquivos_omi = sorted(glob.glob(caminho_dados, recursive=True))

    if not arquivos_omi:
        print(f"Nenhum arquivo .he5 encontrado em: {caminho_dados}")
        return {}

    bbox_global = _calcular_bbox(estacoes, dist_max_graus)
    worker = partial(
        extrai_multiplas_estacoes,
        estacoes=estacoes,
        dist_max_graus=dist_max_graus,
        bbox=bbox_global,
    )

    workers = max_workers or os.cpu_count() or 8
    print(f"Iniciando extração paralela de {len(arquivos_omi)} órbitas ({workers} workers)...")

    resultados_validos = []
    with ProcessPoolExecutor(max_workers=workers) as executor:
        futuros = [executor.submit(worker, arq) for arq in arquivos_omi]
        for futuro in tqdm(as_completed(futuros), total=len(arquivos_omi), desc="Processando OMI"):
            for item in futuro.result():
                if "erro" in item:
                    tqdm.write(f"Erro no arquivo {item['arquivo']}: {item['erro']}")
                else:
                    resultados_validos.append(item)

    print(f"\nExtração concluída: {len(resultados_validos)} registros encontrados.")
    if not resultados_validos:
        return {}

    os.makedirs(pasta_saida, exist_ok=True)
    df_completo = pl.DataFrame(resultados_validos)
    dfs_por_estacao = {}

    for estacao in df_completo["Estacao"].unique().to_list():
        df_estacao = (
            df_completo
            .filter(pl.col("Estacao") == estacao)
            .sort("time")
            .drop_nulls(subset=["UVAerosolIndex"])
            .drop("Estacao")
        )

        if len(df_estacao) > 0:
            caminho_parquet = os.path.join(pasta_saida, f"OMI_{estacao}_UVAI_Completo.parquet")
            df_estacao.write_parquet(caminho_parquet)
            dfs_por_estacao[estacao] = df_estacao
            print(f"-> Salvo: {caminho_parquet} ({len(df_estacao)} órbitas)")
        else:
            print(f"-> Nenhuma órbita útil para {estacao} após remoção de nulos.")

    return dfs_por_estacao