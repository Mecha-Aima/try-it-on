# Try-it-on: Developer Specification

## 1. Virtual Try-On Model Replacement

IDM-VTON is being replaced due to inconsistent performance observed on a colleague's app. Research into open-source VITON alternatives identifies **CatVTON** (`zhengchong/CatVTON`) as the strongest replacement meeting the same criteria (open-source, fine-tuned, hosted-inference-only, no paid API).

| Criterion | IDM-VTON (rejected) | CatVTON (recommended) | OOTDiffusion (backup) |
|---|---|---|---|
| Architecture | SDXL + two UNets (ReferenceNet + encoders) | Single lightweight UNet + VAE, no ReferenceNet or image/text encoders[^1][^2] | Latent diffusion with outfitting UNet[^3][^4] |
| Parameters | Large (SDXL-based, multi-module) | 899.06M total, only 49.57M trainable[^5][^1] | Large (SD-based) |
| Avg. generation time (A100) | ~17s[^6] | ~11s[^6] | ~46s (L40S)[^6] |
| Preprocessing required | Pose estimation, human parsing, captioning | None — only person image + garment + mask[^1][^2] | Human parsing, pose estimation[^7] |
| Structural accuracy | Better texture/color fidelity | More accurate at capturing overall body/garment structure[^6] | Good detail preservation[^3] |
| Hosted HF Space (free) | Yes, ZeroGPU (rate-limited)[^8] | Yes, ZeroGPU-backed Space[^9][^5] | Yes, ZeroGPU Space[^10][^7] |
| License | Non-commercial research use | Non-commercial research use[^9] | Open, code available[^7] |

CatVTON is selected as the primary replacement because independent comparison testing found it the strongest open-source option overall, with faster generation and simpler inference (no pose estimation or parsing preprocessing), reducing pipeline complexity and points of failure. Its lightweight footprint (under 8GB VRAM, ~900M parameters) also makes it well suited to hosted free-tier inference where local hosting is disallowed. OOTDiffusion is documented as a fallback option if CatVTON's hosted Space proves unreliable, though it is slower and requires more preprocessing.[^6][^5][^3][^1][^7]

## 2. Model Stack for Try-it-on

| Capability | Model | Owner track |
|---|---|---|
| Segmentation | `mattmdjaga/segformer_b2_clothes` or `sayeed99/segformer_b3_clothes`[^11][^12] | CLIP/Segmentation + VLM developer |
| Fashion embeddings + selector | **`Marqo/marqo-fashionSigLIP`** (implemented — deviation from `patrickjohncyh/fashion-clip`[^13][^14], see note below) | CLIP/Segmentation + VLM developer |
| VLM (prompt enhancement) | SmolVLM-Instruct (2B) or Qwen2-VL (2B/7B)[^15][^16] | CLIP/Segmentation + VLM developer |
| Virtual try-on | CatVTON (`zhengchong/CatVTON`)[^9][^5] | Frontend + Virtualization developer |

**Implementation note (Phase 1):** Developer 3 swapped the fashion-embedding model from the originally speced FashionCLIP to **Marqo-FashionSigLIP**, run locally via `open_clip` rather than a hosted HF endpoint, after observing better performance for this pipeline's retrieval quality. Because Marqo-FashionSigLIP ships a custom OpenCLIP architecture, `transformers>=5.x` cannot load its checkpoint (meta-tensor error) — `requirements.txt` pins `transformers==4.46.3` and adds `open_clip_torch`/`ftfy`/`timm` specifically for this model. This is a one-way swap already integrated in `backend/app/ai/segmentation.py::RealSegmentationService`; no further action needed for Phase 1 sign-off, but keep it in mind if Phase 2/3 selector logic assumes FashionCLIP's specific embedding space.

## 3. Team Structure & Division of Labor (3 Developers)

Contract-first development governs the build: before implementation begins, the team defines and freezes an OpenAPI contract covering every endpoint (auth, wardrobe, chat/recommendation, visualization), plus three internal AI interface signatures, so all three developers can proceed in parallel without blocking each other. This is the standard pattern for cross-functional parallelization: define the contract collaboratively, generate mocks and types from it, build independently, and integrate at defined checkpoints rather than continuously.[^17][^18][^19][^20]

