# Project Context Document: AI Virtual Wardrobe & Outfit Recommendation Assistant

## 1. Problem Statement

People own large wardrobes but routinely feel like they "have nothing to wear" because they lack a fast way to see, search, and combine what they already own by occasion, weather, or mood. Existing wardrobe apps largely digitize clothes and let users manually plan outfits, but few combine natural-language, conversational recommendation with automatic tagging and photorealistic visualization of the user actually wearing the suggested outfit. This project builds a mobile-first web app where a user photographs their wardrobe once, then chats with an AI stylist ("help me dress for work") that automatically retrieves, mixes, and matches items from their own closet and shows a generated image of them wearing the result.

## 2. User Research

### Target users
- Working professionals and students with moderate-to-large wardrobes who feel decision fatigue dressing for varied occasions (office, casual, formal, party).
- Fashion-conscious users who enjoy experimenting with combinations but want a faster, low-effort way to plan outfits from what they already own (sustainability/re-wear angle).
- Users interested in visualizing outfits before committing, especially for new or rarely-worn items.

### Core user needs
- "I want to know what to wear without physically trying combinations on."
- "I want to reuse and remix what I already own instead of buying more."
- "I want a quick way to catalog my clothes without manual tagging effort."
- "I want to see how an outfit will actually look on me before deciding."

### Jobs-to-be-done
1. Digitize wardrobe once with minimal manual effort (automatic tagging).
2. Get occasion-based recommendations through natural conversation.
3. Get single-item matching help (e.g., "I have this skirt, find a top").
4. Visually preview the recommended outfit on their own photo/avatar.

## 3. Competitive Landscape

Several digital wardrobe and AI styling apps already exist, validating the market need while leaving clear gaps this project can address.

| App | Core Focus | Outfit Recommendation | Virtual Try-On | Notes |
|---|---|---|---|---|
| Whering | Digital wardrobe + styling, free tier | Community/remix based | Limited | Popular free entry point for wardrobe digitization[^1][^2] |
| Acloset | All-in-one wardrobe + AI stylist chat | AI chat tied to calendar/weather | Basic | Strong closet digitization, millions of downloads[^3][^1] |
| Fits | Wardrobe analytics | Data/insights driven | No | Focused on wardrobe usage stats rather than generation[^1] |
| Style DNA | Color analysis | Selfie-based palette matching | No | Narrow focus on color/seasonal analysis, not full outfit generation[^1] |
| Cladwell | Capsule wardrobe planning | Rule-based planning | No | Aimed at minimalist/intentional wardrobes[^1][^2] |
| Stylebook | Closet organization | Manual planning tools | No | Organization and cost-per-wear tracking, not AI-driven[^2] |
| Slidez AI | AI stylist + try-on, shopping-oriented | Personalized, cross-platform import | Yes (integrated) | Closest analog; combines chat-based styling with try-on but is shopping/e-commerce oriented rather than closet-first[^1] |

### Competitive gap this project fills
Most competitors either focus on wardrobe organization (Whering, Stylebook, Cladwell) or on styling advice (Acloset, Style DNA) without combining automatic vector-based tagging, conversational occasion-based retrieval, and photorealistic self-visualization in one closet-first (not shopping-first) flow. This project's differentiation is a fully automatic embedding-based tagging pipeline (no manual categorization) paired with a chat-driven recommendation and generation loop, built entirely on open-source Hugging Face models rather than paid APIs.

### SWOT Analysis

| Strengths | Weaknesses |
|---|---|
| Automatic tagging removes the single biggest friction point (manual cataloging) in existing apps | Free/open-source model inference will have latency and rate-limit constraints compared to paid APIs |
| Conversational, occasion-based retrieval is more natural than manual filters | Segmentation and try-on quality on amateur wardrobe photos may be inconsistent |
| Combines retrieval + generation into a single closed loop (recommend, then visualize) | No commerce/shopping layer, so no revenue path from affiliate sales like Slidez |
| Fully open-source stack keeps operating cost near-zero | Cold-start problem: value only appears once a substantial wardrobe is uploaded |

