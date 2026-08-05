"""Developer testing endpoint for SegFormer segmentation & Marqo-FashionSigLIP embedding visualization."""

from __future__ import annotations

import base64
import math
from typing import List

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from app.ai.segmentation import RealSegmentationService

router = APIRouter(tags=["test-ai"])
_seg_service = RealSegmentationService()


def _cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    """Calculate cosine similarity between two 768-dim embedding vectors."""
    if not vec1 or not vec2 or len(vec1) != len(vec2):
        return 0.0
    dot = sum(a * b for a, b in zip(vec1, vec2))
    norm1 = math.sqrt(sum(a * a for a in vec1))
    norm2 = math.sqrt(sum(b * b for b in vec2))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot / (norm1 * norm2)


@router.post("/api/test-ai/process")
async def process_test_images(
    files: List[UploadFile] = File(...),
    bypass_segformer: bool = Form(False),
):
    """Process uploaded images with real SegFormer + Marqo-FashionSigLIP models."""
    results_by_file = []

    for file in files:
        contents = await file.read()
        if not contents:
            continue

        raw_results = _seg_service.segment_and_embed(contents, bypass_segformer=bypass_segformer)
        processed_crops = []

        for item in raw_results:
            crop_b64 = base64.b64encode(item["crop"]).decode("utf-8")
            processed_crops.append(
                {
                    "crop_data_url": f"data:image/jpeg;base64,{crop_b64}",
                    "embedding": item["embedding"],
                    "embedding_preview": [round(v, 4) for v in item["embedding"][:8]],
                    "tags": item["tags"],
                }
            )

        results_by_file.append(
            {
                "filename": file.filename,
                "crops": processed_crops,
            }
        )

    # Compute similarity if crops exist across items or two files uploaded
    all_crops = []
    for f in results_by_file:
        for c in f["crops"]:
            all_crops.append(c)

    similarities = []
    if len(all_crops) >= 2:
        for i in range(len(all_crops)):
            for j in range(i + 1, len(all_crops)):
                sim = _cosine_similarity(all_crops[i]["embedding"], all_crops[j]["embedding"])
                cat1 = all_crops[i]["tags"]["category"]
                color1 = all_crops[i]["tags"]["color"]
                cat2 = all_crops[j]["tags"]["category"]
                color2 = all_crops[j]["tags"]["color"]
                similarities.append(
                    {
                        "crop1_data_url": all_crops[i]["crop_data_url"],
                        "crop1_label": f"{color1} {cat1}".strip(),
                        "crop2_data_url": all_crops[j]["crop_data_url"],
                        "crop2_label": f"{color2} {cat2}".strip(),
                        "similarity_score": round(sim, 4),
                        "similarity_percentage": f"{max(0.0, round(sim * 100, 1))}%" if sim > 0 else "0.0%",
                    }
                )

    return JSONResponse(
        {
            "files": results_by_file,
            "similarities": similarities,
        }
    )


