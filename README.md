# DigiLab catalogue demo — DCAT-AP + ODRL (+ CDIF)

A minimal cross-institutional catalogue showing the data space idea: **find data, software and compute services across
partners, and see what you may do with them before contacting anyone.** Metadata and access terms travel; the data stays
with the partner. Most partner data is mock; the two software assets are real Naturalis/BGE repositories, the two RIVM
datasets are real records from datacatalogus.rivm.nl, the compute service is the EOSC EU Node Cloud Container Platform, and
the SoilGrids collection is real, listed from the BMD project's STAC catalogue (a catalogue of catalogues). The
Sinderhoeve eDNA (Naturalis) and greenhouse gas flux (WENR) datasets are **synthetic**: no samples have been taken yet
(files are named `*-SYNTHETIC.csv`, start with a `# SYNTHETIC DEMO DATA` line and carry `eventRemarks` on every row);
they show how two organisations' data can be combined on a shared Darwin Core `eventID`.

![Ask → find → connect → retrieve & compute](app/catalog/static/flow.svg)

```
partner sites (nginx)                     DigiLab catalogue (FastAPI)
  /knmi/        index.html + catalog.jsonld ──harvest──► SHACL check ──► Parquet index (DuckDB) ──► search + ODRL evaluation
  /deltares/    "            "                                                                   ├─ DCAT-AP · source record
  /fair2grow/   "            "              ◄──────── live federated query (no index) ──────────  ├─ CDIF (generated)
  /naturalis/   "  (+ 2 software assets)                                                  ├─ CodeMeta (generated, software)
  /rivm/        "  (2 real RIVM records, DOIs)                                                   └─ vocabulary links
  /eosc/        "  (compute: dcat:DataService)
  /bmd/         "  (1 real STAC collection → DCAT; items stay in BMD's STAC API)
  /wenr/        "  (synthetic Sinderhoeve GHG fluxes; joins Naturalis eDNA on dwc:eventID)
  /maris/       not registered yet  ──── register via UI / POST /api/sources ────►
```

## Run

```bash
docker compose up --build
```

| What | Where |
|---|---|
| DigiLab catalogue | http://localhost:8000 |
| Standards & mappings (DCAT → CDIF, ODRL profile, SHACL, vocabularies) | http://localhost:8000/standards |
| API (OpenAPI) | http://localhost:8000/docs |
| Partner sites | http://localhost:8080 — each at `/<partner>/`, catalogue at `/<partner>/catalog.jsonld` |

Re-harvest after editing a partner file: `docker compose run --rm harvester` (or `POST /api/harvest`).
To start clean, delete the files in `data/`.

Without Docker: `pip install -r app/requirements.txt`; `python -m http.server 8080 -d partners`;
then in `app/`: `python -m catalog.harvest` and `uvicorn catalog.api:app --port 8000`.

## Layout

```
partners/<org>/catalog.jsonld    DCAT-AP catalogue: datasets (dcat:dataset), software (dcat:resource) and services
                                 (dcat:service → dcat:DataService), each with an odrl:Offer
partners/<org>/index.html        partner landing page rendered from that file; links to the DigiLab catalogue
partners/_shared/config.js       URL of the DigiLab catalogue used by partner pages
config/sources.json              catalogues harvested from the start (MARIS is deliberately not listed)
config/shapes/dcat-odrl-min.ttl  the agreed metadata minimum (SHACL) — the governance artefact
config/vocab.json                keyword/theme/purpose → AGROVOC, DPV, EU themes, Darwin Core (Vocabulary Hub stand-in)
config/nginx-partners.conf       serves .jsonld as application/ld+json
app/catalog/common.py            fetch, SHACL-check, flatten DCAT/ODRL; vocabulary lookup
app/catalog/cdif.py              DCAT dataset record → CDIF Data Description 1.1 crosswalk
app/catalog/codemeta.py          DCAT software record → CodeMeta 3.0 crosswalk
app/catalog/policy.py            tiny ODRL evaluator (use/distribute/modify; purpose, spatial; eq/neq/isAnyOf/isNoneOf)
app/catalog/static/flow.svg      the ask → find → connect → retrieve & compute diagram (also on /standards)
app/catalog/harvest.py           harvester → data/index.parquet
app/catalog/combine.py           join two partners' datasets on an identifier both declare (dwc:eventID …), after ODRL checks
app/catalog/api.py               search, dataset representations, combine, catalogue registration
partners/<org>/files/            demo data files a partner serves itself (synthetic Sinderhoeve CSVs)
scripts/synthetic_sinderhoeve.py regenerates the synthetic Sinderhoeve CSVs
```

## API