| Developer | Scope | Deliverable interface |
|---|---|---|
| **Developer 1 — Backend & Orchestration** | FastAPI app, NeonDB schema, auth, vector DB integration, orchestration layer chaining all AI service calls | Implements the OpenAPI contract; builds mock stubs for the three internal AI interfaces; owns retry/async resilience for external calls |
| **Developer 2 — Frontend + Virtualization** | React mobile-first UI for all screens; CatVTON integration for the try-on step | Consumes the OpenAPI contract for UI; exposes `generate_tryon(avatar_image, outfit_images[]) -> result_image` |
| **Developer 3 — CLIP/Segmentation + VLM** | Segmentation service wrapper, FashionCLIP embedding + auto-tagging + selector logic, VLM prompt enhancement and intent detection | Exposes `segment_and_embed(image) -> [{crop, embedding, tags}]`, `select_outfit(candidates, query_embedding) -> outfit[]`, and `enhance_prompt(user_text) -> {search_query, intent, constraints}` |

This consolidation pairs the try-on model with frontend work because CatVTON integration is a thin, self-contained wrapper (send avatar + outfit images, receive an image) with comparatively little business logic, making it a manageable addition to a UI-focused role. Segmentation, FashionCLIP, and the VLM are grouped together because they form one continuous retrieval/understanding pipeline used back-to-back in the chat flow (VLM enhances the prompt, FashionCLIP embeds and selects), so keeping one owner avoids an extra handoff seam in the most logic-heavy part of the system.

### Consistency mechanism (contract-first, 3-developer model)
1. Phase 0: all three developers agree on the OpenAPI contract (endpoints, request/response schemas) and the three internal AI interface signatures before any implementation code is written.
2. Developer 1 builds mock/stub versions of all three AI interfaces (fixed sample outputs) so Developer 2's UI work and Developer 1's own orchestration logic can proceed immediately without waiting on real models.
3. Developer 3 builds and tests the segmentation/FashionCLIP/VLM services independently against the agreed interface signatures, then swaps the real implementation into the stub slot once ready.
4. Developer 2 builds and tests the CatVTON integration independently against the `generate_tryon` signature, then swaps it into the stub slot once ready.
5. Integration checkpoints happen at the end of each phase (Section 5), not continuously, to avoid blocking on partially finished work. Because Developer 3's track carries the heaviest combined logic load (two models plus selector business rules), Developer 1 and Developer 2 absorb extra testing/integration support during Phase 2 to keep timelines balanced.

## 4. System Architecture (Technical)

```
React (mobile-first)                          [Developer 2]
   |  REST (OpenAPI contract)
FastAPI backend                               [Developer 1]
   |-- Auth module (session/token)
   |-- Wardrobe module -> NeonDB (Postgres): users, items, tags, chat_history, avatars
   |-- Vector module -> ChromaDB/Pinecone: item_id -> embedding + metadata
   |-- Orchestration layer:
         upload flow:  image -> [Segmentation Service] -> crops -> [FashionCLIP Service] -> embeddings+tags -> store
         chat flow:    prompt -> [VLM Service] -> enhanced_query -> [Vector Search] -> candidates -> [FashionCLIP Selector] -> outfit
         anchor flow:  anchor_item -> [FashionCLIP Service] -> constrained vector search -> complementary matches
         visualize flow: outfit_images + avatar -> [CatVTON Service] -> generated_image
   |
External hosted inference (Hugging Face):
   - Segmentation endpoint (SegFormer clothes)         [Developer 3]
   - FashionCLIP endpoint (image + text encode)          [Developer 3]
   - VLM endpoint (SmolVLM/Qwen2-VL)                     [Developer 3]
   - CatVTON endpoint (try-on generation)                [Developer 2]
```

Each external call is wrapped with retry/backoff and async job handling in the backend orchestration layer (Developer 1) to tolerate free hosted-inference rate limits.

## 5. Phased Development Plan (Essential Scope Only)

Four incremental, parallelizable phases mapped directly from the context document's user flows, wireframe notes, and SWOT-identified risks (rate limits, segmentation/try-on quality dependency on photo quality).

### Phase 0 — Contract & Foundations (all three developers, ~1 week)
Goal: unblock parallel work.
- Finalize OpenAPI contract for auth, wardrobe, chat, visualize endpoints (Developer 1 + Developer 2 jointly).
- Define internal AI interface signatures: `segment_and_embed()`, `select_outfit()`, `enhance_prompt()`, `generate_tryon()` (all three developers).
- Set up NeonDB schema (users, wardrobe_items, chat_messages, avatars) (Developer 1).
- Set up ChromaDB/Pinecone collection schema keyed by user_id + item_id (Developer 1).
- Set up React project scaffold, navigation shell matching the sitemap (Home, Wardrobe, Chat, Visualize, Profile) (Developer 2).
- Stand up mock responses for all four AI interfaces so Developer 1's orchestration and Developer 2's UI can integrate against fixed sample data (Developer 1).

