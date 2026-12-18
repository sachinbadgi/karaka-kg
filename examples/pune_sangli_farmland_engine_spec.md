# Pune–Sangli Farmland Search & Due Diligence Engine — Comprehensive Requirements & Configuration Specification

This specification elaborates all requirements for the **Maharashtra Farmland Search, Due Diligence, Shortlisting, and Recommendation Engine** built on `karaka-kg`. User preferences that are flexible or trade-off-dependent are modeled as explicit **Engine Configuration Settings** so the recommendation engine can filter, score, and re-rank live properties deterministically.

---

## 1. Engine Configuration Settings (`EngineConfig`)

### 1.1 `BuyerProfileConfig`
- `CFG_BUYER_STATUS`: `"JOINT_WITH_MOTHER_FARMER_CERT"` | `"MOTHER_SOLE_NAME"` | `"SELF_LINEAGE_VERIFIED"`
  - *Legal Rule (MTAL Act Sec. 63 & MLRC Sec. 150):* Every co-purchaser in a joint sale deed must independently satisfy agriculturist status. Mother's 7/12 / Farmer Certificate (*Shetkari Dakhla*) directly qualifies `MOTHER_SOLE_NAME`; `JOINT_WITH_MOTHER_FARMER_CERT` requires verifying the co-buyer's Tahsildar-issued Farmer Certificate / *Vanshavali* (family tree) before deed execution to prevent *Ferfar* rejection.
- `CFG_REGISTRATION_MODE`: `"EITHER_MOTHER_OR_JOINT"` (default; note: Maharashtra's 1% women's stamp duty rebate applies only to residential properties, not agricultural land).
- `CFG_BUYER_CITIZENSHIP`: `"RESIDENT_INDIAN"` (options: `"RESIDENT_INDIAN" | "NRI" | "OCI" | "PIO" | "FOREIGN"`; hard-rejects non-residents at Gate 1 with `ERR_FEMA_NRI_R`).

### 1.2 `CorridorConfig`
- `CFG_ROUTE_CORRIDOR`: `"PUNE_TO_SANGLI_NH48"`
- `CFG_CORRIDOR_DISTRICTS`: `["Pune", "Satara", "Sangli"]`
- `CFG_CORRIDOR_TALUKAS`: `["Haveli", "Purandar", "Bhor", "Khandala", "Wai", "Satara", "Koregaon", "Karad", "Kadegaon", "Shirala", "Walwa", "Palus", "Tasgaon", "Miraj"]`
- `CFG_MAX_HIGHWAY_DETOUR_KM`: `15` (configurable setting: `5`–`30` km off NH48 so monthly Pune–Sangli visits remain a short detour).
- `CFG_IRRIGATION_BELTS`: `["Krishna_River_Basin", "Warna_Canal", "Koyna_Downstream", "Wakurde_LIS", "Takari_LIS", "Mhaisal_LIS"]`

### 1.3 `ParcelAndBudgetConfig`
- `CFG_MIN_ACRES`: `1.0` (40 gunthas)
- `CFG_MAX_ACRES`: `2.0` (80 gunthas)
- `CFG_PREFERRED_LAND_TYPES`: `["Bagayat"]` (irrigated cash-crop / horticulture land)
- `CFG_BUDGET_CAP_INR_LAKHS`: `50.0`
- `CFG_BUDGET_MODE`: `"ALL_IN_INCLUSIVE"` | `"LAND_ONLY"` (configurable setting; when `ALL_IN_INCLUSIVE`, engine reserves ~4%–5% for rural stamp duty + 1% registration capped at ₹30,000 + legal TSR/Mojani fees, targeting ~₹47L max land price on ASR-aligned deals).
- `CFG_INTENDED_USE`: `"ACTIVE_FARMING_OR_ORCHARD"` | `"FARMHOUSE_OR_NA_POTENTIAL"` (configurable setting; enables MLRC Sec. 42/47 NA premium and Town Planning zone checks when set to farmhouse/NA).