| Endpoint | |
|---|---|
| `GET /api/search?q&type=dataset\|software&purpose&spatial&action&mode=index\|live&source&dataset&only_conformant` | search + policy verdict per hit |
| `GET /api/dataset/dcat?id=<iri>` | the dataset as the partner published it (DCAT-AP + ODRL JSON-LD) |
| `GET /api/dataset/cdif?id=<iri>` | a dataset as CDIF (schema.org JSON-LD) |
| `GET /api/dataset/codemeta?id=<iri>` | a software asset as CodeMeta (schema.org SoftwareSourceCode) |
| `GET /api/dataset?id=<iri>` | flattened index record |
| `GET /api/combine?a=<iri>&b=<iri>&key=dwc:eventID&purpose&spatial&action&format=json\|csv` | join two partners' datasets on a shared identifier (both offers checked; nothing stored) |
| `GET/POST /api/sources`, `DELETE /api/sources/{id}` | list, register, remove catalogues |
| `POST /api/harvest` · `GET /api/vocab` | re-harvest · vocabulary mappings |

## Demo script (about 10 minutes)

0. **Frame it.** The *How this works* panel on the catalogue page explains the four layers (DCAT-AP = what exists,
   ODRL = what you may do, CDIF/CodeMeta = what's inside, SHACL + vocabularies = what we agree on) and the federation
   point: metadata and terms travel, data stays. Collapse it once explained.

1. **A partner publishes one file.** Open http://localhost:8080/deltares/ — organisation → datasets → ODRL offer,
   rendered from `catalog.jsonld`. Click *view DCAT source*. The badge shows it is listed in the DigiLab catalogue.
2. **Search across partners.** Click *View in DigiLab catalogue*, then search `horticulture`, purpose *research*,
   NL → Deltares FTO (allowed, must inform) and the FAIR2GROW tomato trial (allowed, must attribute), grouped by organisation.
   Each hit shows its ODRL offer as a tree; *ODRL (JSON)* opens the offer exactly as published.
3. **Purpose changes the answer.** Switch to *commercial* and search `greenhouse` → Deltares flips to *Not allowed*;
   KNMI stays allowed with attribution. Set *Where used* to *outside EU* → the tomato trial falls outside its offer.
4. **Open metadata, closed payload.** Search `sensitive` → Naturalis precise coordinates: *Request access*;
   the generalised version: *Allowed*. In the options row under the search bar, switch action to *distribute* → the precise set is prohibited.
5. **Shared meaning.** Click a keyword tag to find all datasets with that keyword across partners; the ↗ next to it
   opens the concept found via an ontology lookup service (AGROVOC, AgroPortal/CGO, EDAM). `≈` marks a close match only
   (sensitive species → EDAM "Data protection"), `link` a related resource rather than a term (BOLD, iBOL Europe list).
   Purposes in the ODRL tree link to DPV. Dashed `?` links are unmapped terms — the Vocabulary Hub's job. Stress that
   these links are examples, not curated mappings. See *Standards & mappings → Vocabularies*.
6. **Built on standards, many representations.** On a dataset: *DCAT-AP · source record* vs *CDIF*. The tomato trial
   describes its variables, so its CDIF includes `variableMeasured` with QUDT units; Deltares is dataset-level only.
   The *Standards & mappings* page has the field-by-field DCAT → CDIF table.
6b. **Software is an asset too.** Set *Asset type* to *software* → sdmdl and the iBOL Europe / BGE gap-list app,
   published by Naturalis as `dcat:Resource` + `schema:SoftwareSourceCode`, each with an MIT-based ODRL offer
   (use, duty to attribute), related publications/data, and a generated *CodeMeta* view instead of CDIF.
7. **Governance.** In the options row under the search bar, tick *only conformant metadata* → the KNMI radiation record disappears; it lacks a description
   required by the agreed minimum (`dcat-odrl-min.ttl`).
8. **Adding a partner.** Open http://localhost:8080/maris/ — badge: *not yet in DigiLab catalogue*. In the catalogue,
   *Partners & registration*: paste `http://localhost:8080/maris/catalog.jsonld`, name `MARIS`, *Register & harvest*.
   It is SHACL-checked and searchable at once (try `water`, purpose *commercial* → allowed, attribute + pay).
   The MARIS page badge now reads *listed*. *remove* resets it.
9. **Harvest vs live.** In the options row under the search bar, set *Access method* to *live federated query*, then take a partner offline
   (`mv partners/deltares partners/_off`). Live loses its dataset; the harvested index still serves it, possibly stale.
10. **Real records, Dutch keywords.** Search `landbouw`, purpose *research* → RIVM *Water voor terrestrische natuur*:
   allowed with duties (attribute, inform); the tag links to AGROVOC *agriculture* (c_203) via its Dutch label, plus GEMET
   and the EU theme AGRI (see *Standards & mappings → Vocabularies*). Switch purpose to *commercial* → outside the offer
   (CC-BY-NC); set Action to *modify / derive* → not allowed (the ND). Search `geluid` → *Geluidhinder vliegtuigen 2024*,
   public, CC0, allowed for any purpose; its distributions are RIVM's WMS and WFS endpoints.
11. **Compute is an asset too.** Set *Asset type* to *services (compute)* → EOSC EU Node *Cloud Container Platform*,
   a `dcat:DataService` with an endpoint and an ODRL offer: use for research/public task, duty to sign in through EOSC AAI.
   Purpose *commercial* → outside the offer. This is the "bring the compute to the data" half of the diagram.
12. **A catalogue of catalogues.** Search `soil` → *SoilGrids (1000 m aggregated)*, published by the BMD project. BMD
   runs its own STAC catalogue for geospatial layers; its DCAT file lists the collection **at overview level only**
   (what, who, licence, coverage) with `dct:isPartOf` the BMD STAC API. Its distributions open the STAC collection,
   its items and the STAC Browser: DigiLab helps you find it, the domain catalogue holds the detail. CC BY 4.0 →
   allowed for any purpose, including *commercial*, *outside EU* and *distribute*, with a duty to attribute ISRIC.
   The *digital asset types* panel next to the intro lists what kinds of asset the catalogue holds.

## Honest limits

- ODRL has no standard evaluation algorithm; `policy.py` implements a deliberately small profile.
  Purpose values are a demo vocabulary; only `research` and `commercial` are mapped (to DPV).
- The catalogue **states** terms; it does not enforce them. Enforcement belongs to connectors
  (Dataspace Protocol / Eclipse EDC), which consume this same DCAT + ODRL offer shape.
- The CDIF output follows the structure of the CDIF Data Description v1.1.1 example; it is not validated against
  the CDIF shapes. Variable roles (Measure/Descriptor) are a heuristic.
- Vocabulary links are examples of ontology lookup (AGROVOC, AgroPortal/CGO, BioPortal/EDAM, NERC Vocabulary Server), not
  curated mappings; check them before showing externally. Lookup services are listed in `config/vocab.json`.
- Production would add incremental harvest (`dct:modified`), signed catalogues, verifiable credentials for parties,
  and the Vocabulary Hub in place of `config/vocab.json`.
- RIVM: metadata is taken from datacatalogus.rivm.nl; the ODRL offers are this demo's reading of the licence and
  access rights ("Voorwaardelijk" → non-commercial use with attribution and informing RIVM; CC-BY-NC-ND's ND → modify
  prohibited). Check with RIVM before showing externally. *Geluidhinder*'s temporal coverage is set to 2024 from the
  record's quality statement; the GeoNetwork export still says 2016.
- EOSC: the CCP's endpoint URL is its Resource Hub page, not the OKD console; `digilab:authenticate` is a demo ODRL
  profile term (there is no standard ODRL duty for "sign in via an AAI").
- BMD/SoilGrids: metadata is taken from the STAC collection at bmd-stac.dryrun.link (a dry-run host); the ODRL offer
  is this demo's reading of CC BY 4.0. The STAC description says 250 m (the native SoilGrids resolution); the
  collection is ISRIC's 1000 m aggregate, so the DCAT record says both. Global coverage uses GeoNames *Earth* (6295630);
  the STAC bbox is not carried over. The collection has no update date, so `dct:modified` is left out. Only the
  collection is listed; harvesting STAC items into DCAT is out of scope.
- The FAIR2GROW record is a placeholder: swap in the real 4TU dwarf tomato record and DOI.

## Notebook 
[![Launch notebook in Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/naturalis/metadata-catalog-poc/HEAD?urlpath=lab/tree/digilab_tomato_demo_5.ipynb)


## Background / References 

- Beyvers et al. (2026), *Towards FAIR and federated data ecosystems for interdisciplinary research*,
  PLoS Comput Biol 22(2): e1013806 — see *Standards & mappings → Federation*.
13. **Combine across organisations (synthetic data).** Search `sinderhoeve` → Naturalis' eDNA metabarcoding occurrences
   and WENR's CH4/N2O chamber fluxes from the same experimental ditches. Each card shows *Combine across organisations*:
   the catalogue found, **from the metadata alone**, that the partners linked the records (`dct:relation`) and that both
   declare a variable with the Darwin Core identifier `dwc:eventID` (minted by the field station, reused by Naturalis).
   Click *Combine on eventID* → both ODRL offers are checked, each partner's own CSV is fetched and joined with DuckDB:
   one row per sampling event with taxa (eDNA) next to water temperature and fluxes (WENR), the duties of **both** offers
   (attribute Naturalis and WENR), and coverage — ditch D06 has eDNA but no flux measurement. Set *Where used* to
   *outside EU* and combine again → refused, because both offers are limited to NL/EU. The flux variables carry QUDT
   units but no property term: no exact public term exists yet (Vocabulary Hub candidate).
