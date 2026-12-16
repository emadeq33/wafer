# وفر (Wafer)

موقع ثابت على GitHub Pages يقارن أسعار وعروض المتاجر السعودية حسب المدينة. السكربت في `scraper/` (بايثون، مكتبة قياسية فقط) يعمل على GitHub Actions ويكتب ملفات JSON في `docs/`.

## Updated Production Standards: Typography, AI Provider & Performance
When writing, reviewing, or refactoring code in this repository, enforce the following standards:

1. **Typography & Client Appeal:**
   - Use popular, modern, high-converting free fonts (**IBM Plex Sans Arabic**, **Cairo** or **Tajawal** for Arabic; **Inter** for English).
   - **Self-Hosted Delivery:** keep the free `.woff2` files locally in the project (`docs/fonts/`, local CSS `@font-face`), never external CDN links, for speed and user privacy.

2. **AI Provider & Cost Optimization:**
   - Flyer and offers-page extraction uses **Gemini Flash** (`gemini-3.5-flash-lite`, set by `GEMINI_MODEL`; 2.5 Flash is closed to new keys) (`scraper/ai_extractor.py`, `google-genai`, secret `GEMINI_API_KEY`): the owner chose it because flyers are images and DeepSeek is text-only. Any other text-only AI task uses the **DeepSeek API** (`deepseek-chat` / `deepseek-reasoner`), not OpenAI / ChatGPT.
   - **Strict Grounding:** extracted product names, prices and offer details must strictly match source data; never hallucinate or interpolate missing values. Every extracted number is checked in code; for page text each word of a name must be in the text.
   - Prefer deterministic parsers (JSON-LD, plain HTML) for repetitive extraction; the model reads only what has no data a parser can read.
   - Free tier: `time.sleep(4)` between requests and at most `GEMINI_MAX_CALLS` (150) requests per run.

3. **Privacy, Scalability & API Protection:**
   - **No Unconsented Session Recording:** no session replay/recording scripts unless gated behind user consent.
   - **Email Compliance:** any transactional or promotional email must include a working `Unsubscribe` link/header.
   - **Asset Licensing:** store verified assets locally or in our own object storage (e.g., Cloudflare R2); never hotlink unverified external image URLs.
   - **Rate Limiting & Caching:** rate-limit public APIs/scrapers; cache frequent read queries (store listings, city filters, daily offers) with sensible TTLs.
   - **Database & Timeouts:** index frequently queried columns (`city`, `store_id`, `updated_at`, `product_name`), avoid `SELECT *`, keep writes idempotent, set explicit timeouts on all external HTTP/scraper requests.
   - **Age Verification:** 13+ check on sign-up flows.
