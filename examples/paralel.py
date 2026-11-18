import os
import glob
from concurrent.futures import ProcessPoolExecutor, as_completed
# Certifique-se de importar o seu módulo pyFer que contém a função pipeline_multiple_files otimizada
import pyFer

# 1. Dicionário de Metadados Físicos (Agora incluindo o hdf_index)
maiac_metadata = {
    # Gaveta 0: Estado do Aerossol e Termodinâmica
    'Optical_Depth_047':    {'_FillValue': -28672,   'scale_factor': 0.001,  'hdf_index': 0},
    'Optical_Depth_055':    {'_FillValue': -28672,   'scale_factor': 0.001,  'hdf_index': 0},
    'AOD_Uncertainty':      {'_FillValue': -28672,   'scale_factor': 0.0001, 'hdf_index': 0},
    'Column_WV':            {'_FillValue': -28672,   'scale_factor': 0.001,  'hdf_index': 0},
    'AngstromExp_470-780':  {'_FillValue': -28672,   'scale_factor': 1.0,    'hdf_index': 0},
    
    # Gaveta 1: Geometria de Visualização e Iluminação
    'cosVZA':               {'_FillValue': -28672,   'scale_factor': 0.0001, 'hdf_index': 1},
    'RelAZ':                {'_FillValue': -28672,   'scale_factor': 0.01,   'hdf_index': 1},
    'Scattering_Angle':     {'_FillValue': -28672,   'scale_factor': 0.01,   'hdf_index': 1},
    'cosSZA':               {'_FillValue': -28672,   'scale_factor': 0.0001, 'hdf_index': 1}
}

# 2. A Função Worker para Paralelismo
def processa_arquivo_maiac(args):
    """
    Função empacotadora para rodar no ProcessPoolExecutor.
    Recebe um único arquivo e extrai todas as variáveis necessárias dele.
    """
    idx, file = args
    resultados = []
    
    for var, props in maiac_metadata.items():
        nome_produto = f"MCD19A2_{var}"
        try:
            pyFer.pipeline_multiple_files(
                path_HDF=file,
                var_ds=var,
                coordinate_time='time',
                dict_stations={'SP':(-23.561500,-46.734983)},
                window_sizes=[1, 3, 6, 9],
                year='ALL', # Como você está rodando tudo, 'ALL' ou ano dinâmico serve
                index_iteraction=str(idx),
                product_name=nome_produto,
                _FillValue=props['_FillValue'],
                hdf_index=props['hdf_index'], # O índice dinâmico (0 ou 1) entra aqui!
                scale_factor=props['scale_factor']
            )
            resultados.append((var, "Sucesso"))
        except Exception as e:
            resultados.append((var, f"Erro: {str(e)}"))
            
    return idx, file, resultados

# 3. Bloco Principal de Execução
def main():
    # Defina o caminho para a sua pasta de arquivos do MAIAC
    caminho_arquivos = 'MCD19A2_2003_to_2003/*.hdf' 
    list_hdfs = glob.glob(caminho_arquivos)
    
    if not list_hdfs:
        print(f"Nenhum arquivo encontrado em {caminho_arquivos}.")
        return

    # Limpeza da pasta de output para evitar mistura de schemas
    os.makedirs('Parquet_datas', exist_ok=True)
    for f in glob.glob('Parquet_datas/*.parquet'):
        os.remove(f)
    print("Pasta de output sanitizada.")

    tarefas = [(idx, file) for idx, file in enumerate(list_hdfs)]
    print(f"Iniciando processamento paralelo de {len(list_hdfs)} arquivos MAIAC...")
    print(f"Extraindo {len(maiac_metadata)} variáveis por arquivo.")

    # Execução Paralela
    with ProcessPoolExecutor() as executor:
        futuros = [executor.submit(processa_arquivo_maiac, t) for t in tarefas]
        
        for futuro in as_completed(futuros):
            idx, file, resultados = futuro.result()
            
            # Checagem rápida de integridade: se muitos derem erro, é bom imprimir
            erros = [r for r in resultados if "Erro" in r[1]]
            if erros:
                print(f"Atenção no arquivo {idx}: {erros}")

    print("\nProcessamento MAIAC concluído com sucesso!")

if __name__ == '__main__':
    main()