# وفر (Wafer)

موقع ثابت على GitHub Pages يقارن أسعار وعروض المتاجر السعودية حسب المدينة. السكربت في `scraper/` (بايثون، مكتبة قياسية فقط) يعمل على GitHub Actions ويكتب ملفات JSON في `docs/`.

## Updated Production Standards: Typography, AI Provider & Performance
When writing, reviewing, or refactoring code in this repository, enforce the following standards:

1. **Typography & Client Appeal:**
   - Use popular, modern, high-converting free fonts (**IBM Plex Sans Arabic**, **Cairo** or **Tajawal** for Arabic; **Inter** for English).
   - **Self-Hosted Delivery:** keep the free `.woff2` files locally in the project (`docs/fonts/`, local CSS `@font-face`), never external CDN links, for speed and user privacy.

2. **AI Provider & Cost Optimization:**
   - Use the **DeepSeek API** (`deepseek-chat` / `deepseek-reasoner`) instead of OpenAI / ChatGPT for any AI task: document/receipt parsing (Sanad / flyer extraction) and text normalization. (Owner approved: `scraper/sources.py` `_ai_names` cleans D4D flyer titles with `deepseek-chat`; it may only copy words from the title, prices never pass through it, key = GitHub secret `DEEPSEEK_API_KEY`. Shelf scrapers stay deterministic.)
   - **Strict Grounding:** extracted product names, prices and receipt/offer details must strictly match source data; never hallucinate or interpolate missing values.
   - Prefer deterministic parsers for repetitive HTML/JSON extraction.

3. **Privacy, Scalability & API Protection:**
   - **No Unconsented Session Recording:** no session replay/recording scripts unless gated behind user consent.
   - **Email Compliance:** any transactional or promotional email must include a working `Unsubscribe` link/header.
   - **Asset Licensing:** store verified assets locally or in our own object storage (e.g., Cloudflare R2); never hotlink unverified external image URLs.
   - **Rate Limiting & Caching:** rate-limit public APIs/scrapers; cache frequent read queries (store listings, city filters, daily offers) with sensible TTLs.
   - **Database & Timeouts:** index frequently queried columns (`city`, `store_id`, `updated_at`, `product_name`), avoid `SELECT *`, keep writes idempotent, set explicit timeouts on all external HTTP/scraper requests.
   - **Age Verification:** 13+ check on sign-up flows.
