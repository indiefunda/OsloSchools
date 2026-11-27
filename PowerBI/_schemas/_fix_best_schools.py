import json
from pathlib import Path

p = Path('PowerBI/Report.Report/definition/pages/kart/visuals/'
         'table_topp_skoler/visual.json')
v = json.loads(p.read_text(encoding='utf-8'))


def col(entity, prop):
    return {"field": {"Column": {"Expression": {"SourceRef": {"Entity": entity}},
                                 "Property": prop}},
            "queryRef": f"{entity}.{prop}",
            "nativeQueryRef": prop,
            "displayName": prop}


def meas(entity, prop, display=None, fmt=None):
    d = {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": entity}},
                               "Property": prop}},
         "queryRef": f"{entity}.{prop}",
         "nativeQueryRef": prop,
         "displayName": display or prop}
    if fmt:
        d["format"] = fmt
    return d


idx_field = {"Measure": {"Expression": {"SourceRef": {
    "Entity": "NasjonaleProver"}}, "Property": "Akademisk indeks"}}

v['visual']['query'] = {
    "queryState": {
        "Values": {"projections": [
            col("Skoler", "navn"),
            col("Skoler", "kommunenavn"),
            meas("NasjonaleProver", "Akademisk indeks",
                 display="Akademisk indeks*", fmt="0.0"),
            meas("Elevtall", "Antall elever", fmt="#,##0"),
        ]}
    },
    "sortDefinition": {"sort": [{"field": idx_field,
                                 "direction": "Descending"}]},
}

t = v['visual']['visualContainerObjects']['title'][0]
t['properties']['text']['expr']['Literal']['Value'] = (
    "'Beste skoler – akademisk indeks* (regning 50 / lesing 30 / engelsk 20)'")

p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
print('table_topp_skoler rewritten: ranked by Akademisk indeks*')
