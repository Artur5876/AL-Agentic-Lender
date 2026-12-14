# Final report: AI sections (Taras)

Group 11, AL: Agentic Lender. Written 14 Dec 2026 for the final submission, after the supervisor
feedback of 8 Dec 2026. These sections go into the team's final report.

## 1. Valuation dataset and model (US-401, US-402)

### Feedback

The brief asks for a real dataset (for example Daft.ie 2024, with floor area and BER). Up to Sprint 3
the model (`gbr-1`) was trained on synthetic listings generated from real PPR county medians, because
the PPR has no floor area, bedrooms or BER.

### Data source

- **Dataset:** Ireland House Properties Dataset 2024, Kaggle:
  <https://www.kaggle.com/datasets/adnankhalid007/ireland-house-properties-dataset-2024>.
  14,289 for-sale listings scraped from Daft.ie in 2024, with price, bedrooms, bathrooms,
  property type, floor area (m²), BER, county, coordinates and features.
- **Licence:** MIT, as stated on the Kaggle page. MIT allows reuse and redistribution with
  attribution, so the cleaned file (`ai/valuation/data/listings.csv`, six columns, no addresses) is
  committed. The raw export stays out of Git (`ai/valuation/data/raw/` is ignored).
- **We did not scrape Daft.ie ourselves**, because its terms of use do not allow automated
  collection. Daft has no public bulk export.

### Cleaning (`ai/valuation/daft.py`, tests in `ai/tests/test_daft.py`)

The raw export is mapped to the six fields the API already uses (`county`, `floorAreaM2`,
`bedrooms`, `propertyType`, `ber`, `price`). A row is dropped if any field is missing or
unusable:

| Rule | Why |
|---|---|
| `Site` and ambiguous types (`House`, `Houses`, `New Homes`) dropped; `Semi-D`, `End of Terrace`, `Townhouse`, `Duplex`, `Studio` mapped to our five types | The model and API know five property types |
| `Price on Application` and `From …` prices dropped | No price, or only the starting price of a new-homes scheme |
| BER `SI_666` (exempt), `BER_PENDING` and two-band values (`A2A3`) dropped | Not one of the 15 BER bands |
| Northern Ireland counties dropped | The lender and the PPR cover the Republic only |
| Price €50k–€3m, floor area 25–600 m², 1–8 bedrooms | Removes typos (0 m², 1.8 million m²) and outliers |
| Exact duplicates dropped | Same listing posted twice |

**Result:** 7,443 of 14,289 rows kept (52%), covering all 26 counties. Median floor area 115 m²,
median price €375,000.

### Model and results

Same pipeline as before: one-hot county, type and BER, plus floor area and bedrooms, into a
gradient-boosting regressor on log price. 80/20 split, seed 11. The baseline is the county median
price.

| | `gbr-1` (synthetic) | `gbr-2` (Daft.ie 2024) |
|---|---|---|
| Training / test rows | 16,000 / 4,000 | 5,954 / 1,489 |
| MAE baseline / model | €101,074 / €45,027 | €187,771 / €109,784 |
| MAPE baseline / model | 30.9% / 12.5% | 44.0% / **25.8%** |
| Improvement over baseline (MAE) | 55.5% | **41.5%** |
| R² | 0.869 | 0.687 |
| Range (10th–90th percentile of actual/predicted) | 0.82x–1.22x | 0.67x–1.42x |

The error is higher on real data, as expected. The synthetic data were generated from a formula the
model could learn almost exactly, while real listings include location within a county, condition,
site size and finish, which we do not have. The model still clearly beats the baseline (US-402
acceptance criterion), and its behaviour makes sense: Dublin > Cork > Leitrim, bigger homes and
better BERs are worth more.

### Limitations (KI-04)

- **Asking prices, not sale prices.** Daft listings are what sellers ask. The PPR has sale prices but
  no floor area or BER, so it cannot be used for this model.
- **One snapshot from 2024**, not updated.
- **Few A1 homes** (22 listings), so estimates for the best BERs are less reliable.
- **Wide range** (0.67x to 1.42x). The estimate is a guide; the underwriter decides.

### Effect on the rest of the system

