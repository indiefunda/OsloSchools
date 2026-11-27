import pandas as pd

d = pd.read_parquet('gold/dim_school.parquet')
unk = d[(d['er_grunnskole']) & (~d['er_videregaaende']) & (~d['er_spesialskole'])]
print('grunnskole, no VGS, no special:', len(unk))
el = set(pd.read_parquet('gold/fact_elever.parquet')['school_key'])
an = set(pd.read_parquet('gold/fact_ansatte.parquet')['school_key'])
gr = set(pd.read_parquet('gold/fact_grades.parquet')['school_key'])
for _, r in unk.iterrows():
    k = r['school_key']
    print('  %-45s elev=%-5s ansatte=%-5s grades=%-5s' % (
        str(r['navn'])[:45], k in el, k in an, k in gr))
