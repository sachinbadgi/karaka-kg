# Maharashtra Farmland Search & Due Diligence Engine — Knowledge Graph Gap Specification

This document details the five critical gaps between the static `property-search` archive and an end-to-end **internet search → legal due diligence → analysis → shortlisting → recommendation engine** powered by `karaka-kg`.

---

## GAP_01: Live Internet Search & Portal Connectors
- **Current State:** Only a static 196-row Excel sheet (`All Agricultural Property Listings Master (AGRI 1001 - AGRI 1250).xlsx`) is present. `VerifiedSourceFetcher` (`src/karaka_kg/mapper/fetcher.py`) currently allowlists only 3 Sanskrit domains (`carakasamhitaonline.com`, `ashtadhyayi.com`, `sanskritlibrary.org`) and `answer_on_demand` only passes `doc_data["lines"][0]`.
- **Missing Capabilities:**
  - `GAP_01_A`: Domain-allowlisted search & crawl adapters for Indian real-estate portals (e.g., 99acres, MagicBricks, Housing.com, Acreok, regional Sangli/Kolhapur/Pune broker feeds) and Maharashtra revenue portals (`mahabhulekh.maharashtra.gov.in`, `digitalsatbara.mahabhumi.gov.in/dslr`, `igrmaharashtra.gov.in`, `maharera.maharashtra.gov.in`).
  - `GAP_01_B`: Multi-line HTML/PDF/table parser in `VerifiedSourceFetcher` that segments full listings and revenue documents into clause-level `CorpusDocument` lines rather than ingesting only line 0.
  - `GAP_01_C`: Scheduled delta-refresh & deduplication across portals using content-addressed `NodeRegistry` IDs so price/availability updates update salience (`Saṁskāra`) without duplicating parcels.
- **Target `karaka-kg` Layers:** `mapper/fetcher.py`, `orchestrator/pipeline.py`, `validator/citation_bridge.py`.

---

## GAP_02: Parcel-Level Legal & Revenue Identifiers (Due Diligence Nitty-Gritties)
- **Current State:** The 196 Excel listings contain district, taluka, village, area, price, soil, water, road, and electricity, but lack the legal identifiers required by `maharashtra_agri_land_compliance_rules.json` (`STEP_02_TITLE_CHECK`).
- **Missing Data Fields & Verification Rules:**
  - `GAP_02_A`: **Survey / Gat Number** (`column_2` of 7/12) to uniquely anchor each parcel in `NodeRegistry` and cross-link to official revenue records.
  - `GAP_02_B`: **7/12 (Satbara) & 8A Extracts**: Ownership (`Malki`, columns 4–6), Possession (`Kabjedar`, column 7), Land Use (`column_8`: must be `Agricultural` or `Non-Agricultural`, never `Gairan`/`Govt`/`Forest`), and Encumbrances (`column_12`: must be `NIL` — zero bank mortgages, crop loans, court attachments, or pending Ferfar).
  - `GAP_02_C`: **Occupancy Class (`Class_I` vs `Class_II`)**: Class II parcels require mandatory District Collector NOC prior to transfer.
  - `GAP_02_D`: **Ferfar (Form 6) Mutation Chain & 13–30 Year Encumbrance Certificate**: Verifies unbroken title chain and co-owner count (`signatures == count(all_co_owners)`).
  - `GAP_02_E`: **Ready Reckoner (ASR) Valuation Baseline**: Needed for `STEP_03_TAX_COMPUTATION` (`MAX(Agreement Value, ASR Value)` + regional stamp duty 3%–7% + 1% registration capped at ₹30,000 + NA conversion premium).
- **Target `karaka-kg` Layers:** `schema/models.py`, `validator/karaka_rules.py`, `store/graph_store.py` (using *Bādha* inhibitory vetoes for Class II / non-NIL encumbrances / Gairan land).

---

## GAP_03: Buyer Profile, Preferences & Weighted Shortlisting Criteria
- **Current State:** The rules encode statutory eligibility (`agriculturist`, `non_agriculturist`, `nri_pio_oci`), but there is no structured `BuyerProfile` or preference/weight schema in the graph.
- **Missing Criteria & Weights:**
  - `GAP_03_A`: **Buyer Statutory Status**: `agriculturist` (with Bhoomi Praman Patra / ancestral 7/12), `non_agriculturist` (requiring Collector Sanction or Section 63 exempt zone), or `nri_pio_oci` (restricted to inheritance/gift).
  - `GAP_03_B`: **Hard Filters**: Total budget (INR), target districts/talukas, min/max acreage or gunthas, required water source (perennial well/bore/canal), road frontage (ft / highway touch), and 3-phase electricity.
  - `GAP_03_C`: **Objective & Trade-off Weights**: Farming vs. weekend/farmhouse vs. long-term appreciation/NA conversion, with explicit weights across `price_per_guntha`, `water_security`, `road_access`, `legal_cleanliness`, and `proximity`.
- **Target `karaka-kg` Layers:** `schema/models.py` (`ContextPocket` / `Adhikara`), `schema/kala.py` (`TriKalaHorizon` / `evaluate_trikala_timeline`).

---

## GAP_04: Geospatial, Infrastructure & Agronomic Enrichment
- **Current State:** Listings have village names and raw text strings for road/water/soil, with no coordinates, boundary geometry, or regional benchmarks.
- **Missing Enrichment Data:**
  - `GAP_04_A`: **Lat/Long Coordinates & Village K-Prat Map**: Boundary demarcation, legal access easements, and distance to state/national highways, taluka headquarters, and APMC markets.
  - `GAP_04_B`: **Zoning & Regulatory Buffers**: Municipal Corporation/Council/SPA/NTDA/TP-zone boundaries (for Section 63 exemptions), plus forest, CRZ, eco-sensitive, and irrigation-command buffers.
  - `GAP_04_C`: **Agronomic & Market Benchmarks**: Taluka-level rainfall/groundwater table depth, soil suitability, and median price-per-guntha benchmarks to detect overpriced or undervalued outliers.
- **Target `karaka-kg` Layers:** `schema/models.py`, `store/graph_engine.py`, `svts/generator.py`.

---

## GAP_05: Criteria-Matching Shortlister & Recommendation Ranker
- **Current State:** `karaka-kg` validates clauses deterministically, computes Steiner Tree coverage (`compute_query_coverage_subgraph`), and scores Yuga/Tri-Kāla risk, but has no end-to-end property shortlisting or recommendation ranker.
- **Missing Engine Components:**
  - `GAP_05_A`: **Deterministic Eligibility & Compliance Gate**: Rejects parcels failing Fragmentation (< 10 gunthas rural), Ceiling (> 18/27/54 acres), Gairan/Forest use, or Buyer-Status mismatch before ranking.
  - `GAP_05_B`: **Total Cost of Acquisition Calculator**: Combines quoted price with ASR-adjusted stamp duty, registration fee, and optional NA conversion premium.
  - `GAP_05_C`: **Multi-Factor Recommendation Ranker & Deep-Dive Trigger**: Ranks shortlisted properties against `BuyerProfile` weights, triggers `answer_on_demand` with `min_witness_depth >= 2` for top candidates to fetch 7/12 + Ferfar + ASR corroboration, and outputs explainable citations.
- **Target `karaka-kg` Layers:** `orchestrator/pipeline.py`, `store/graph_engine.py`, `eog/` (feedback loop on shortlisted/rejected recommendations).
