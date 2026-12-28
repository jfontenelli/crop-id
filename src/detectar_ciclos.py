"""Detecta o início e o fim dos ciclos agrícolas na série de NDVI de cada talhão.

Uso:
    python src/detectar_ciclos.py data/tabelas/series_piloto_30.csv resultados/ciclos_auto_piloto.csv
    python src/detectar_ciclos.py data/tabelas/series_piloto_30.csv resultados/ciclos_auto_piloto.csv \
        --validar data/tabelas/ciclos_piloto_30_revisado.csv

Entrada: CSV com as colunas fkey, data, NDVI (uma linha por imagem limpa).
"""
import argparse

import numpy as np
import pandas as pd

PICO_MIN = 0.40     # NDVI mínimo para existir um ciclo
FRAC_INICIO = 0.10  # início: último ponto até base + 10% da amplitude
FRAC_FIM = 0.15     # fim: primeiro ponto até base + 15% da amplitude
QUEDA_NUVEM = 0.12  # queda isolada maior que isso é tratada como nuvem


def tirar_quedas(serie):
    """Remove quedas isoladas entre imagens próximas (nuvem que escapou do filtro)."""
    for _ in range(2):
        v, t = serie.values, serie.index
        manter = np.ones(len(serie), bool)
        for i in range(1, len(serie) - 1):
            perto = (t[i + 1] - t[i - 1]).days <= 40
            if perto and v[i] < min(v[i - 1], v[i + 1]) - QUEDA_NUVEM:
                manter[i] = False
        serie = serie[manter]
    return serie


def detectar(serie):
    """Devolve a lista de ciclos de um talhão. `serie`: NDVI indexado por data."""
    serie = tirar_quedas(serie.sort_index())
    v, t, n = serie.values, serie.index, len(serie)

    # Trechos seguidos com NDVI acima do mínimo
    trechos, i = [], 0
    while i < n:
        if v[i] >= PICO_MIN:
            j = i
            while j + 1 < n and v[j + 1] >= PICO_MIN:
                j += 1
            trechos.append((i, j))
            i = j + 1
        else:
            i += 1

    ciclos = []
    for q, (i, j) in enumerate(trechos):
        pico = v[i:j + 1].max()
        antes = range(trechos[q - 1][1] + 1 if q else 0, i)
        depois = range(j + 1, trechos[q + 1][0] if q + 1 < len(trechos) else n)

        inicio = fim = pd.NaT  # vazio se a série começa ou termina já verde
        if len(antes):
            base = v[antes.start:antes.stop].min()
            inicio = t[[x for x in antes if v[x] <= base + FRAC_INICIO * (pico - base)][-1]]
        if len(depois):
            base = v[depois.start:depois.stop].min()
            fim = t[[x for x in depois if v[x] <= base + FRAC_FIM * (pico - base)][0]]
        ciclos.append({'inicio': inicio, 'fim': fim, 'pico': round(float(pico), 3),
                       'n_imagens_verdes': j - i + 1})
    return ciclos


def detectar_todos(series):
    # Dois tiles podem cobrir o mesmo talhão no mesmo dia: fica a mediana
    series = series.groupby(['fkey', 'data'], as_index=False).NDVI.median()
    linhas = []
    for fkey, g in series.groupby('fkey'):
        for k, c in enumerate(detectar(g.set_index('data').NDVI), start=1):
            linhas.append({'fkey': fkey, 'ciclo': k, **c})
    return pd.DataFrame(linhas)


def validar(auto, manual):
    """Compara com as marcações manuais: cada ciclo manual com o automático de maior sobreposição."""
    difs = []
    for r in manual.dropna(subset=['inicio', 'fim']).itertuples():
        a = auto[(auto.fkey == r.fkey) & auto.inicio.notna() & auto.fim.notna()]
        sobra = [(min(r.fim, x.fim) - max(r.inicio, x.inicio)).days for x in a.itertuples()]
        if not sobra or max(sobra) <= 0:
            difs.append((r.fkey, r.crop_id, np.nan, np.nan))
            continue
        x = a.iloc[int(np.argmax(sobra))]
        difs.append((r.fkey, r.crop_id, (x.inicio - r.inicio).days, (x.fim - r.fim).days))
    d = pd.DataFrame(difs, columns=['fkey', 'crop_id', 'dif_inicio', 'dif_fim'])
    print(f'Ciclos manuais: {len(d)} | não encontrados: {d.dif_inicio.isna().sum()}')
    for c in ('dif_inicio', 'dif_fim'):
        a = d[c].abs()
        print(f'{c}: iguais {(a == 0).sum()}, até 15 dias {(a <= 15).sum()}, maior {a.max():.0f} dias')
    print(d[(d[['dif_inicio', 'dif_fim']].abs() > 15).any(axis=1)].to_string(index=False))
    return d


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('series')
    p.add_argument('saida')
    p.add_argument('--validar', help='CSV com as marcações manuais')
    args = p.parse_args()

    auto = detectar_todos(pd.read_csv(args.series, parse_dates=['data']))
    auto.to_csv(args.saida, index=False)
    print(f'{auto.fkey.nunique()} talhões, {len(auto)} ciclos -> {args.saida}')
    if args.validar:
        validar(auto, pd.read_csv(args.validar, parse_dates=['inicio', 'fim']))