| Opportunities | Threats |
|---|---|
| Growing interest in wardrobe sustainability and "shop your closet" behavior[^2] | Well-funded competitors (Slidez, Acloset) already offer try-on and AI chat |
| Underserved niche: closet-first (not shopping-first) AI stylist | Hugging Face free-tier inference rate limits could degrade UX at scale |
| Potential to extend into capsule wardrobe planning, sustainability tracking | Image quality/bias issues in open-source virtual try-on models |

## 4. Recommended Model Stack (Open-Source, API-Based, No Local Hosting)

All four required model types have viable, already fine-tuned Hugging Face options that can be called via hosted inference (Spaces API or Inference Endpoints) rather than self-hosted:

| Task | Recommended Model | Why |
|---|---|---|
| Fashion embeddings (CLIP-like) | **`Marqo/marqo-fashionSigLIP`** (local inference via `open_clip`) — deviation from the originally recommended `patrickjohncyh/fashion-clip`; see note below. | Purpose-built fine-tune of CLIP on 800K Farfetch fashion image-text pairs; outperforms base CLIP and LAION-CLIP on fashion retrieval/classification benchmarks (0.83 vs 0.66 accuracy on FMNIST-style benchmark), small enough (ViT-B/32, ~150M params) for fast inference[^4][^5][^6]. |

> **Implementation deviation (Phase 1):** the fashion embedding model actually implemented is **Marqo-FashionSigLIP** (`Marqo/marqo-fashionSigLIP`), run locally via `open_clip`, not FashionCLIP as originally recommended above. The switch was made after observed performance differences favoring Marqo-FashionSigLIP for this pipeline. Local inference (rather than hosted API) was chosen because Marqo-FashionSigLIP ships a custom OpenCLIP architecture not served by the standard `transformers` hosted inference path used elsewhere in the stack. See `backend/app/ai/segmentation.py` for the implementation and `backend/requirements.txt` for the pinned dependency versions/rationale.
| Clothing segmentation | `mattmdjaga/segformer_b2_clothes` or `sayeed99/segformer_b3_clothes` | SegFormer fine-tuned on the ATR human-parsing dataset; outputs per-class masks (upper-clothes, skirt, pants, dress, shoes, belt, scarf, bag, hat) needed to separate multi-item photos into individual garment crops before embedding, with reported mean IoU ~0.69[^7][^8]. |
| VLM for prompt understanding | Small open VLM (e.g., SmolVLM-Instruct 2B or Qwen2-VL 2B/7B) | SmolVLM is explicitly designed to be small, fast, and memory-efficient (encodes an image in ~1.2k tokens vs 16k for Qwen2-VL), making it well suited to free/rate-limited hosted inference for turning "help me dress for work" into an enhanced search query and later reasoning over retrieved candidates[^9]. Qwen2-VL-2B/7B is a strong fallback with wide HF Inference support[^10][^11]. |
| Virtual try-on / image generation | `yisol/IDM-VTON` (Hugging Face Space with API) | IDM-VTON is a two-UNet diffusion architecture built on Stable Diffusion XL specifically for realistic garment-on-person compositing; it is one of the most widely adopted open-source VITON models (4.6k+ GitHub stars) with a public Hugging Face Space exposing an inference API, avoiding the need to self-host a diffusion pipeline[^12][^13][^14]. |

Notes on constraints: because paid APIs are excluded, the recommendation engine should be architected to tolerate the latency and rate limits of free Hugging Face Inference/Space endpoints — e.g., asynchronous job handling, caching of embeddings so segmentation/CLIP encoding runs once at upload time (not per query), and only invoking the VLM and try-on model on-demand when the user actively requests a recommendation or visualization.

## 5. User Flow

### Flow A — Wardrobe onboarding
1. User signs up / logs in (auth).
2. User uploads clothing item photos (single or multi-item images).
3. Backend runs segmentation on multi-item images to isolate individual garments.
4. Each garment crop is passed to FashionCLIP to generate an embedding vector plus inferred metadata (category: top/bottom/shoes/accessory; style: formal/casual/work/party; color, etc.).
5. Embedding + metadata + image reference stored in vector DB and relational DB, linked to the user's wardrobe.