### Phase 1 — Wardrobe Ingestion Pipeline
Maps to Flow A (onboarding) and the wardrobe upload/browse wireframes.
- Auth implementation: signup/login/session (Developer 1).
- Wardrobe upload endpoint + storage handling (Developer 1).
- Segmentation Service integration: SegFormer clothes API wrapper returning per-garment crops (Developer 3).
- FashionCLIP embedding + auto-tag extraction integration: image -> vector + category/occasion tags (Developer 3).
- Wire orchestration: upload -> segment -> embed -> store vector + metadata (Developer 1 + Developer 3).
- Wardrobe upload screen (multi-select, progress indicator per item) (Developer 2).
- Wardrobe grid screen with auto-tag filter chips (Developer 2).
- Integration test: end-to-end upload-to-embedding pipeline (Developer 1).

### Phase 2 — Conversational Recommendation
Maps to Flow B (occasion recommendation) and Flow C (item-anchored matching), plus chat wireframes. This is the heaviest phase for Developer 3, so Developer 1 and Developer 2 provide extra testing/integration support.
- VLM Service integration: prompt -> enhanced search query + intent classification (full outfit vs. item-anchored) (Developer 3).
- Vector similarity search endpoint against user's wardrobe collection (Developer 1).
- Category-aware outfit selector logic on top of FashionCLIP (one top/bottom or dress, optional shoes/accessory, no duplicate slots) (Developer 3).
- Item-anchored matching logic: constrain retrieval to complementary category (Developer 3).
- Chat backend endpoint chaining VLM -> vector search -> selector -> outfit response (Developer 1 + Developer 3).
- React chat UI with rich outfit-card rendering (title + item thumbnails) (Developer 2).
- Item-anchored matching UI (upload/select item within chat) (Developer 2).
- Rate-limit/latency resilience: retries, async polling for VLM and search calls (Developer 1).
- End-to-end tests: full-outfit case, item-anchored case, no-match case (Developer 1 + Developer 3).

### Phase 3 — Visualization
Maps to Flow D (visualization) and the avatar/try-on wireframes. Weight shifts to Developer 2 here.
- CatVTON Service integration: outfit images + avatar -> generated image (Developer 2).
- Avatar upload/storage and "last used avatar" persistence logic (Developer 1).
- Visualization endpoint chaining outfit selection + avatar + CatVTON call (Developer 1 + Developer 2).
- Avatar upload/selection modal (first-time upload, reuse saved avatar, swap option) (Developer 2).
- Try-on result screen (generated image display, save action) (Developer 2).
- Fallback handling: if CatVTON hosted Space fails/rate-limits, surface clear error state rather than silent failure (Developer 2, with Developer 1 support on backend error propagation).

### Phase 4 — Integration, QA & Launch Readiness (all three developers)
- Full end-to-end QA across all four flows using real (non-mocked) AI services.
- Performance/latency tuning across all three external model integrations.
- Verify category-selector correctness against test wardrobes (no duplicate slots, correct dress-vs-separates logic) — direct mitigation of the SWOT-identified weakness around segmentation/try-on consistency on amateur photos.
- Verify rate-limit resilience under concurrent simulated use.
- Final MVP build and release notes.

## 6. Risk Mitigations Carried Forward from SWOT

- **Free-tier rate limits (Weakness)**: embeddings computed once at upload time, not per query; async/retry wrapper on all external calls, owned by Developer 1 across Phases 0-3.
- **Segmentation/try-on inconsistency on amateur photos (Weakness)**: Phase 4 explicit QA pass with varied real-world test photos; CatVTON chosen partly for its stronger structural accuracy on imperfect inputs.[^6]
- **Cold-start value (Weakness)**: Phase 1 wardrobe upload UX (Developer 2) prioritizes low-friction batch upload to get users past the empty-closet state quickly.
- **Underserved closet-first niche (Opportunity)**: scope intentionally excludes shopping/commerce features per the PRD non-goals, keeping all three developers' effort focused on the closet-first differentiation.

---

## References