@router.get("/test-ai", response_class=HTMLResponse)
def get_test_ai_page():
    """Return manual AI model test page."""
    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Try-it-on: AI Model Testing Studio</title>
    <style>
        * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        body { background: #0f172a; color: #f8fafc; margin: 0; padding: 24px; }
        h1 { color: #38bdf8; margin-top: 0; }
        .subtitle { color: #94a3b8; font-size: 14px; margin-bottom: 24px; }
        .card { background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 20px; margin-bottom: 24px; }
        label { display: block; margin-bottom: 8px; font-weight: 600; }
        input[type="file"] { background: #0f172a; border: 1px solid #475569; padding: 10px; border-radius: 6px; color: #fff; width: 100%; }
        .mode-selector { margin: 16px 0; background: #0f172a; border: 1px solid #334155; padding: 12px 16px; border-radius: 6px; }
        .mode-option { display: flex; align-items: center; margin-bottom: 8px; cursor: pointer; }
        .mode-option:last-child { margin-bottom: 0; }
        .mode-option input { margin-right: 10px; accent-color: #38bdf8; transform: scale(1.2); }
        .mode-title { font-weight: 600; color: #f8fafc; }
        .mode-desc { font-size: 12px; color: #94a3b8; margin-left: 28px; }
        button { background: #0284c7; color: white; border: none; padding: 12px 24px; border-radius: 6px; font-weight: 600; cursor: pointer; margin-top: 12px; }
        button:hover { background: #0369a1; }
        button:disabled { background: #475569; cursor: not-allowed; }
        .loading { display: none; margin-top: 12px; color: #38bdf8; font-weight: 600; }
        .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; margin-top: 16px; }
        .crop-card { background: #0f172a; border: 1px solid #334155; border-radius: 6px; padding: 12px; text-align: center; }
        .crop-card img { max-width: 100%; height: 180px; object-fit: contain; border-radius: 4px; background: #1e293b; }
        .badge { display: inline-block; background: #0369a1; color: #e0f2fe; padding: 4px 8px; border-radius: 4px; font-size: 12px; font-weight: 600; margin: 2px; }
        .tag-sec { margin-top: 8px; text-align: left; font-size: 13px; color: #cbd5e1; }
        .emb-box { background: #0284c715; border: 1px solid #0284c740; padding: 8px; border-radius: 4px; font-family: monospace; font-size: 11px; word-break: break-all; margin-top: 8px; text-align: left; }
        table { width: 100%; border-collapse: collapse; margin-top: 12px; }
        th, td { border: 1px solid #334155; padding: 12px; text-align: center; font-size: 14px; vertical-align: middle; }
        th { background: #0f172a; color: #38bdf8; }
        .table-thumb { height: 75px; width: 75px; object-fit: contain; border-radius: 6px; background: #0f172a; border: 1px solid #475569; display: block; margin: 0 auto 6px auto; }
    </style>
</head>
<body>

    <h1>👔 Try-it-on: AI Model Testing Studio</h1>
    <div class="subtitle">Real-time manual verification for SegFormer clothes segmentation & Marqo-FashionSigLIP embedding similarity</div>

    <div class="card">
        <h3>1. Upload Wardrobe Photo(s)</h3>
        <p style="font-size:13px; color:#94a3b8;">Select one or multiple clothing images to test segmentation crops and Marqo-FashionSigLIP matching scores.</p>
        
        <input type="file" id="imageInput" multiple accept="image/jpeg,image/png">

        <div class="mode-selector">
            <label style="color:#38bdf8; margin-bottom:10px;">Execution Mode:</label>

            <label class="mode-option">
                <input type="radio" name="segMode" value="false" checked>
                <div>
                    <div class="mode-title">Auto-Segment Garments (SegFormer)</div>
                    <div class="mode-desc">Runs SegFormer to automatically detect and crop isolated clothing items from flat-lays or outfit photos.</div>
                </div>
            </label>

            <label class="mode-option">
                <input type="radio" name="segMode" value="true">
                <div>
                    <div class="mode-title">Direct Single-Item Mode (Bypass SegFormer)</div>
                    <div class="mode-desc">Treats each uploaded photo directly as a single item crop, skipping SegFormer masking to test raw Marqo-FashionSigLIP embeddings.</div>
                </div>
            </label>
        </div>

        <button id="uploadBtn" onclick="processImages()">Process with SegFormer & Marqo-FashionSigLIP</button>
        <div id="loading" class="loading">⏳ Processing via Marqo-FashionSigLIP & SegFormer models...</div>
    </div>

    <div id="resultsSection" style="display:none;">
        <div class="card">
            <h3>2. Detected Garment Crops & Auto-Tags</h3>
            <div id="cropsContainer"></div>
        </div>

        <div class="card" id="similarityCard" style="display:none;">
            <h3>3. Marqo-FashionSigLIP Vector Matching Scores</h3>
            <p style="font-size:13px; color:#94a3b8;">Cosine similarity comparing detected garment embeddings in real-time:</p>
            <table id="similarityTable">
                <thead>
                    <tr>
                        <th>Garment Crop A</th>
                        <th>Garment Crop B</th>
                        <th>Cosine Similarity</th>
                        <th>Match Percentage</th>
                    </tr>
                </thead>
                <tbody></tbody>
            </table>
        </div>
    </div>

    <script>
        async function processImages() {
            const input = document.getElementById('imageInput');
            if (!input.files || input.files.length === 0) {
                alert('Please select at least one image file.');
                return;
            }

            const bypassSegformer = document.querySelector('input[name="segMode"]:checked').value;

            const uploadBtn = document.getElementById('uploadBtn');
            const loading = document.getElementById('loading');
            uploadBtn.disabled = true;
            loading.style.display = 'block';

            const formData = new FormData();
            for (let i = 0; i < input.files.length; i++) {
                formData.append('files', input.files[i]);
            }
            formData.append('bypass_segformer', bypassSegformer);

            try {
                const res = await fetch('/api/test-ai/process', {
                    method: 'POST',
                    body: formData
                });
                const data = await res.json();
                renderResults(data);
            } catch (err) {
                alert('Error processing images: ' + err.message);
            } finally {
                uploadBtn.disabled = false;
                loading.style.display = 'none';
            }
        }

        function renderResults(data) {
            const resultsSection = document.getElementById('resultsSection');
            const cropsContainer = document.getElementById('cropsContainer');
            const similarityCard = document.getElementById('similarityCard');
            const similarityTableBody = document.querySelector('#similarityTable tbody');

            cropsContainer.innerHTML = '';
            similarityTableBody.innerHTML = '';
            resultsSection.style.display = 'block';

            data.files.forEach(fileObj => {
                const fileHeader = document.createElement('h4');
                fileHeader.style.color = '#38bdf8';
                fileHeader.style.marginTop = '16px';
                fileHeader.textContent = `File: ${fileObj.filename} (${fileObj.crops.length} crop(s) detected)`;
                cropsContainer.appendChild(fileHeader);

                const grid = document.createElement('div');
                grid.className = 'grid';

                fileObj.crops.forEach(crop => {
                    const card = document.createElement('div');
                    card.className = 'crop-card';

                    const img = document.createElement('img');
                    img.src = crop.crop_data_url;

                    const tagSec = document.createElement('div');
                    tagSec.className = 'tag-sec';
                    tagSec.innerHTML = `
                        <strong>Category:</strong> <span class="badge">${crop.tags.category}</span><br>
                        <strong>Color:</strong> ${crop.tags.color}<br>
                        <strong>Occasion Tags:</strong> ${crop.tags.occasion_tags.map(t => `<span class="badge" style="background:#334155">${t}</span>`).join(' ')}
                    `;

                    const embBox = document.createElement('div');
                    embBox.className = 'emb-box';
                    embBox.innerHTML = `<strong>Marqo-FashionSigLIP Embedding (768-dim):</strong><br>[${crop.embedding_preview.join(', ')}, ...]`;

                    card.appendChild(img);
                    card.appendChild(tagSec);
                    card.appendChild(embBox);
                    grid.appendChild(card);
                });

                cropsContainer.appendChild(grid);
            });

            if (data.similarities && data.similarities.length > 0) {
                similarityCard.style.display = 'block';
                data.similarities.forEach(sim => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td>
                            <img src="${sim.crop1_data_url}" class="table-thumb" alt="${sim.crop1_label}">
                            <span class="badge">${sim.crop1_label}</span>
                        </td>
                        <td>
                            <img src="${sim.crop2_data_url}" class="table-thumb" alt="${sim.crop2_label}">
                            <span class="badge">${sim.crop2_label}</span>
                        </td>
                        <td><code>${sim.similarity_score}</code></td>
                        <td><strong style="color:#38bdf8; font-size:16px;">${sim.similarity_percentage}</strong></td>
                    `;
                    similarityTableBody.appendChild(tr);
                });
            } else {
                similarityCard.style.display = 'none';
            }
        }
    </script>
</body>
</html>
"""
    return HTMLResponse(content=html_content)