### Flow B — Occasion-based recommendation (chat)
1. User opens chat and types a prompt (e.g., "help me dress for work").
2. VLM interprets intent and rewrites it into an enhanced, fashion-domain search prompt (e.g., style, formality, likely garment types needed).
3. Enhanced prompt is embedded via FashionCLIP text encoder and matched against the user's wardrobe vectors (top-k semantic search).
4. FashionCLIP-based selector filters the batch: ensures category coverage (one top, one bottom or one dress — not both, plus optional shoes/accessory), removes redundant or low-relevance matches, and respects occasion tags.
5. App returns a titled outfit recommendation card with the images of the exact wardrobe items selected.

### Flow C — Item-anchored matching
1. User uploads/selects a specific item they already plan to wear (e.g., a new skirt) and asks for a complementary piece.
2. System embeds the anchor item, constrains retrieval to complementary categories only (e.g., tops), and returns matches from the wardrobe.

### Flow D — Visualization
1. From the outfit recommendation screen, user taps "Visualize."
2. If no avatar/photo exists yet, user is prompted to upload one (or select a previously saved avatar); user can also swap in a new avatar at this step.
3. Selected outfit images + user photo are sent to the virtual try-on model.
4. Generated image of the user wearing the outfit is displayed back on the recommendation screen.

## 6. Sitemap

- Auth (Sign up / Log in / Forgot password)
- Home / Dashboard (recent recommendations, quick chat entry)
- Wardrobe
  - Upload item(s)
  - Wardrobe grid (browse by auto-tag: tops, bottoms, shoes, accessories)
  - Item detail (image, inferred tags, delete/edit)
- Chat / Stylist
  - Conversation view
  - Item-anchored matching mode (upload item to match)
- Outfit Recommendation Result
  - Outfit card (title + item images)
  - Visualize button → Try-On result view
- Avatar / Profile Photo management
  - Upload/replace avatar
  - Saved avatar selector
- Account Settings

## 7. Wireframe Notes

- **Mobile-first, single-column layouts** throughout; bottom tab navigation for Home, Wardrobe, Chat, Profile.
- **Wardrobe upload screen**: large camera/upload CTA, multi-select for batch upload, progress indicator per image while segmentation/embedding runs in the background (async, non-blocking).
- **Wardrobe grid**: filter chips generated from auto-tags (e.g., "Work", "Party", "Tops") rather than manual folders, reinforcing that tagging is automatic.
- **Chat screen**: standard chat bubble UI; system responses render as rich cards (not plain text) when an outfit is returned, with item thumbnails inline.
- **Outfit result card**: title (e.g., "Smart Casual for the Office"), 2-4 item thumbnails in a row, a prominent "Visualize" button below.
- **Visualize flow**: modal/sheet to upload or pick an avatar the first time; subsequent visualizations reuse the last avatar by default with a small "change avatar" affordance.
- **Try-on result screen**: full-bleed generated image, with a back-to-outfit and a "save/share" affordance (save is core scope; share/export is optional/stretch).

## 8. System Architecture (High-Level Sketch)

- **Frontend**: React, mobile-first responsive layout, communicates with backend via REST.
- **Backend**: FastAPI service exposing endpoints for auth, wardrobe CRUD/upload, chat/recommendation, and visualization.
- **Relational database**: NeonDB (Postgres) storing users, wardrobe item metadata, chat history, avatar references.
- **Vector database**: ChromaDB or Pinecone storing FashionCLIP embeddings per wardrobe item, filterable by user ID and auto-inferred metadata (category, occasion tags).
- **Model inference layer**: FastAPI backend calls out to Hugging Face hosted Inference API / Spaces for: segmentation model, FashionCLIP (image + text encoding), VLM (prompt enhancement + selection reasoning), and IDM-VTON (image generation) — no local model hosting.
- **Processing pipeline (upload time)**: Image → Segmentation → per-garment crop → FashionCLIP embedding + auto-tag extraction → store vector + metadata.
- **Processing pipeline (query time)**: User prompt → VLM prompt enhancement → FashionCLIP text embedding → vector similarity search (top-k) → FashionCLIP-based category-aware selector → outfit response.
- **Processing pipeline (visualization)**: Selected outfit images + user avatar → IDM-VTON API → generated image returned to frontend.