### 1.4 `InfrastructureConfig`
- `CFG_WATER_REQUIREMENT`: `"PERENNIAL_REQUIRED"` (setting options: `"INDEPENDENT_ONLY"` vs `"SHARED_PERMITTED"` — well, borewell, canal, or lift-irrigation scheme).
- `CFG_ROAD_REQUIREMENT`: `"ALL_WEATHER_ACCESS"` (setting options: `"TAR_OR_SANCTIONED_ONLY"` vs `"RAW_OR_PANAND_PERMITTED"`, verified against Bhu-Naksha *Shiv Hasta* / *Panan Rasta*).
- `CFG_ELECTRICITY_REQUIREMENT`: `"REQUIRED"` (agricultural / 3-phase availability).

### 1.5 `DiligenceStrictnessConfig`
- `CFG_TITLE_CLEARANCE`: `"STRICT_CLASS_I_NIL_ENCUMBRANCE"` (hard-rejects Class II without Collector NOC, non-NIL *Itar Adhikar* / *Boja* loans, unresolved *Kul-Khand* tenancy, pending *e-Hakk* / *Ferfar*, tribal Sec. 36/36A restrictions, *Gairan*/*Forest* land, and Fragmentation Act < 10 gunthas rural parcels).
- `CFG_MIN_WITNESS_DEPTH`: `2` (requires multi-source corroboration via `answer_on_demand` for top shortlisted candidates).
- `CFG_MAX_HOLDING_ACRES`: `{"perennially_irrigated": 18, "seasonally_irrigated": 27, "dry_rainfed": 54}` (Ceiling Act 1961 post-acquisition family holding cap).
- `CFG_FARMHOUSE_PERMISSIONS`: `"VERIFY_MLRC_SEC_41"` (gates farmhouse construction independently of Sec. 42/47 NA conversion).
- `CFG_REGISTRATION_WINDOW_MONTHS`: `4` (mandatory Registration Act 1908 / Stamp Act 1958 post-execution SLA).
- `CFG_ACTIVE_ROLE`: `"PrimaryBuyer"` (options: `"PrimaryBuyer" | "CoBuyerMother" | "LegalAdvocate" | "BrokerPartner" | "SystemAdmin"`).
- `CFG_PII_REDACTION_MODE`: `"STRICT_PAN_AADHAAR_MASKED"` (masks Aadhaar/PAN/mobile numbers for non-privileged roles).

### 1.6 `RankingWeightsConfig`
- `CFG_RANK_WEIGHTS`: `{"legal_cleanliness": 0.30, "water_security": 0.25, "road_and_detour": 0.25, "budget_headroom": 0.20}`

---

## 2. Detailed Requirement Clauses for `karaka-kg` Ingestion

### Domain 1: Live Internet Search & Portal Ingestion (`REQ_01`)
- `REQ_01_A`: **Real-Estate Portal Discovery** — Crawl and normalize fresh listings along `CFG_CORRIDOR_TALUKAS` from public property portals (99acres, MagicBricks, Housing.com, Acreok, regional Sangli/Satara/Pune feeds), rejecting stale/archived datasets.
- `REQ_01_B`: **Multi-Clause Document Segmentation** — Extend `VerifiedSourceFetcher` (`mapper/fetcher.py`) to parse multi-line HTML/PDF/tabular pages into `CorpusDocument` lines with SHA-256 provenance instead of ingesting only line 0.
- `REQ_01_C`: **Content-Addressed Deduplication** — Deduplicate cross-portal listings by village + Gat/Survey number + area in `NodeRegistry`, updating `Saṁskāra` salience on price or availability changes.

### Domain 2: Statutory & Revenue Due Diligence (`REQ_02`)
- `REQ_02_A`: **7/12 (Satbara) & 8A Verification** — Cross-check `bhulekh.mahabhumi.gov.in` and `digitalsatbara.mahabhumi.gov.in` for owner (*Malki*), occupant (*Kabjedar*), land use (`Agricultural`), *Kul-Khand* tenancy absence, and *Boja* / *Itar Adhikar* = `NIL`.
- `REQ_02_B`: **Form 6 (Ferfar) & Aapli Chawdi Check** — Verify unbroken mutation chain via E-Ferfar and confirm zero pending/disputed *e-Hakk* entries on Aapli Chawdi.
- `REQ_02_C`: **Occupancy Class & Tribal/Watan Gate** — Confirm `Class_I` occupancy; flag `Class_II` or MLRC Sec. 36/36A tribal/Inam/Watan lands as requiring District Collector NOC (or hard-reject under strict mode).
- `REQ_02_D`: **30-Year Title Search & e-Courts Check** — Require Index-II 30-year Title Search Report (TSR) via `igrmaharashtra.gov.in` and civil litigation / stay-order check via e-Courts Maharashtra.
- `REQ_02_E`: **Mother's Farmer Certificate & Joint-Deed Gate** — Enforce MTAL Act Sec. 63 check on all co-purchasers; flag `JOINT_WITH_MOTHER_FARMER_CERT` to verify co-buyer Tahsildar Farmer Certificate / *Vanshavali* before sale deed execution.

### Domain 3: Valuation, Stamp Duty & Cost Modeling (`REQ_03`)
- `REQ_03_A`: **IGR e-ASR Ready Reckoner Valuation** — Fetch village/taluka/highway-touch ASR rates per hectare/are from `igrmaharashtra.gov.in` to compute `taxable_base = MAX(Agreement Value, ASR Value)`.
- `REQ_03_B`: **Agricultural Stamp Duty & Registration Calculation** — Apply rural agricultural stamp duty (~3%–4% with Zilla Parishad cess, without residential 1% women's rebate) plus 1% registration fee capped at ₹30,000, enforcing `CFG_BUDGET_CAP_INR_LAKHS`.

### Domain 4: Geospatial, Cadastral & Agronomic Enrichment (`REQ_04`)
- `REQ_04_A`: **Bhu-Naksha & Legal Road Access** — Verify plot geometry and legally recognized approach road (*Shiv Hasta* / *Panan Rasta*) on `mahabhumi.gov.in` (Maha Bhu-Naksha), flagging boundary mismatches for DILR *Mojani*.
- `REQ_04_B`: **NH48 Detour & Irrigation Basin Scoring** — Compute detour distance from NH48 and proximity to Krishna/Warna/Koyna/Wakurde/Takari/Mhaisal irrigation networks.

### Domain 5: Shortlisting, Corroboration & Recommendation Ranker (`REQ_05`)
- `REQ_05_A`: **Deterministic Hard-Filter & Badha Veto** — Apply *Bādha* inhibitory vetoes for Fragmentation (< 10 gunthas rural), Ceiling (> 18/27/54 acres), non-clear titles, missing utilities, or over-budget parcels.
- `REQ_05_B`: **Closed-Loop Corroboration & Explainable Ranking** — Rank surviving candidates using `CFG_RANK_WEIGHTS`, trigger `answer_on_demand(..., min_witness_depth=2)` on top candidates, and generate a structured 7/12 + Ferfar + Mojani verification checklist.

### Domain 6: Specialized Farmland Portal & GIS Features (`REQ_06`)
- `REQ_06_A`: **ULPIN / Bhu-Aadhaar & Survey-Number Map Overlays (1acre.in / DILRMP)** — Anchor parcels to India's 14-digit ULPIN / Bhu-Aadhaar and Gat/Survey numbers with GIS layers for master plans, upcoming highway alignments, CRZ/forest buffers, and topography.
- `REQ_06_B`: **Green-Belt vs. Yellow-Belt Zoning & Encroachment Screening (Acreok)** — Classify parcels into Green Belt (strictly agricultural) vs. Yellow Belt (residential/NA potential) and screen out government-assigned, forest-buffer, and encroachment-prone land.
- `REQ_06_C`: **Soil Productivity & Hydrology Mapping (LandWatch / Land.com)** — Layer soil type, crop suitability (sugarcane/grapes/turmeric), groundwater depth, flood zones, and surface water/lift-irrigation rights onto each shortlisted parcel.
- `REQ_06_D`: **Direct-Owner Contact & Preliminary Vetting Badge (1acre.in / SFarmsIndia)** — Track whether a listing is direct-owner vs. broker-listed and assign a preliminary verification trust score before deep legal diligence.

### Domain 7: Open-Source Frameworks, Open APIs & Open-Forum Integrations (`REQ_07`)
- `REQ_07_A`: **Open GIS & NH48 Detour Routing (OpenStreetMap / Overpass / OSRM / ISRO Bhuvan)** — Compute NH48 detour distances, village road connectivity, and ISRO Bhuvan LULC/water-body layers using open geospatial APIs.
- `REQ_07_B`: **Open Soil & Agro-Climate APIs (ISRIC SoilGrids / Open-Meteo / NASA POWER)** — Pull open-API soil classification, historical monsoon rainfall, and groundwater/climate metrics to validate Bagayat productivity.
- `REQ_07_C`: **Open-Source Crawling & Marathi/English OCR (Crawl4AI / Playwright / PyMuPDF / Tesseract)** — Parse live property portals, 7/12 Satbara PDFs, and Ferfar Form 6 extracts into structured `CorpusDocument` lines for `karaka-kg`.
- `REQ_07_D`: **Open Government & Forum Signals (OGD data.gov.in / e-Courts / Public Forums)** — Ingest open datasets from `data.gov.in`, e-Courts civil litigation checks, and open-forum infrastructure/zoning alerts along the Pune–Sangli belt.

### Domain 8: Statutory Edge Cases, Ceilings & Post-Registration SLAs (`REQ_08`)
- `REQ_08_A`: **FEMA NRI/OCI/PIO Hard-Reject Gate** — Enforce `CFG_BUYER_CITIZENSHIP` at Gate 1 (`ERR_FEMA_NRI_R`), barring NRI/OCI/PIO direct agricultural land purchases except via inheritance or resident-relative gift.
- `REQ_08_B`: **MTAL Sec. 63(1C) Planning-Zone & Void Ex-Post-Facto NOC** — Allow non-agriculturist purchases only inside Municipal/SPA/NTDA/TP zones or with *prior* Collector NOC; reject retrospective permissions as void ab initio and accept out-of-state 7/12 farmer records.
- `REQ_08_C`: **Ceiling Act Upper-Bound & 1-Guntha Urban Fragmentation** — Enforce `CFG_MAX_HOLDING_ACRES` (18/27/54 acres) across buyer family holdings and apply the 2025 1-guntha minimum inside planning/urban zones vs. 10 gunthas in rural Gram Panchayats.
- `REQ_08_D`: **MLRC Sec. 41 Farm-Building Gate** — Gate farmhouse construction on `CFG_FARMHOUSE_PERMISSIONS` (MLRC Sec. 41) independently of Sec. 42/47 NA conversion.
- `REQ_08_E`: **4-Month Registration SLA & Leasing Act 2017** — Track `CFG_REGISTRATION_WINDOW_MONTHS` (4 months), regional 3%–7% stamp duty tables, and Maharashtra Agricultural Land Leasing Act 2017 compliance for leased parcels.

### Domain 9: Interactive UX, GIS Map & Due-Diligence Workbench (`REQ_09`)
- `REQ_09_A`: **Buyer Profile & `CFG_*` Configurator Panel** — Interactive controls for `CFG_BUYER_STATUS`, `CFG_BUYER_CITIZENSHIP`, `CFG_BUDGET_CAP_INR_LAKHS`, `CFG_MAX_HIGHWAY_DETOUR_KM`, `CFG_INTENDED_USE`, and `CFG_RANK_WEIGHTS`.
- `REQ_09_B`: **Pune–Sangli NH48 Interactive GIS & Detour Map** — Map canvas showing NH48 corridor talukas, irrigation basins, Green/Yellow belt layers, and parcel pins within `CFG_MAX_HIGHWAY_DETOUR_KM`.
- `REQ_09_C`: **Ranked Property Shortlist Cards & All-In Cost Breakdown** — Cards displaying composite score, size, quoted price plus ASR-adjusted stamp duty/registration, water/road/electricity badges, and direct-owner status.
- `REQ_09_D`: **7/12, Ferfar & Bhu-Naksha Due-Diligence Drawer** — Per-parcel audit drawer displaying Class I/II occupancy, `NIL` encumbrance check, *e-Hakk*/*Ferfar* status, Fragmentation/Ceiling checks, and owner/broker checklist.
- `REQ_09_E`: **Hard-Reject / Bādha Risk Explanation Banner** — Inline rejection badges explaining excluded parcels (`ERR_FEMA_NRI_R`, `< 10` gunthas fragmentation, Class II without NOC, or over-budget).

### Domain 10: Application Personas, Entitlements & RBAC (`REQ_10`)
- `REQ_10_A`: **App Persona & Role Definitions** — Define distinct application roles (`PrimaryBuyer`, `CoBuyerMother`, `LegalAdvocate`, `BrokerPartner`, `SystemAdmin`) separate from statutory `karaka-kg` `Pātra` eligibility.
- `REQ_10_B`: **Entitlement Matrix (`Role → Permission → Resource`)** — Gate sensitive actions: `PrimaryBuyer` (configure filters, shortlist, inspect 7/12), `CoBuyerMother` (review shortlist, approve joint deed), `LegalAdvocate` (inspect 7/12/Ferfar/TSR, sign off legal clearance), `BrokerPartner` (submit listings only; blocked from 7/12 PII & shortlist approval).
- `REQ_10_C`: **Auth & Session Scope Enforcement** — Enforce role-based JWT/session claims on API routes and UI panels, logging unauthorized access attempts.
- `REQ_10_D`: **PII & Document Redaction Boundary** — Mask Aadhaar, PAN, and seller contact numbers per `CFG_PII_REDACTION_MODE` across non-privileged roles.

### Domain 11: Software Application Engineering Dimensions (`REQ_11`)
- `REQ_11_A`: **REST / OpenAPI Service Contracts** — Define typed API endpoints (`/api/v1/search`, `/api/v1/shortlist`, `/api/v1/diligence/{parcel_id}`, `/api/v1/config`) with pagination, rate-limiting, and validation.
- `REQ_11_B`: **Relational & Spatial Persistence Layer** — Specify SQLite/PostGIS schemas and migrations for parcels, saved searches, 7/12 PDF artifacts, and immutable audit logs.
- `REQ_11_C`: **Async Crawler, Retry & CAPTCHA Fallback FSM** — Model scheduled portal ingestion queues, exponential backoff, and graceful degradation when `mahabhulekh` or property portals are unavailable.
- `REQ_11_D`: **Observability & Audit Telemetry** — Emit structured logs, latency metrics, and `karaka-kg` rejection/Bādha counters per search run.

### Domain 12: Off-the-Book Maharashtra Property Risk & Litigation Gates (`REQ_12`)
- `REQ_12_A`: **No-Cash-Split & 100% Banking Traceability (`BADHA_CASH_RISK`)** — Reject any transaction requiring cash ("white + black" split); enforce 100% RTGS/NEFT/cheque consideration matching the registered deed.
- `REQ_12_B`: **Registered Sathe Khat & Public Notice Gate (`BADHA_UNREGISTERED_TOKEN`)** — Prohibit substantial token advances on notarized stamp paper; require a registered *Sathe Khat* with refund penalty and newspaper public notice.
- `REQ_12_C`: **All-Coparcener & Hindu Succession 2005 Consent (`BADHA_COPARCENER_GAP`)** — Trace 30-year *Ferfar* genealogy and require registered consent/relinquishment from all Class-I heirs (including daughters) and District Court approval for HUF minors.
- `REQ_12_D`: **Physical Kabja & VKSS Sugar-Mill No-Dues (`BADHA_GHOST_POSSESSION`)** — Require on-site *Kabja* (possession) verification matching 7/12 cultivator entries plus local *VKSS* cooperative society / sugar-factory no-dues clearance.
- `REQ_12_E`: **Anti-Fake-Farmer-Certificate & Live-POA Gate (`BADHA_INVALID_POA_CERT`)** — Hard-reject broker-arranged farmer certificates and unregistered or unverified GPAs (verifying principal is alive and specific Gat/Survey sale authority is granted).
- `REQ_12_F`: **DGPS DILR Mojani & Recorded Panan Rasta (`BADHA_BANDH_EASEMENT`)** — Reject verbal *"tea-table"* boundary or road assurances; require DGPS DILR *Mojani* + K-Prat match and a recorded right-of-way (MLRC Sec. 143 / registered easement).
