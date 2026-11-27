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
    "sortDefinition": {"sort": [{
        "field": {"Measure": {"Expression": {
            "SourceRef": {"Entity": "NasjonaleProver"}},
            "Property": "Akademisk indeks"}},
        "direction": "Descending"}]},
}

v['visual']['visualContainerObjects'] = {"title": [{"properties": {
    "show": {"expr": {"Literal": {"Value": "true"}}},
    "text": {"expr": {"Literal": {"Value":
        "'Beste skoler – akademisk indeks* (regning 60 / lesing 30 / engelsk 10)'"}}},
    "fontSize": {"expr": {"Literal": {"Value": "12D"}}},
}}]}

p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
print('table_topp_skoler re-ranked by Akademisk indeks*')