1. [CatVTON: Concatenation Is All You Need for Virtual Try-On ...](https://arxiv.org/abs/2407.15886) - by Z Chong · 2024 · Cited by 126 — We propose CatVTON, a simple and efficient virtual try-on diffusi...

2. [CatVTON: Concatenation Is All You Need for Virtual Try-On ...](https://huggingface.co/papers/2407.15886) - CatVTON is an efficient virtual try-on diffusion model that eliminates the need for ReferenceNet and...

3. [OOTDiffusion: Outfitting Fusion based Latent Diffusion for ...](https://arxiv.org/abs/2403.01779) - by Y Xu · 2024 · Cited by 245 — We present OOTDiffusion, a novel network architecture for realistic ...

4. [OOTDiffusion: Outfitting Fusion based Latent Diffusion for ...](https://huggingface.co/papers/2403.01779) - OOTDiffusion uses latent diffusion models and a novel outfitting UNet to generate high-fidelity and ...

5. [[ICLR 2025] CatVTON is a simple and efficient virtual try-on ...](https://github.com/Zheng-Chong/CatVTON) - CatVTON is a simple and efficient virtual try-on diffusion model … supports both image and video try...

6. [Comparing the Top 4 Open Source Virtual Try On (VITON) ...](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models) - CatVTON was more accurate in capturing the overall structure and shapes, while IDM-VTON did a much b...

7. [levihsu/OOTDiffusion: [AAAI 2025] Official implementation ...](https://github.com/levihsu/OOTDiffusion) - This repository is the official implementation of OOTDiffusion. Try out OOTDiffusion (Thanks to Zero...

8. [8 Best Free AI Virtual Try-On Tools in 2026 (Honestly ...](https://www.wearview.co/blog/best-free-ai-virtual-try-on-tools) - IDM-VTON: Best open-source try-on if you want control. Free Hugging Face demo with auto-masking, cod...

9. [CatVTON - a Hugging Face Space by zhengchong](https://huggingface.co/spaces/zhengchong/CatVTON) - CatVTON: Concatenation Is All You Need for Virtual Try-On with Diffusion Models · This demo and our ...

10. [OOTDiffusion - a Hugging Face Space by levihsu](https://huggingface.co/spaces/levihsu/OOTDiffusion) - This app creates detailed images based on simple text prompts. Users just need to describe what they...

11. [mattmdjaga/segformer_b2_clothes](https://huggingface.co/mattmdjaga/segformer_b2_clothes) - SegFormer model fine-tuned on ATR dataset for clothes segmentation but can also be used for human se...

12. [sayeed99/segformer_b3_clothes](https://huggingface.co/sayeed99/segformer_b3_clothes) - SegFormer model fine-tuned on ATR dataset for clothes segmentation but can also be used for human se...

13. [EMaghakyan/fashion-clip](https://huggingface.co/EMaghakyan/fashion-clip) - FashionCLIP is a CLIP-based model developed to produce general product representations for fashion c...

14. [patrickjohncyh/fashion-clip: FashionCLIP is a ...](https://github.com/patrickjohncyh/fashion-clip) - FashionCLIP is a CLIP-like model fine-tuned for the fashion domain. We are now on Hugging Face! The ...

15. [SmolVLM - small yet mighty Vision Language Model](https://huggingface.co/blog/smolvlm) - This blog post introduces SmolVLM, a 2B VLM, SOTA for its memory footprint. SmolVLM is small, fast, ...

16. [Qwen2-VL is here! Qwen2-VL-2B and Qwen2-VL-7B are ...](https://www.reddit.com/r/LocalLLaMA/comments/1f46bmh/qwen2vl_is_here_qwen2vl2b_and_qwen2vl7b_are_now/) - Qwen2-VL-2B and Qwen2-VL-7B are now open-source under the Apache 2.0 license, and the API for the po...

17. [API-First Development: Designing Before Coding](https://api7.ai/learning-center/api-101/api-first-development) - Parallel Development: Enables frontend and backend teams to work concurrently against mocked APIs, s...

18. [API contracts and everything I wish I knew: a frontend ...](https://evilmartians.com/chronicles/api-contracts-and-everything-i-wish-i-knew-a-frontend-survival-guide) - Frontend, backend, QA, and design all contribute to updating the contract. Then teams develop in par...

19. [API Contract-First Development – Best Practices, Tools, ...](https://www.reddit.com/r/softwaredevelopment/comments/1nqivf5/api_contractfirst_development_best_practices/) - Hi all, In my team, we have multiple developers working across different APIs (Spring Boot) and UI a...

20. [The beauty of contact-first API design](https://launchdarkly.com/docs/tutorials/the-beauty-of-contract-first-api-design) - The backend dev starts by adding the new endpoints to the existing OpenAPI contract and sends it to ...

