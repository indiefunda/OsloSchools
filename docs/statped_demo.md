# Statped-demo — OsloSchools Power BI

Dette dokumentet er dreieboka for intervjudemoen: hva du åpner, hva du sier,
og hvordan løsningen knytter seg til rollen som seniorrådgiver innen
virksomhetsstyring, statistikk og analyse.

---

## 1. Hva demoen er (30 sekunder)

«Jeg har bygget et komplett, etterprøvbart dataløp fra åpne offentlige API-er —
Udirs skoleregister (NSR), Elevundersøkelsen, GSI og statistikkportalen (USS) +
SSB Klass — og en Power BI-rapport med **10 leder-/analysesider**, kart,
kvalitetsmatrise og 51 kvalitetssikrede DAX-mål for **455 grunnskoler** i Oslo
og Akershus. Alt er fil-basert (Bronze JSON → Silver/Gold Parquet → CSV → PBIP),
kan oppdateres med ett klikk via `start.bat`, og hver kjøring avsluttes med en
automatisk kvalitetssjekk av dataintegritet, prikking, relasjoner og
Power BI-skjemaer.»

---

## 2. Slik åpner og oppdaterer du rapporten (2 minutter)

1. **Kjør oppdateringen (valgfritt før demo):**
   - Dobbelklikk `start.bat` (åpner `http://127.0.0.1:8785`).
   - Klikk **▶ Kjør full oppdatering** (eller **⚡ Kun lokal rebuild** for
     rask lokal regenerering + kvalitetssjekk på ca. 30 sekunder).
   - Fremdrift vises live med fremdriftslinje i nettleseren **og** fortløpende
     i konsollvinduet.
2. **Første gang i Power BI Desktop – aktiver kartvisualet:**
   *Fil → Alternativer og innstillinger → Alternativer → Globalt → Sikkerhet*
   → huk av for **«Kart og fylte kartvisualobjekter»** → **OK**.
3. **Åpne prosjektet:** *Fil → Åpne* → velg `PowerBI/Report.pbip`.
4. **Oppdater data:** klikk *Hjem → Oppdater* (*Refresh*).
   - Alle 13 CSV-tabeller bruker Power Query-parameteren **`DataFolder`** med
     eksplisitt `"en-US"`-parsing (slik at desimalpunktum og heltall alltid
     leses feilfritt også på norsk Windows).
   - Har du flyttet mappen, endrer du kun `DataFolder` én gang under
     *Transformer data → Rediger parametere* (eller kjører
     `python scripts/build_pbip.py --data-dir "<ny sti>"`).
5. **Lagre `.pbix`:** *Fil → Lagre som* → `PowerBI/Report.pbix`.

### De 10 rapportsidene (+ 1 hjelpe-tooltip)

| # | Side | Innhold |
|---|------|---------|
| 1 | **Oversikt** | Ledersammendrag: 5 KPI-kort (skoler, elever, akademisk indeks med hover-forklaring, andel mobbet, godkjent lærerkompetanse %), kommunerangering, indeks vs. trivsel-spredning og full skoletabell. |
| 2 | **Skolekart** | Interaktivt boblekart over alle 455 grunnskoler (NSR-koordinater + kommunesentroid for de 24 som mangler GPS), KPI-kort og toppliste. |
| 3 | **Nasjonale prøver** | Regning, lesing og engelsk på 5., 8. og 9. trinn — trend over tid, kommunesammenligning og **mestringsnivå 1–3** for 5. trinn (kontrollert sum = 100 %). |
| 4 | **Ungdomsskole resultater** | Standpunkt vs. eksamen (**Karaktergap**), grunnskolepoeng over tid og per kommune, samt fagfordeling (LK06/LK20 samlet i `fag_gruppe`). |
| 5 | **Trivsel og mobbing** | Sammensatt mobbeindikator (`EUIndeks_1398`), trivsel (`EUIndeks_1379`), ÅoÅ-endring, **datadekning mobbing %** (synliggjør prikking!) og tabell over skoler med høyest mobbing. |
| 6 | **Kompetanse og lærernorm** | Godkjent lærerkompetanse (%), **lærertetthet** (elever per lærer) per trinngruppe (1–4, 5–7, 8–10) og oppfyllelse av lærernormen på 1.–4. trinn (`≤ 15`). |
| 7 | **Ansatte og bemanning** | Faktiske GSI-årsverk: lærere, lærerårsverk, assistentårsverk samt lærere og assistenter per 100 elever. |
| 8 | **Spesialundervisning** | Prikkejustert andel spesialundervisning og forsterket norsk (beregnet kun over skoler med uprikkede tall!), trend og spredning per skole. |
| 9 | **Kvalitetsmatrise og risiko** | Samlet risikobilde: akademisk indeks mot mobbing, bemanning og kompetanse for tidlig identifisering av oppfølgingsbehov. |
| 10 | **Skolesammenligning** | Direkte sammenligning av utvalgte skoler på tvers av alle hovedindikatorer. |
| *Tooltip* | **Indeks – forklaring** | Automatisk rapportside-tooltip (`indeks_hjelp`) når du holder musen over Akademisk indeks-kort og tabeller. |

---

