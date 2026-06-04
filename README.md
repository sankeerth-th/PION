# PION Warehouse Platform

PION Warehouse Platform is a local-first internal warehouse app. The first production module is PION, a purchase-order versus invoice checker that extracts structured line rows, normalizes quantities and money, compares rows deterministically, and returns exact PO edits needed to match the invoice.

No OpenAI API, cloud AI, paid API keys, or external AI service is used. Final quantity, unit price, line total, subtotal, tax, freight, discount, credit, and grand total decisions are deterministic Python.

## Quick Start For Workers

Workers do not need to run `pip`, `npm`, `uvicorn`, Vite, or tests manually. First run may take a few minutes because the app installs local dependencies and builds the frontend. Later runs should be faster.

macOS:

1. Install Python 3.10+ from <https://www.python.org/downloads/>.
2. Install Node.js LTS from <https://nodejs.org/>.
3. Optional: install/open Ollama and run `ollama pull gemma3:12b` for the recommended local model.
4. Double-click `START_LOCAL_PO_CHECKER.command`, or run `./START_LOCAL_PO_CHECKER.command`.
5. Leave the terminal window open while using the app.

Windows:

1. Install Python 3.10+ from <https://www.python.org/downloads/>.
2. Install Node.js LTS from <https://nodejs.org/>.
3. Optional: install/open Ollama and run `ollama pull gemma3:12b` for the recommended local model.
4. Double-click `START_LOCAL_PO_CHECKER.bat`.
5. Leave the terminal window open while using the app.

Linux:

1. Install Python 3.10+ and Node.js LTS with your distro package manager or official installers.
2. Optional: install/open Ollama and run `ollama pull gemma3:12b` for the recommended local model.
3. Run `./START_LOCAL_PO_CHECKER.sh`.
4. Leave the terminal window open while using the app.

The worker start script serves the built React app and FastAPI backend from one local address:

```text
http://127.0.0.1:8000
```

If port `8000` is already in use, the script will choose the next available local port and open that URL. It binds only to `127.0.0.1`; it does not expose the app on the local network. PDFs, reports, SQLite data, and logs stay on this computer.

Ollama is optional. The app does not need or search for Ollama model file paths because Ollama manages model storage internally. The app only checks the local Ollama API at `http://localhost:11434/api/tags` and lists models that Ollama says are installed. `gemma3:12b` is the recommended default, but AI Settings can select any installed local Ollama model. If Ollama is not running, deterministic comparison still works. To install the recommended model, run:

```bash
ollama pull gemma3:12b
```

This GitHub repository is private. A link alone will not work for workers unless they are invited as collaborators or receive a prepared release ZIP.

## Current Stack

```text
backend/
  app/
    extraction/       PyMuPDF, pdfplumber, page analysis, optional extractor stubs
    normalization/    money, quantity, identifiers, totals, row warnings
    comparison/       deterministic matcher and discrepancy engine
    reports/          JSON report and CSV export
    storage/          SQLite jobs, uploads, rows, reports, debug, settings
    ai/               local Ollama advisory seam owned by Thread 2
frontend/
  src/
    core/            platform shell, menu, dashboard, module routing
    components/      PION workflow UI, report tables, settings panels
    lib/             frontend API and formatting helpers
    types/           shared report and API response types
```

## Platform Modules

- `Dashboard / Home`: local module launcher and platform landing page.
- `PION`: PO versus invoice checker. Accounting math and PO edit recommendations remain deterministic Python.
- `Image Creation / Poster Studio`: password-protected image generation for warehouse posters, new arrivals, back-in-stock graphics, store notices, and product promos. OpenAI image calls are made by the backend only.
- `Warehouse Settings`: scaffold only. It shows store profiles and future brand/logo placeholders.
- `AI Provider Settings`: local Ollama settings plus server-side image provider status. OpenAI keys are never exposed to the frontend.

Cheque cropping and document scanning are future modules. They are not active now.

## Backend Setup

