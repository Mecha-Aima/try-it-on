# Product Requirements Document: AI Virtual Wardrobe & Outfit Recommendation Assistant

## 1. Overview

A mobile-first web application that lets users digitize their entire wardrobe as images, automatically tags and embeds each item, and provides a conversational AI stylist that recommends occasion-based outfits from the user's own closet. Users can also visualize themselves wearing the recommended outfit through AI-generated try-on imagery. The system relies entirely on open-source Hugging Face models accessed via hosted inference — no paid model APIs and no self-hosted/local model deployment.

## 2. Problem It Solves

Users struggle to decide what to wear from wardrobes they already own, especially for specific occasions (work, formal events, parties). Manual wardrobe apps require tedious tagging and offer weak, rule-based recommendations. This product removes manual cataloging by auto-tagging clothes at upload time and replaces static filters with natural-language, occasion-aware outfit generation, closing the loop with a photorealistic preview of the outfit on the user.

## 3. Goals

- Let users catalog their wardrobe by simply uploading photos, with zero manual tagging.
- Allow natural-language requests (e.g., "help me dress for work") to return a complete, coherent outfit from the user's own items.
- Support single-item-anchored matching (user has one item, wants a complementary piece).
- Let users visualize the recommended outfit on themselves or a saved avatar.
- Operate entirely on free/open-source Hugging Face models to keep inference cost at zero.

## 4. Non-Goals (Out of Scope)

- No e-commerce/shopping integration or affiliate purchase links.
- No social sharing, community feed, or outfit-of-the-day social features.
- No manual tagging UI — tagging must be fully automatic.
- No local/self-hosted model deployment — inference only via hosted APIs.
- No support for recommending items the user does not already own.
- No advanced wardrobe analytics (cost-per-wear, sustainability scoring) in this version.

## 5. User Personas

- **The Busy Professional**: owns a large wardrobe, struggles to decide what to wear for work vs. events, wants quick chat-based answers.
- **The Fashion Experimenter**: enjoys mixing and matching but wants faster discovery of combinations already sitting in their closet.
- **The Visual Decider**: wants to see the outfit on themselves before committing, especially for less-familiar or newly acquired items.

## 6. Functional Requirements

### 6.1 Authentication & Accounts
- Full-fledged auth: signup, login, session/token management.
- User data (wardrobe, chat history, avatar) is scoped per authenticated user.

### 6.2 Wardrobe Ingestion
- Users upload images of clothing items (single item or multi-item photos).
- System must automatically segment multi-item images into individual garments before further processing.
- Each garment image is embedded into a vector representation using a fashion-domain CLIP-like model.
- Each garment is automatically tagged with category (top/bottom/shoes/accessory/full-body item) and occasion/style attributes (formal, casual, work, party, etc.) as a byproduct of the embedding model — no manual tag entry.
- Embeddings and metadata are persisted in a vector database; item records and relations are persisted in a relational database.

### 6.3 Avatar / User Photo Management
- Users upload a personal photo (or avatar) used for visualization.
- The most recently used avatar is saved and reused by default in future visualizations.
- Users can replace the saved avatar or upload a new one at any time from the visualization step.

### 6.4 Conversational Outfit Recommendation
- User enters a free-text prompt describing an occasion or need (e.g., "help me wear something to work," "help me decide my party dress").
- A vision-language model interprets the prompt and produces an enhanced query suited for semantic vector search against the fashion embedding space.
- The enhanced query is used to retrieve the most semantically relevant candidate items from the user's own wardrobe vectors.
- A selection step (using the same fashion embedding model) filters the retrieved batch to produce a coherent outfit: it must not return two conflicting items of the same slot (e.g., two tops), must decide between a full dress or a separate top+bottom combination, and may add complementary accessories/shoes where relevant.
- The final recommended outfit is presented with a descriptive title and the images of each selected item.

### 6.5 Item-Anchored Matching
- User may upload or select an item they already intend to wear (e.g., a new skirt) and request a complementary piece.
- System embeds the anchor item and restricts retrieval/selection to the complementary category only (e.g., tops), returning matches from the wardrobe rather than a full independent outfit.

### 6.6 Visualization (Virtual Try-On)
- From the outfit recommendation result screen, the user can trigger a "Visualize" action.
- If no avatar exists, the user is prompted to upload one; otherwise the saved avatar is used automatically, with an option to swap it.
- The system sends the avatar and the selected outfit's item images to a virtual try-on generation model and returns a composited image of the user wearing the outfit.

## 7. Technical Requirements

### 7.1 Tech Stack
- **Frontend**: React, mobile-first responsive design.
- **Backend**: FastAPI (Python).
- **Relational database**: NeonDB (Postgres-based) for users, wardrobe metadata, chat history, avatar references.
- **Vector database**: ChromaDB or Pinecone for storing and querying garment embeddings.
- **Model APIs**: Hugging Face-hosted inference only (no local hosting, no paid APIs).

### 7.2 Model Requirements
Each of the four required model capabilities must be an already fine-tuned model sourced from Hugging Face, selected for the best size/speed/accuracy tradeoff, and consumed via hosted inference to avoid local hosting and to minimize rate-limiting exposure:

- **Segmentation model**: separates multi-item wardrobe photos into individual garment regions (e.g., SegFormer fine-tuned for clothes parsing).
- **CLIP-based fashion embedding model**: encodes garment images and text queries into a shared vector space fine-tuned specifically on fashion data, and doubles as the outfit selector/filter for category coherence (e.g., FashionCLIP).
- **Vision-language model (VLM)**: interprets user chat prompts and produces enhanced search queries for the embedding/retrieval step.
- **Image generation / virtual try-on model**: composites the selected outfit onto the user's avatar image, sourced as an already fine-tuned inference-only model.

### 7.3 Constraints
- No paid model APIs of any kind.
- No local/self-hosted model inference; all model calls go through hosted third-party (Hugging Face) endpoints.
- Architecture must tolerate rate limits and latency inherent to free hosted inference (e.g., embeddings computed once at upload time rather than recomputed per query; asynchronous handling for segmentation/embedding/generation calls).

## 8. User Flows (Summary)

1. **Onboarding**: sign up → upload wardrobe photos → automatic segmentation, embedding, and tagging.
2. **Recommendation**: enter chat prompt → VLM enhances prompt → vector search over wardrobe → category-aware selection → outfit card returned.
3. **Item-anchored matching**: upload/select an owned item → system returns only the complementary category matches.
4. **Visualization**: tap Visualize → confirm/upload avatar → generated try-on image returned.

## 9. Success Metrics

- Percentage of uploaded wardrobe images successfully segmented, embedded, and auto-tagged without manual correction.
- Relevance of returned outfits to the stated occasion prompt (qualitative review / user feedback).
- Correctness of category-coherent selection (no duplicate slot items, correct dress-vs-separates logic).
- End-to-end latency of the recommendation and visualization flows within acceptable bounds given free hosted-inference constraints.
- Successful generation rate of the virtual try-on step (proportion of visualization requests that return a usable image).

## 10. Risks & Open Questions

- Free/hosted inference rate limits may bottleneck the chat and visualization experience under concurrent use.
- Segmentation and try-on quality depend heavily on the quality of user-submitted wardrobe and avatar photos (lighting, pose, background).
- The category-aware selector logic (e.g., dress vs. top+bottom, avoiding duplicate slots) requires careful prompt/logic design on top of the CLIP model since this behavior is a business rule layered on similarity search rather than a native model capability.
- Avatar reuse and replacement logic needs clear UX to avoid user confusion about which avatar is "active."