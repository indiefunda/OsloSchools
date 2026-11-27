# Statped-demo — OsloSchools Power BI

Dette dokumentet er dreieboka for intervjudemoen: hva du åpner, hva du sier,
og hvordan det knytter seg til stillingen som seniorrådgiver i avdeling
virksomhetsstyring, statistikk og analyse.

---

## 1. Hva demoen er (30 sekunder)

«Jeg har bygget et lite, etterprøvbart dataløp fra åpne API-er — Udirs
skoleregister (NSR), Elevundersøkelsen, GSI og statistikkportalen — og en
Power BI-rapport med kart, filtre og nøkkeltall for skoler i Oslo og
Akershus. Alt er fil-basert (CSV → Power BI), replikerbart med ett klikk, og
hver enkelt tabell er kvalitetssikret: supprimerte verdier (prikking), gamle
og nye fylkes-/kommunenavn (Viken → Akershus), og koblingen skole ↔ kommune.
Det er akkurat den type datainnsamling, analyse og rapportering dere gjør —
og kanskje viktigst: datakvaliteten er løftet frem, ikke skjult.»

## 2. Slik åpner du den (2 minutter)

1. **Første gang – aktiver kartvisualet** (Power BI har en sikkerhetsinnstilling
   som kan være avslått på maskinen):
   *Fil → Alternativer og innstillinger → Alternativer → Globalt → Sikkerhet*
   → huk av for **«Kart og fylte kartvisualobjekter»** → **OK**.
   (Uten dette viser kartflaten en melding om at kart er deaktivert.)
2. **Åpne prosjektet:** *Fil → Åpne* → velg `PowerBI/Report.pbip`.
3. **Oppdater data:** øverst viser Power BI «Oppdater nå» dersom tabellene er
   tomme – klikk den (eller *Hjem → Oppdater*). Det tar ca. 20–60 sekunder
   første gang og leser `PowerBI/data/*.csv` (absolutt sti – flytter du
   mappen, oppdaterer du stien under *Transformer data*).
4. Rapportsidene:

| Side | Innhold |
|------|---------|
| **Skolekart** | Kart med én boble per skole (lat/long), boblestørrelse = snittkarakter. Filtre: fylke, kommune, skoletype, fag, skoleår. Hover på en skole → skolenavn, kommune, snittkarakter og antall elever. Tabell til høyre: «Beste skoler» sortert etter valgte filtre. |
| **Resultater** | Karakterer og grunnskolepoeng over tid (linje), per kommune (søyle), elevtall per kommune. |
| **Trivsel og mobbing** | Andel mobbet (sammensatt indikator), trivsel (snitt), mobbing over tid og per kommune, tabell over skoler med høyest mobbing. |