This section is for developer mode. Workers should use the Quick Start scripts above.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. pytest
uvicorn app.main:app --reload --port 8000
```

Health check:

```bash
curl http://localhost:8000/api/health
```

## Frontend Setup

This section is for developer mode. Worker mode does not require Vite or a second terminal.

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://localhost:5173
```

The Vite dev server proxies `/api` calls to `http://localhost:8000`.

## Deterministic Workflow

1. Open the PION module from the platform menu.
2. Upload one PO PDF and one invoice PDF.
3. Backend validates PDF extension, content type, file signature, size limit, and stores files in a job-specific local directory.
4. PyMuPDF runs multiple deterministic strategies: `find_tables(lines)`, `find_tables(text)`, coordinate-based word layout, and text-line fallback.
5. The coordinate layout parser groups words by visual `y` position, starts rows from left-side line/quantity/identifier columns, attaches wrapped description lines, and reads unit/line totals from right-side money columns.
6. pdfplumber runs as structured table cross-check/fallback.
7. Page analysis records page count, text-layer presence, text length, image count, scanned-page warnings, selected extraction strategy, strategy scores, math-valid row counts, rejected candidate-line counts, small rejected-line samples, and rejection reasons.
8. Normalization separates product rows from subtotal/tax/freight/discount/credit/grand-total rows.
9. Optional Analysis Instructions are captured as structured `analysis_context`.
10. Matching compares invoice product rows against PO product rows with deterministic rules.
11. Report builder produces summary, exact PO changes, missing/extra lines, non-money differences, manual review, totals review, business adjustment review, extraction preview, and debug data.

Markdown or MarkItDown context is optional readable context only. It is not a source of truth for quantities, prices, totals, or final PO actions.

## Matching Confidence

Priority:

1. Exact barcode/UPC match: high, `0.99`
2. Exact item number match: high, `0.97`
3. Exact SKU match: high, `0.95`
4. Normalized description + same unit price + same quantity: medium, `0.88`
5. Normalized description + same unit price but quantity differs: medium, `0.80`
6. Similar description only: manual review

If barcode, item number, or SKU conflicts, the app does not auto-match by description for money-changing edits. It sends the row to manual review.

## Wholesale Text-Line Fallback

Some wholesale PDFs expose each row as one text line or as coordinate-positioned words instead of clean table columns. The primary deterministic parser now handles this generic visual pattern:

```text
<line_number> <quantity> <barcode_or_sku> <description with spaces> <unit_price> <line_total>
```

It treats the first integer as the line number, the second numeric token as quantity, a long digit token as UPC/barcode, and right-side money values as unit price and line total. It preserves the original visual lines, raw word boxes, bounding box, selected strategy, and quality score. Prices are removed from descriptions, and rows are flagged for review when `quantity x unit price` does not match the parsed line total.

## Optional Max-Accuracy Extractors

The base app still runs with `requirements.txt`. For difficult local PDFs, install optional local-only extractors:

```bash
cd backend
source .venv/bin/activate
pip install -r requirements-extraction.txt
```

Optional system tools may be needed:

- `tabula-py`: Java runtime.
- `ocrmypdf`: Ghostscript and Tesseract.
- `camelot-py`: Ghostscript for lattice mode.
- `docling`: heavier local document parsing/OCR stack.

If these tools are not installed, the app does not crash; debug output records that the optional extractor is unavailable.

## Reading The Report

- `Correct Matches`: matched product rows with no PO edit needed.
- `Grouped Product Review`: possible split/combined product-family lines, such as one broad PO line matching several invoice variants.
- `Exact PO Changes Needed`: deterministic money-changing matched rows only, such as quantity, unit price, or line total changes.
- `Missing on PO but Present on Invoice`: add these invoice rows to the PO.
- `Present on PO but Missing on Invoice`: remove these PO rows or verify they should remain open.
- `Non-Money-Changing Differences`: money matches, but description, SKU, barcode, or item number differs.
- `Needs Manual Review`: duplicate candidates, conflicting identifiers, low extraction confidence, unreadable fields, fuzzy description matches, or row warnings.
- `Totals / Charges Review`: subtotal, tax, freight, discounts, credits, grand totals, line-item sums, and total mismatch warnings.
- `Business Adjustments / User Instructions Review`: captured notes, structured discount/shipping/tariff/missing-quantity instructions, deterministic allocations, effective unit-cost impact, and manual-review warnings.

