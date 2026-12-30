# Try-it-on: AI Virtual Wardrobe & Outfit Recommendation Assistant

> **A mobile-first web app that digitizes your closet, provides conversational occasion-based outfit recommendations, and photorealistically previews outfits on your personal avatar—powered entirely by open-source AI models.**

---

## Overview

Many people own extensive wardrobes but struggle with daily decision fatigue. Existing closet apps focus on manual organization or e-commerce shopping. **Try-it-on** takes a **closet-first** approach:

1. **Digitize Once**: Upload photos of your clothing (single or multi-item). Automatic segmentation and vector tagging eliminate manual friction.
2. **Chat-Driven Stylist**: Ask an AI assistant to style you for specific occasions (e.g., *"help me dress for a work conference"* or *"find a top to match this skirt"*).
3. **Photorealistic Virtual Try-On**: See how the recommended outfit actually looks on your uploaded photo/avatar before getting dressed.

---

## Key Features

- **Automatic Wardrobe Tagging & Segmentation**: Multi-item photos are automatically split into individual garment crops, embedded with fashion-specific vectors, and tagged by category, style, and occasion.
- **Conversational Stylist (Occasion & Anchor Matching)**: Natural language prompt enhancement retrieves, mixes, and matches complementary items (tops, bottoms, dresses, shoes, accessories) from your own closet.
- **Virtual Try-On (CatVTON Integration)**: Instant garment-on-person compositing using CatVTON without requiring pose estimation or manual human parsing preprocessing.
- **Mobile-First Experience**: Responsive React application designed for fast, seamless phone-based closet management and chat styling.
- **Zero Paid API Dependencies**: Built ground-up on open-source Hugging Face hosted inference endpoints.

---

## Open-Source Model Stack

All AI features leverage fine-tuned open-source models via hosted Hugging Face Inference Endpoints / Spaces:

| Capability | Model | Details & Purpose |
|---|---|---|
| **Garment Segmentation** | `mattmdjaga/segformer_b2_clothes` / `sayeed99/segformer_b3_clothes` | SegFormer fine-tuned on ATR dataset to segment multi-garment photos into individual item crops. |
| **Fashion Embeddings & Auto-Tagging** | `patrickjohncyh/fashion-clip` | Purpose-built FashionCLIP 2.0 (ViT-B/32) fine-tuned on 800K Farfetch pairs for semantic fashion retrieval and metadata tagging. |
| **VLM (Prompt Enhancement)** | `SmolVLM-Instruct` (2B) / `Qwen2-VL` (2B/7B) | Interprets natural language chat queries and rewrites them into fashion-domain search prompts and category constraints. |
| **Virtual Try-On** | `zhengchong/CatVTON` | Lightweight (899M parameters) single-UNet diffusion model for realistic garment-on-person compositing with high structural fidelity. |

*Note: **CatVTON** replaces IDM-VTON due to lower latency (~11s on A100 vs ~17s), lower parameter overhead, and no requirement for separate pose estimation preprocessing.*

---

## System Architecture

```text
React Frontend (Mobile-First UI)
   │
   │ REST API (OpenAPI Contract)
   ▼
FastAPI Backend (Orchestration Layer)
   ├── Auth Module (Session / Token)
   ├── Relational DB (NeonDB Postgres): Users, Wardrobe Metadata, Chat Logs, Avatars
   ├── Vector DB (ChromaDB / Pinecone): FashionCLIP Garment Embeddings + Filter Tags
   └── Async Resilience & Retry Wrapper (Handles Hugging Face rate limits & caching)
         │
         ├──► Segmentation Endpoint  ──► SegFormer (Multi-garment splitting)
         ├──► Embedding Endpoint     ──► FashionCLIP (Vector encoding & auto-tags)
         ├──► VLM Endpoint           ──► SmolVLM / Qwen2-VL (Intent & prompt rewrite)
         └──► Try-On Endpoint        ──► CatVTON (Garment-on-avatar preview)
```

### Core Data Pipelines
- **Upload Flow**: Image upload ➔ SegFormer crop isolation ➔ FashionCLIP vector encoding & auto-tagging ➔ Save to Vector & Relational DB.
- **Recommendation Flow**: User prompt ➔ VLM prompt enhancement ➔ Vector similarity search ➔ Category-aware outfit selector (ensures valid top/bottom/dress balance) ➔ Recommendation card.
- **Item-Anchored Flow**: Selected anchor item ➔ Category-constrained vector search ➔ Complementary matching items.
- **Visualization Flow**: Outfit garment images + User avatar ➔ CatVTON inference ➔ Generated try-on photo.

---

## 👥 Team Structure & Division of Labor (3 Developers)

The project follows a **Contract-First API Strategy**. An OpenAPI specification and internal AI interface signatures (`segment_and_embed`, `select_outfit`, `enhance_prompt`, `generate_tryon`) are frozen prior to implementation, enabling unblocked parallel development:

| Developer | Responsibility Scope | Core Deliverables |
|---|---|---|
| **Dev 1: Backend & Orchestration** | FastAPI application, NeonDB schema, vector database integration, external AI service orchestration, async retry/resilience wrappers. | Implements OpenAPI contract, builds mock AI stubs, owns vector search & backend pipeline security/resilience. |
| **Dev 2: Frontend & Virtualization** | React mobile-first user interface, bottom-tab navigation, wardrobe upload/grid, chat UI, avatar management, and CatVTON try-on integration. | Builds UI components against OpenAPI schema, owns avatar picker and `generate_tryon` service wrapper. |
| **Dev 3: AI Pipeline & Intelligence** | Segmentation wrapper, FashionCLIP embedding, auto-tagging extraction, category-aware selector rules, and VLM query enhancement logic. | Exposes `segment_and_embed`, `select_outfit`, and `enhance_prompt` internal interfaces. |
---

## Self-hosting CatVTON on Modal

By default the backend calls the public CatVTON Space, which runs on Hugging Face's shared daily GPU quota. `deploy/catvton_modal.py` runs the same mask-based CatVTON pipeline on a Modal L4 GPU instead. It scales to zero, so it bills only while a try-on runs, and `max_containers=1` caps it at one GPU.

1. `pip install modal && modal setup`
2. `modal deploy deploy/catvton_modal.py` (the first build compiles detectron2 and bakes the weights into the image, so it takes a while)
3. In the Modal dashboard, create a proxy auth token so only your backend can call the endpoint.
4. In `backend/.env`, set `CATVTON_MODAL_URL` to the endpoint URL that `modal deploy` prints, and `MODAL_PROXY_KEY` / `MODAL_PROXY_SECRET` to the token.

Leave `CATVTON_MODAL_URL` empty to go back to the public Space. CatVTON's weights are licensed CC BY-NC-SA 4.0, so this is for non-commercial use.

## Documentation

Detailed specifications and architectural decisions are documented in the `docs/` directory:

- 📄 [Project Context Document](file:///Users/aimenmalik/development/Projects/try-it-on/docs/context-doc.md): Problem statement, user research, competitive analysis, SWOT, and detailed user flows.
- 📄 [Developer Specification](file:///Users/aimenmalik/development/Projects/try-it-on/docs/dev-spec.md): CatVTON rationale, model benchmarks, 3-developer contract specification, system architecture, and phased implementation plan.