## 9. Expected Outcomes

- A working end-to-end mobile-first web app where a user can upload a wardrobe, receive occasion-based outfit suggestions purely from their own closet, and see a generated visualization of themselves wearing the suggestion.
- Fully automatic tagging pipeline requiring zero manual categorization from the user.
- A cost-structure that relies entirely on open-source Hugging Face models via hosted inference, with no paid model APIs, validated against known small/fine-tuned model options (FashionCLIP, SegFormer-clothes, SmolVLM/Qwen2-VL, IDM-VTON).[^4][^7][^9][^13]
- A differentiated product positioning versus existing wardrobe apps (Whering, Acloset, Fits, Style DNA, Cladwell) by combining automatic tagging, conversational retrieval, and try-on visualization in a single closet-first flow rather than a shopping-first one.[^1][^2]

## 10. Development Plan (Epics & Work Items)

Structured for direct conversion into Jira epics/tasks. Maximum 4 epics, 40 total work items, covering discovery/research through to a functional MVP.

### Epic 1: Product Discovery & Design (10 items)
1. Define problem statement and success metrics document.
2. Conduct competitive analysis write-up (Whering, Acloset, Fits, Style DNA, Cladwell, Slidez).
3. Build SWOT analysis grid for the product.
4. Create user personas (2-3 target user types).
5. Map user journey (onboarding → chat recommendation → visualization).
6. Draw user flow diagrams for all four flows (onboarding, occasion recommendation, item-anchored matching, visualization).
7. Build moodboard and visual reference research (UI style, color palette, typography direction).
8. Produce sitemap diagram.
9. Produce low-fidelity wireframes for all core screens.
10. Produce clickable mid-fidelity prototype for stakeholder review.

### Epic 2: Core Platform & Wardrobe Pipeline (12 items)
1. Set up FastAPI project scaffold and NeonDB schema (users, wardrobe items, chat history, avatars).
2. Implement authentication (signup/login/session handling).
3. Set up vector database (ChromaDB/Pinecone) and connection layer.
4. Build image upload endpoint(s) with storage handling.
5. Integrate segmentation model API (SegFormer-clothes) for multi-item image splitting.
6. Integrate FashionCLIP image-embedding API and store vectors + auto-tags.
7. Build automatic metadata/tag extraction logic from FashionCLIP outputs (category, occasion, color).
8. Build wardrobe browsing/listing endpoints with tag-based filtering.
9. Build avatar upload and avatar management endpoints.
10. Build React wardrobe upload screen (mobile-first).
11. Build React wardrobe grid/browse screen with tag filters.
12. Write integration tests for upload-to-embedding pipeline.

### Epic 3: Chat-Based Recommendation Engine (10 items)
1. Integrate VLM API for prompt understanding and query enhancement.
2. Build FashionCLIP text-embedding + vector similarity search endpoint.
3. Implement category-aware outfit selector logic (one top/bottom or dress, optional shoes/accessory, no conflicting combos).
4. Build item-anchored matching mode (user uploads an item, system returns complementary category matches).
5. Build chat backend endpoint tying together VLM → retrieval → selector → response.
6. Design and implement outfit recommendation response schema (title + item list).
7. Build React chat UI with rich outfit card rendering.
8. Build item-anchored matching UI (upload item within chat).
9. Handle rate-limit/latency resilience for external model calls (retries, async status polling).
10. Write end-to-end tests for recommendation flow scenarios (full outfit, item-anchored, no-match case).