Subtotal, total, payment type, on-account, amount-due, balance-due, paid/payment, discount, freight, shipping, tax, tariff, duty, credit, deposit, and adjustment rows are excluded from product matching. They can appear in totals/charges or business-adjustment review, but they should never appear as missing PO products.

## Analysis Instructions

Before running analysis, use `Analysis Instructions` to record vendor or buyer context such as discounts, missing boxes, shipping allocation, or tariff/duty handling. Free-text notes are always stored and shown in the report, but Thread 1 only applies math from structured controls.

Structured options support:

- Shipping/freight: keep separate, allocate across all products by quantity, allocate by line total, or allocate only to a product group.
- Discount/credit: keep separate or allocate by quantity, line total, unit/box, cost, or product group.
- Tariff/duty: keep separate, allocate by product cost, or allocate only to a product group.
- Product group keywords: examples include `Geek Bar 25K`, `Flying Horse`, `15K`, or another anonymized product family.
- Missing quantity/item: requires a structured product group and quantity adjustment; otherwise it becomes manual review.

The report keeps two concepts separate:

1. Extracted invoice values from the PDF.
2. Business-adjusted effective values from deterministic structured instructions.

Adjusted effective values appear in the business-adjustment section. They do not overwrite the original extracted unit price or line total, and they do not silently replace `Exact PO Changes Needed`.

If a reported total is missing, the UI shows `Not found` for the reported total and uses the line-item sum only when product rows were parsed. If no usable product rows were parsed for a document, the UI shows the line sum and total as unavailable instead of displaying `$0.00` as a trusted value.

If either document extracts zero usable product rows, the report blocks trusted PO edit recommendations. `Exact PO Changes Needed`, missing-on-PO, and present-on-PO sections stay empty, the main reason says the comparison cannot be trusted, and the issue appears in `Needs Manual Review`.

## Image Creation / Poster Studio

Poster Studio is a password-protected module for creating warehouse posters, new-arrival graphics, back-in-stock images, store notices, and product promo images. OpenAI image generation is used only here. PION accounting, extraction, matching, totals, and PO edit recommendations remain deterministic Python and do not use OpenAI.

Default dev credentials for now:

```text
username: Sankeerth
password: Sankeerth
```

The password is validated through a backend PBKDF2 hash, not stored as plaintext. Generate a replacement hash with:

```bash
cd backend
source .venv/bin/activate
python ../scripts/generate_image_creation_password_hash.py "new-password-here"
```

Create or update `backend/.env` locally:

```text
OPENAI_API_KEY=your_real_key_here
OPENAI_IMAGE_MODEL=gpt-image-2
OPENAI_IMAGE_MAX_INPUT_IMAGES_PER_RUN=10
OPENAI_IMAGE_DAILY_IMAGE_LIMIT=15
OPENAI_IMAGE_OUTPUT_DIR=./backend/data/generated_images
IMAGE_CREATION_AUTH_ENABLED=true
IMAGE_CREATION_USERNAME=Sankeerth
IMAGE_CREATION_PASSWORD_HASH=...
```

Never commit `backend/.env`. The frontend never receives the OpenAI API key, and browser code never calls OpenAI directly.

Limits:

- Maximum 10 uploaded input images per generation run.
- Daily limit is 15 generated images per authenticated local user/day.
- Uploaded input images do not count against the daily generated-image limit.
- A run that generates one output image counts as 1 used image.
- Usage is enforced by the backend and stored locally.

Generated images are stored locally under:

```text
backend/data/generated_images
```