New estimates change the seed data's stories. The seed's story check (`seed_emulator.py
--check-only`) found one application (AL-2026-0115) whose LTV went above 90%. Its synthetic loan and
deposit are adjusted (never the valuation), as the D9 rule requires.

## 2. Agent orchestration: why no CrewAI, AutoGen or LangGraph

The brief suggests CrewAI, AutoGen or LangGraph. We built the agent committee in plain Python
(`ai/committee.py`), for these reasons:

1. **The flow is fixed.** The four agents always run in the same order: Affordability, Valuation,
   Market & Macro Researcher, then Underwriting Strategist. There are no loops, no agent choosing the
   next agent, and no conversation between agents. Those are the features the frameworks are built
   for. For a fixed pipeline a framework adds a layer without adding a capability.
2. **Numbers must be deterministic.** All LTI, LTV, DTI and repayment figures come from one tested
   calculation module (US-410). The LLMs only explain and judge, and a rule-based floor stops an LLM
   from giving a better verdict than the numbers allow. With plain function calls it is clear which
   values come from code and which from an LLM.
3. **Auditability.** Each agent returns one step record (input facts, provider and model, prompt
   version, output, reasoning, verdict, latency and timestamp; US-415). The steps are saved with the application and summarised in the
   credit memo that is hashed on the chain (US-332). Owning the step format makes this simple.
4. **Three providers, one client.** Agents use Groq, Gemini and a local Ollama model (US-421) through
   one small OpenAI-compatible client configured in `ai/llm/models.toml`. We did not need a
   framework's model abstraction.
5. **Testability.** Each agent takes the LLM as a parameter, so tests replace it with a fake. The AI
   package has 192 tests that run in about 2 seconds without network or API keys.
6. **Fewer dependencies** to install in Docker and to keep compatible.

**Trade-off.** A framework would give us retries, tracing and parallel steps for free. We would
choose LangGraph if the flow becomes dynamic (see Future enhancements).

## 3. Review of objectives (AI stories)

| Story | Objective | Result |
|---|---|---|
| US-401 | Cleaned housing dataset | **Achieved** after feedback: real Daft.ie 2024 listings (was synthetic) |
| US-402 | Valuation model beats a simple baseline | **Achieved**: MAPE 25.8% vs 44.0% baseline |
| US-403 | Valuation endpoint | **Achieved**: `POST /valuations` returns estimate, range and model version |
| US-405 | Approval-likelihood indicator | **Achieved**, but it is a fixed rule, not calibrated on real lending outcomes (KI-06) |
| US-410 | One tested calculation module | **Achieved**: LTI, LTV, DTI, stressed DTI and repayments, used by every agent |
| US-411 | Affordability Agent | **Achieved** |
| US-412 | Valuation Agent | **Achieved**; slow on CPU, 2–3 minutes per committee run (KI-07) |
| US-413 | Market & Macro Researcher Agent | **Achieved**; figures come from search snippets and may not be the latest release (KI-05) |
| US-414 | Underwriting Strategist Agent | **Achieved** |
| US-415 | Record every agent step | **Achieved** |
| US-421 | Two cloud LLM APIs plus one local model | **Achieved** (Groq, Gemini, Ollama). Not achieved: failover. When Gemini is down the committee fails (KI-01) |
| Brief | Use CrewAI, AutoGen or LangGraph | **Not used**, by choice; justified in section 2 |

## 4. Future enhancements (AI)

- **Sale prices with features.** Join PPR sales to BER certificates or listings by address or Eircode,
  so the model learns from what homes sold for, not what was asked.
- **Better location features.** The dataset has latitude and longitude. Distance to city centres or
  a small-area price index would cut the error inside large counties like Cork and Dublin.
- **Regular retraining** with a newer dataset, and tracking the error over time.
- **Provider failover.** If one LLM provider fails, try another, so the committee does not stop
  (KI-01, KI-02).
- **LangGraph when the flow becomes dynamic**, for example to ask the borrower for missing documents,
  to re-run one agent, or to escalate a borderline case to a human, with checkpoints between steps.
- **A calibrated approval likelihood** trained on real lending decisions instead of a fixed rule
  (KI-06).
- **A faster valuation agent**: a GPU or a smaller local model (KI-07).