### Epic 4: Visualization & Launch Readiness (8 items)
1. Integrate IDM-VTON API for garment-on-person image generation.
2. Build visualization endpoint accepting outfit images + avatar image.
3. Build avatar selection/upload modal in the outfit result screen.
4. Build React try-on result screen (generated image display, save action).
5. Implement caching/reuse of last-used avatar across sessions.
6. Conduct end-to-end QA across the full journey (upload → chat → recommend → visualize).
7. Performance and rate-limit tuning of all four model API integrations.
8. Prepare MVP demo build and release notes.

Total: 10 + 12 + 10 + 8 = 40 work items across 4 epics.

---

## References

1. [Best AI Stylist Apps to Upgrade Your Style in 2026 - Slidez](https://www.slidez.social/blog/best-ai-stylist-apps) - Discover the 6 best AI stylist apps in 2026. Compare Slidez, Acloset, Whering, Fits, Style DNA, and ...

2. [Best Digital Wardrobe and AI Closet Apps | Outfint Blog](https://outfint.com/blog/closet-app-guide-ai-wardrobe-apps/) - Apps like Outfint, Stylebook, Whering, and Acloset all sit in that wider category, but they solve sl...

3. [Acloset - AI Fashion Assistant - Apps on Google Play](https://play.google.com/store/apps/details?id=com.looko.acloset&hl=en) - Acloset is your all-in-one digital wardrobe and personal stylist. Digitize your clothes and discover...

4. [EMaghakyan/fashion-clip](https://huggingface.co/EMaghakyan/fashion-clip) - FashionCLIP is a CLIP-based model developed to produce general product representations for fashion c...

5. [patrickjohncyh/fashion-clip: FashionCLIP is a ...](https://github.com/patrickjohncyh/fashion-clip) - FashionCLIP is a CLIP-like model fine-tuned for the fashion domain. We are now on Hugging Face! The ...

6. [README.md · patrickjohncyh/fashion-clip at ...](https://huggingface.co/patrickjohncyh/fashion-clip/blame/428e16987ee6d2554fb8236afeec23a59cd3a548/README.md) - FashionCLIP was not developed for model deplyoment - to do so ... We do not expect our fine tuning t...

7. [mattmdjaga/segformer_b2_clothes](https://huggingface.co/mattmdjaga/segformer_b2_clothes) - SegFormer model fine-tuned on ATR dataset for clothes segmentation but can also be used for human se...

8. [sayeed99/segformer_b3_clothes](https://huggingface.co/sayeed99/segformer_b3_clothes) - SegFormer model fine-tuned on ATR dataset for clothes segmentation but can also be used for human se...

9. [SmolVLM - small yet mighty Vision Language Model](https://huggingface.co/blog/smolvlm) - This blog post introduces SmolVLM, a 2B VLM, SOTA for its memory footprint. SmolVLM is small, fast, ...

10. [Qwen2-VL is here! Qwen2-VL-2B and Qwen2-VL-7B are ...](https://www.reddit.com/r/LocalLLaMA/comments/1f46bmh/qwen2vl_is_here_qwen2vl2b_and_qwen2vl7b_are_now/) - Qwen2-VL-2B and Qwen2-VL-7B are now open-source under the Apache 2.0 license, and the API for the po...

11. [Unsloth Model Catalog](https://unsloth.ai/docs/get-started/unsloth-model-catalog) - Unsloth LLMs directory for all our Dynamic GGUF, 4-bit, 16-bit models on Hugging Face. can be used f...

12. [WeShopAI Virtual Try On](https://huggingface.co/spaces/WeShopAI/WeShopAI-Virtual-Try-On) - The WeShopAI-Virtual-Try-On Demo on HuggingFace space is free for trials. Any solicitation for payme...

13. [IDM VTON - a Hugging Face Space by yisol](https://huggingface.co/spaces/yisol/IDM-VTON) - This app lets you upload a photo of a person and an image (or description) of a clothing item, then ...

14. [Comparing the Top 4 Open Source Virtual Try On (VITON) ...](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models) - IDM-VTON takes a bolder approach: instead of just guiding, it focuses on training the main model (UN...