The browser receives protected local image URLs such as `/api/image-creation/images/{image_id}`, not filesystem paths.

Logo handling:

```text
frontend/public/assets/novelty-king-logo.png
```

Place the real Novelty King logo there later. The app does not generate, download, or fake a logo. Until the file exists, Poster Studio shows `Logo not uploaded yet`, and backend prompts do not claim that a logo is included.

If the logo file exists at `backend/data/assets/novelty-king-logo.png` or `frontend/public/assets/novelty-king-logo.png`, the backend automatically includes that file as a reference image in Poster Studio generation requests. The browser never receives the raw filesystem path.

The `Direct to Image` button in the PION PO Product Variations / Flavor Finder can prefill Poster Studio with the product group and variation list. It uses PO rows only and does not send invoice rows, PO reports, or accounting data to OpenAI.

## PO Product Variations / Flavor Finder

After analysis, the report page includes `PO Product Variations / Flavor Finder` near the bottom. It searches already-extracted PO rows only. It does not use invoice rows, does not compare against invoice rows, does not edit the PO, and does not change the discrepancy report.

Use it to list flavors, variants, sizes, or product types already present in the purchase order. Include model, size, count, or strength tokens when they matter:

- `Geek Bar 25K` keeps `25K` separate from `15K`.
- `Lost THC 3g` matches `3g`, `3 gram`, and `3 grams`, but excludes `5g` and `8g`.
- `Flying Horse` can list PO variations for that broader product family.

Modes:

- `Strict`: all search words must match.
- `Smart`: allows safe spacing and abbreviation differences, such as `3 gram` and `3g`.
- `Broad`: can match broader product-family terms and shows a warning when results may include multiple families.

The `Require size/count tokens to match` option is checked by default. Quantity and line-value summaries are calculated from PO rows with deterministic `Decimal` math. Optional local model help is not required; this finder is rule-based and any future model labels must stay advisory only.

The finder can also copy WhatsApp-ready customer messages from PO product variations. Two store-specific buttons are available:

- `Copy WhatsApp — Novelty King Memphis`
- `Copy WhatsApp — Novelty King Collierville`

Store profiles:

- Novelty King Memphis: `3090 Broad Ave, Memphis, TN 38112`
- Novelty King Collierville: `325 S Byhalia Rd, Collierville, TN 38017`

WhatsApp message wording adapts to the detected product type:

- THCA/hemp/flower and vape/disposable products use flavor or strain wording and include `21+ only` by default.
- Novelty toys use a light, family-friendly novelty style without age-restricted wording unless restricted keywords are present.
- Candy, snacks, drinks, accessories, electronics, and general novelty items use short customer-facing templates with appropriate headings.

The copy generator cleans dirty extracted variation labels such as `0 0 DUTCH TREAT` into `Dutch Treat`, removes internal terms, and avoids `PO`, `invoice`, `extracted`, and `analysis` language in customer messages. It does not invent prices, discounts, stock counts, or addresses. Standard templates work without Ollama; optional local model polishing, if added later, must remain wording-only and validated against the deterministic variation list.

## API Routes

- `GET /api/health`
- `GET /api/platform/status`
- `POST /api/upload`
- `POST /api/analyze`
- `GET /api/jobs`
- `GET /api/jobs/{job_id}`
- `GET /api/jobs/{job_id}/report`
- `GET /api/jobs/{job_id}/export.csv`
- `GET /api/jobs/{job_id}/debug`
- `POST /api/jobs/{job_id}/po-variations`
- `POST /api/image-creation/login`
- `POST /api/image-creation/logout`
- `GET /api/image-creation/auth/status`
- `GET /api/image-creation/status`
- `GET /api/image-creation/usage`
- `POST /api/image-creation/generate`
- `GET /api/image-creation/images/{image_id}`

`POST /api/analyze` accepts optional multipart field `analysis_context` as JSON. Existing calls with only `po_pdf` and `invoice_pdf` still work.

