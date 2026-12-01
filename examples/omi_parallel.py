import os
from glob import glob as gb
import pyFer

ESTACOES = {
    "Alta_Floresta": (-9.871, -56.104),
    "Cuiaba_Miranda": (-15.730, -56.020),
}


def resolver_arquivos_he5(entrada_usuario):
    caminho = os.path.expanduser(entrada_usuario.strip().strip("'\"")).rstrip('/\\')

    if caminho.endswith('.he5'):
        padrao = caminho
    elif os.path.isdir(caminho):
        padrao = os.path.join(caminho, '**', '*.he5')
    elif '*' in caminho or '?' in caminho:
        padrao = os.path.join(caminho, '**', '*.he5')
    else:
        # Se digitar apenas o prefixo (ex: 'OMI'), busca 'OMI*/**/*.he5'
        padrao = os.path.join(f"{caminho}*", '**', '*.he5')

    arquivos = sorted({os.path.abspath(f) for f in gb(padrao, recursive=True) if os.path.isfile(f)})
    return padrao, arquivos


def main():
    print('Informe o prefixo das pastas, o caminho da pasta raiz ou um padrão:')
    print('  Ex. prefixo:      OMI')
    print('  Ex. pasta única:  OMI_Dados_America_do_Sul')
    print('  Ex. pasta raiz:   /caminho/para/dados')
    get_paths = input('Caminho: ')

    padrao_buscado, list_he5s = resolver_arquivos_he5(get_paths)

    if not list_he5s:
        print(f'Nenhum arquivo .he5 encontrado em: {padrao_buscado}')
        return

    print(f'\nTotal de órbitas (.he5) encontradas: {len(list_he5s)}')
    print(f'Estações configuradas ({len(ESTACOES)}): {", ".join(ESTACOES.keys())}\n')

    pyFer.pipeline_omi(
        caminho_dados=list_he5s,
        estacoes=ESTACOES,
        dist_max_graus=0.25,
        pasta_saida="."
    )

    print('\nProcessamento concluído!')


if __name__ == '__main__':
    main()