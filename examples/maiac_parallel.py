import os
import re
import pyFer
from glob import glob as gb
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed

metadata = {
    'Optical_Depth_047':    {'_FillValue': -28672,   'scale_factor': 0.001,  'hdf_index': 0},
    'Optical_Depth_055':    {'_FillValue': -28672,   'scale_factor': 0.001,  'hdf_index': 0},
    'AOD_Uncertainty':      {'_FillValue': -28672,   'scale_factor': 0.0001, 'hdf_index': 0},
    'Column_WV':            {'_FillValue': -28672,   'scale_factor': 0.001,  'hdf_index': 0},
    'AngstromExp_470-780':  {'_FillValue': -28672,   'scale_factor': 1.0,    'hdf_index': 0},
    'cosVZA':               {'_FillValue': -28672,   'scale_factor': 0.0001, 'hdf_index': 1},
    'RelAZ':                {'_FillValue': -28672,   'scale_factor': 0.01,   'hdf_index': 1},
    'Scattering_Angle':     {'_FillValue': -28672,   'scale_factor': 0.01,   'hdf_index': 1},
    'cosSZA':               {'_FillValue': -28672,   'scale_factor': 0.0001, 'hdf_index': 1}
}


def extrair_nome_produto(caminho_arquivo):
    return os.path.basename(caminho_arquivo).split('.')[0]


def extrair_ano(caminho_arquivo):
    nome_arquivo = os.path.basename(caminho_arquivo)

    match_nasa = re.search(r'\.A(\d{4})\d{3}\.', nome_arquivo)
    if match_nasa:
        return match_nasa.group(1)

    match_pasta = re.search(r'(19\d{2}|20\d{2})', caminho_arquivo)
    if match_pasta:
        return match_pasta.group(1)

    return 'ALL'


def processa_arquivo(args):
    idx_ano, ano, file_abs, diretorio_base = args
    resultados = []
    prefixo_produto = extrair_nome_produto(file_abs)

    pasta_ano = os.path.join(diretorio_base, str(ano))
    os.makedirs(pasta_ano, exist_ok=True)

    os.chdir(pasta_ano)
    try:
        for var, props in metadata.items():
            nome_produto = f"{prefixo_produto}_{var}"
            try:
                pyFer.pipeline_multiple_files(
                    path_HDF=file_abs,
                    var_ds=var,
                    coordinate_time='time',
                    dict_stations={'SP': (-23.561500, -46.734983)},
                    window_sizes=[1, 3, 6, 9],
                    year=ano,
                    index_iteraction=str(idx_ano),
                    product_name=nome_produto,
                    _FillValue=props['_FillValue'],
                    hdf_index=props['hdf_index'],
                    scale_factor=props['scale_factor']
                )
                resultados.append((var, "Sucesso"))
            except Exception as e:
                resultados.append((var, f"Erro: {str(e)}"))
    finally:
        os.chdir(diretorio_base)

    return idx_ano, ano, file_abs, resultados


def resolver_arquivos_hdf(entrada_usuario):
    caminho = os.path.expanduser(entrada_usuario.strip().strip("'\"")).rstrip('/\\')

    if caminho.endswith('.hdf'):
        padrao = caminho
    elif os.path.isdir(caminho):
        padrao = os.path.join(caminho, '**', '*.hdf')
    elif '*' in caminho or '?' in caminho:
        padrao = os.path.join(caminho, '**', '*.hdf')
    else:
        padrao = os.path.join(f"{caminho}*", '**', '*.hdf')

    # Converte para caminho absoluto para não quebrar quando os workers mudarem de pasta
    arquivos = sorted({os.path.abspath(f) for f in gb(padrao, recursive=True) if os.path.isfile(f)})
    return padrao, arquivos


def main():
    print('Informe o prefixo das pastas, o caminho da pasta raiz ou um padrão:')
    print('  Ex. prefixo:      MCD19A2')
    print('  Ex. pasta única:  MCD19A2_2003_to_2003')
    print('  Ex. pasta raiz:   /caminho/para/dados')
    get_paths = input('Caminho: ')

    padrao_buscado, list_hdfs = resolver_arquivos_hdf(get_paths)

    if not list_hdfs:
        print(f'Nenhum arquivo .hdf encontrado em: {padrao_buscado}')
        return


    diretorio_base = os.getcwd()

    contadores_por_ano = defaultdict(int)
    resumo_por_ano = defaultdict(int)
    tarefas = []

    for file_abs in list_hdfs:
        produto = extrair_nome_produto(file_abs)
        ano = extrair_ano(file_abs)
        idx_ano = contadores_por_ano[(produto, ano)]
        contadores_por_ano[(produto, ano)] += 1
        resumo_por_ano[(produto, ano)] += 1
        tarefas.append((idx_ano, ano, file_abs, diretorio_base))

    print(f'\nTotal de arquivos encontrados: {len(list_hdfs)}')
    for (produto, ano), qtd in sorted(resumo_por_ano.items()):
        print(f'  - {produto} | Ano {ano}: {qtd} arquivo(s) -> salvará em ./{ano}/')
    print(f'Extraindo {len(metadata)} variáveis por arquivo...\n')

    with ProcessPoolExecutor() as executor:
        futuros = [executor.submit(processa_arquivo, t) for t in tarefas]

        for futuro in as_completed(futuros):
            idx_ano, ano, file_abs, resultados = futuro.result()
            erros = [r for r in resultados if 'Erro' in r[1]]
            if erros:
                print(f'Atenção [Ano {ano} | idx {idx_ano} | {os.path.basename(file_abs)}]: {erros}')

    print('\nProcessamento concluído!')


if __name__ == '__main__':
    main()