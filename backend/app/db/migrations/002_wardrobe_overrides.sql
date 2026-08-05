-- Migration 002: Wardrobe item manual-override fields
-- Adds user-editable metadata fields so users can override auto-generated
-- tags (category/occasion_tags/color) when the segmentation model gets it
-- wrong, and add descriptive metadata the auto-tagging pipeline does not
-- infer (name, material, season). All columns are nullable: auto-tagging
-- never populates them, they are set only via PATCH /wardrobe/items/{id}.
--
-- Run once: psql $DATABASE_URL -f 002_wardrobe_overrides.sql

ALTER TABLE wardrobe_items
    ADD COLUMN IF NOT EXISTS name     VARCHAR(120),
    ADD COLUMN IF NOT EXISTS material VARCHAR(60),
    ADD COLUMN IF NOT EXISTS season   VARCHAR(30);