## 3. Demo-manus (5–8 minutter)

1. **Åpne på Side 1 — Oversikt (1,5 min):**
   - «Her ser vi helhetsbildet for alle **455 grunnskoler** i Oslo (160) og
     Akershus (295) over 22 kommuner. Alle KPI-kortene viser siste
     tilgjengelige år i utvalget, så vi aldri blander ulike årganger.»
   - Hold musen over **Akademisk indeks**: vis den innebygde tooltip-siden som
     forklarer vektingen (regning 60 %, lesing 30 %, engelsk 10 %, normalisert
     for faktiske prøver).
2. **Side 2 — Skolekart (1 min):**
   - Filtrer **Fylke = Akershus** og en kommune (f.eks. Bærum eller Lillestrøm).
   - Vis at både kartet, KPI-kortene og skoletabellen filtreres synkront, og at
     skoler med identiske navn (f.eks. *Smestad skole* i Oslo vs. Lillestrøm)
     er tydelig skilt med `navn_unik`.
3. **Side 5 & 6 — Trivsel/mobbing + Kompetanse og lærernorm (2 min):**
   - På **Trivsel og mobbing**: pek på **Datadekning mobbing %** — «Vi viser
     eksplisitt hvor mange skoler som faktisk har uprikkede tall, slik at
     ledelsen ser usikkerheten i datagrunnlaget.»
   - På **Kompetanse og lærernorm**: «Her skiller vi skarpt mellom *godkjent
     lærerkompetanse (%)* og *lærertetthet (elever per lærer)* per trinngruppe,
     og måler oppfyllelsen av lærernormen på 1.–4. trinn.»
4. **Side 8 & 9 — Spesialundervisning + Kvalitetsmatrise (2 min):**
   - På **Spesialundervisning**: «Udir prikker små elevgrupper (`*`). Hvis man
     naivt deler sum spesialundervisning på totalt elevtall for alle skoler,
     undervurderer man andelen systematisk. I vår DAX-formel summerer nevneren
     kun skoler med uprikkede tall.»
   - På **Kvalitetsmatrise og risiko**: vis hvordan flere dimensjoner kobles for
     å identifisere skoler som kan trenge særskilt støtte.
5. **Avslutning — Kvalitetssikring (1 min):**
   - «Bak rapporten kjører **97 integritetssjekker i Gold**, full
     fremmednøkkelkontroll på alle 13 CSV-er, validering av samtlige **149
     PBIR-filer** mot Microsofts offisielle Fabric-skjemaer, og en automatisk
     test-suite (`tests/test_data_quality.py`).»

---

## 4. Datakvalitet — det viktigste argumentet

1. **Prikking (`*`) er alltid `NULL`, aldri `0`.** I tillegg er andelsmål for
   spesialundervisning og forsterket norsk prikkejustert i nevneren.
2. **Viken → Akershus er normalisert.** Historiske Viken-kommunekoder (2020–23)
   mappes til dagens kommuner uten dubletter (`0301 Oslo` én gang).
3. **Rene nøkler og full sporbarhet.** Alle 8 faktatabeller har 100 %
   fremmednøkkeltreff mot dimensjonene, og USS `skole_id` mappes til
   NSR `organisasjonsnummer` (inkl. internasjonale skoler/Montessori).
4. **Ingen skjult dobbelttelling.** VGO-oppsplittinger filtreres på totalnivå,
   mobbe-globben skiller offer-spørsmål fra indeks/typer/utøver, og
   GSI-kolonner er verifisert direkte mot Udirs live metadata.
5. **Automatisk årlig oppdatering.** Nye skoleår oppdages automatisk i
   API-ene, og hele dataløpet verifiseres i steg 12 (`scripts/quality_gate.py`)
   uten å overskrive Power BI-rapporten.

---

## 5. Tekniske nøkkeltall (hvis de spør)

- **Kilde-API-er:** `data-nsr.udir.no` (NSR), `api.statistikkbanken.udir.no`
  (Elevundersøkelsen), `statistikkportalen.udir.no` (USS: karakterer, poeng,
  nasjonale prøver, GSI), SSB Klass (geografi).
- **Dataløp (12 steg):** `build_skole_fylke_mapping.py` →
  `build_uss_skole_id_mapping.py` → `build_school_details.py` → `ingest_*` →
  `validate_bronze.py` → `build_silver.py` → `build_gold.py` →
  `export_powerbi_csv.py` → `quality_gate.py`.
- **Semantisk modell:** Stjerneskjema med 5 dimensjoner (`Skoler`, `Kommuner`,
  `Dato`, `Fag`, `Sporsmal`), 8 faktatabeller (`Karakterer`,
  `Grunnskolepoeng`, `NasjonaleProver`, `Elevtall`, `Ansatte`, `Kompetanse`,
  `Mobbetall`, `Trivselstall`) og `MeasuresArchive` (51 DAX-mål).
- **Design & skjema:** Egendefinert tema (`OsloSchoolsNordic.json`), 10 sider +
  1 tooltip-side, 149 PBIR JSON-filer validert mot Microsofts offisielle
  Fabric-skjemaer med 0 feil og 0 overlappende visuelle elementer.