**Tips:** hvis kartet av en eller annen grunn ikke plottes, dra feltene
`Skoler.latitude` og `Skoler.longitude` inn i **Breddegrad**/**Lengdegrad**-
feltene på kartvisualet (2 sekunder), og `Snitt karakter` i **Størrelse**.
Sjekk at «Fylke»-filteret står på «Alle» første gang.

## 3. Demo-manus (5–8 minutter)

**Åpne (1 min):** Vis mappestrukturen kort: `PowerBI/` er et PBIP-prosjekt,
`PowerBI/data/` er CSV-uttrekket, og det kommer fra et fullstendig dataløp
(bronze → silver → gold) som også ligger i repoet. «Alt kan kjøres på nytt
med ett klikk — det er ikke et engangshåndverk.»

**Side 1 — Skolekart (3 min):**
- «Her er alle 604 skoler og enheter i Oslo og Akershus, med koordinater.»
- Filtrer **Fylke = Akershus**, deretter **Fag = Matematikk 10. årstrinn**,
  **Skoleår = 2025-26**.
- «Boblene viser snittkarakter; kartet og tabellen oppdateres samtidig.
  Tabellen gir de beste skolene for akkurat det utvalget.»
- Hover på en skole: «Navn, kommune, snittkarakter og antall elever — samme
  nøkkeltall som en saksbehandler trenger for å forstå en skole.»
- «Legg merke til at elevene er hentet per år fra GSI — ikke et statisk tall.»

**Side 2 — Resultater (2 min):**
- «Utvikling over tid per fylke — og fordeling per kommune. Her ser man
  systematisk hvilke kommuner som ligger lavt, og kan gå videre til skolenivå.»
- «Grunnskolepoeng og elevtall er med fordi ressurs- og resultatbildet må ses
  sammen.»

**Side 3 — Trivsel og mobbing (2 min):**
- «Andel mobbet er sammensatt indikator (EUIndeks_1398) — én prosentandel
  bygget på tre mobbespørsmål, slik Udir selv publiserer den.»
- «Trivsel er EUIndeks_1379.»
- «Tabellen viser skolene med høyest mobbing i utvalget — et naturlig
  utgangspunkt for videre oppfølging.»

**Avslutning (1 min):** «Jeg valgte bevisst et lite, forståelig datasett med
full sporbarhet fremfor et stort datasett med uklare tall. Det er den samme
disiplinen som trengs i virksomhetsstyring: riktige tall, dokumentert
definisjon, og en rapport folk faktisk kan bruke.»

## 4. Datakvalitet — det viktigste argumentet

Dette er poengene som skiller demoen fra en «pen rapport»:

1. **Prikking håndteres som NULL, ikke 0.** Udir supprimerer små verdier
   (`*`) av personvernhensyn. I modellen er de NULL — aldri 0. Det gir
   korrekte gjennomsnitt og unngår feilaktige «null-svar».
2. **Viken → Akershus.** Fylke- og kommunenavn har endret seg flere ganger;
   SSB Klass lister parallelle navn (`Oslo - Oslove`, `Lyngen - Ivgu - Yykeä`).
   Rapportnavnene er normalisert til dagens navn — ingen «Viken»-spøkelser.
3. **Koblinger er testet.** Skoler kobles via organisasjonsnummer til
   karakterer, elevtall, mobbing og trivsel; alle fact-nøkler valideres mot
   dimensjonene (valideringen i dataløpet feiler hvis ikke 100 %).
4. **Dekning dokumenteres.** F.eks. finnes karakterdata kun for skoler med
   10. trinn; nasjonale prøver for 5., 8. og 9. trinn. Det står i
   datakatalogen (`docs/data_dictionary.md`).
5. **Årlig oppdatering.** Skoleår oppdages automatisk fra API-ene; nye år
   (f.eks. 2026-27 for nasjonale prøver) kommer med uten kodeendringer.

## 5. Over til stillingen — 3 setninger du kan bruke

- **Statistikk og styringsindikatorer:** «Rapporten viser hvordan jeg bygger
  styringsindikatorer fra rådata til ferdig nøkkeltall — med definisjoner som
  tåler etterprøving.»
- **Rapportering og tildelingsbrev:** «Samme framgangsmåte brukes for
  tildelingsbrev-rapportering: én kilde, en definert tabell, tall som kan
  spores tilbake til API og tilbakemelding om datakvalitet.»
- **Personvern og risiko:** «Prikking, tilgang og datadel her er et konkret
  eksempel på hvordan jeg håndterer personvern i praksis — og hvordan
  risikovurdering bør følge dataene, ikke omvendt.»

## 6. Mulige oppfølgingsspørsmål og svar

- **«Hvorfor ikke et datavarehus?»** «For dette omfanget (én region, 604
  enheter, seks år) er fil-basert enklest og mest robust — Power BI leser
  CSV direkte. Ved større volum ville jeg lagt på DuckDB eller en liten
  SQL-database, uten å endre modell-designet.»
- **«Hva er svakheten?»** «Kartet viser punkter, ikke kommune-flater; jeg
  bruker kommunesentroid for områdenivå. Dessuten finnes ikke
  lærerundersøkelsen på skolenivå i åpne data — det ville jeg hentet inn med
  avtale/innsyn.»
- **«Hvor lang tid tok det?»** «Dataløpet er automatisert med én
  oppdateringsknapp; når det først er satt opp tar en årlig oppdatering
  minutter. Det er nettopp derfor jeg har bygget det slik.»

## 7. Tekniske notat (hvis de spør)

- Kilde-API-er: `data-nsr.udir.no` (skoleregister), `api.statistikkbanken.udir.no`
  (Elevundersøkelsen), `statistikkportalen.udir.no` (karakterer, prøver, GSI),
  SSB Klass (fylker/kommuner).
- Datakjede: `scripts/build_skole_fylke_mapping.py` → `ingest_*` →
  `validate_bronze.py` → `build_silver.py` → `build_gold.py` →
  `export_powerbi_csv.py` → `build_pbip.py`.
- Modellen: stjerneskjema med 5 dimensjoner (Skoler, Kommuner, Dato, Fag,
  Sporsmal) og 6 fakta-tabeller (Karakterer, Grunnskolepoeng,
  NasjonaleProver, Elevtall, Mobbetall, Trivselstall).
- Alle 34 rapportfiler er validert mot Microsofts offisielle PBIR-skjemaer.
