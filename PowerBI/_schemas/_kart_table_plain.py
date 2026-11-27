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
            meas("Elevtall", "Antall elever", fmt="#,##0"),
            meas("Skoler", "Antall ansatte", fmt="#,##0"),
            meas("Skoler", "Elever per ansatt", fmt="0.0"),
        ]}
    },
    "sortDefinition": {"sort": [{
        "field": {"Measure": {"Expression": {
            "SourceRef": {"Entity": "Elevtall"}}, "Property": "Antall elever"}},
        "direction": "Descending"}]},
}

v['visual']['visualContainerObjects'] = {"title": [{"properties": {
    "show": {"expr": {"Literal": {"Value": "true"}}},
    "text": {"expr": {"Literal": {"Value": "'Skoler – elever og ansatte'"}}},
    "fontSize": {"expr": {"Literal": {"Value": "12D"}}},
}}]}
# no index on this page -> no index tooltip either
v['visual'].get('visualContainerObjects', {}).pop('visualTooltip', None)

p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
print('kart table now:',
      [pr.get('displayName') for pr in
       v['visual']['query']['queryState']['Values']['projections']])