Thread 2 local model routes also exist under `/api/model/*`, `/api/model/settings`, and `/api/settings/model`. They are advisory only and must not override deterministic math.

Local Ollama assistance is testing-only and opt-in from Local Model Settings. The backend reads installed model names from Ollama `/api/tags`; it does not inspect `~/.ollama` or any model file paths. `gemma3:12b` is recommended because it is stronger for structured JSON and document ambiguity, but qwen, llama, mistral, phi, deepseek, Gemma variants, coder models, and smaller 4B/7B models can be selected if they are installed. Smaller models may fail JSON validation more often; larger models may be slower or require more RAM. Normal analysis does not wait on Ollama. If `Repair low-confidence extracted rows` is enabled and Ollama is reachable, analysis may ask the selected local model for an advisory repair of a capped number of weak rows. The model can only propose field placement from already visible raw text/visual lines. Python rejects the proposal unless quantity, unit price, and line total are visible in the source and pass deterministic `Decimal` math. `Add advisory report annotations` is also opt-in and never changes final totals or PO edit math.

Future row correction seam:

```text
POST /api/jobs/{job_id}/rows/{row_id}/correction
```

Planned correction fields: `corrected_field`, `old_value`, `new_value`, `reason`, `created_at`.

## Security And Local-Only Notes

- PDFs are treated as untrusted files.
- Uploads must be `.pdf`, must look like a PDF, and are limited to 25 MB.
- Upload filenames are sanitized; frontend never receives raw local filesystem paths.
- CORS is limited to local Vite origins.
- The backend does not execute shell commands from user input.
- React renders extracted text as plain text; no `dangerouslySetInnerHTML`.
- Optional local model configuration is restricted to localhost by default.
- No cloud AI or external paid API key is required.

## Troubleshooting

- `No rows extracted`: the PDF may have no text layer, unusual columns, or scanned pages. Check Extraction Preview and `/api/jobs/{job_id}/debug`.
- `Extraction failed for one document`: do not use the report for PO edits. Check rejected candidate lines, extractor warnings, page text lengths, and scanned-page indicators.
- `Scanned PDF`: current build flags image-heavy pages; OCR support is a future optional adapter.
- `Bad totals`: compare line-item sums against Totals / Charges Review. `Not found` means the reported total was not confidently extracted; it is different from a true `$0.00` total.
- `Payment/account rows listed as products`: update to the latest classifier. These rows should be excluded from product comparison and noted in business/totals review.
- `Discount/shipping/tariff not applied`: free-text notes are captured only. Use structured adjustment controls for deterministic allocation.
- `Missing columns`: check selected strategy, strategy scores, rejected line details, and raw visual lines in Extraction Preview.
- `Low confidence`: rows below high confidence show `Review` in the extraction preview. Optional Ollama repair must be enabled in Local Model Settings; math is still checked in Python before repaired fields are used.
- `Selected Ollama model missing`: open AI Settings and choose another installed model from the dropdown, or pull the recommended model with `ollama pull gemma3:12b`.
- `Model JSON failed validation`: the app falls back to deterministic matching. Try `gemma3:12b`, increase timeout for slow first loads, or use a larger local model if available.
- `Wrong match`: conflicting identifiers should land in manual review. Description-only matches are intentionally not automatic.
- `CSV export`: use the `Export CSV` button or `GET /api/jobs/{job_id}/export.csv`.

## Tests

```bash
cd backend
source .venv/bin/activate
PYTHONPATH=. pytest
```

Frontend build:

```bash
cd frontend
npm run build
```

## Known Limitations

- Scanned PDFs may require OCR in a future extractor.
- Some vendor layouts will still require manual review until their tables are tuned.
- Split or combined invoice/PO lines may need the future correction UI.
- Free-text instructions are captured but not parsed into accounting math until Thread 2 adds local advisory parsing.
- POS direct push/import is future only.
- Local Ollama annotations and extraction repair are advisory; deterministic Python still owns accounting math and final PO edit actions.
