# AI-Assisted Surface Water Mapping & Flood/Hydrological Monitoring using NDWI

**Case Study:** Vijayawada & the Krishna River Basin (Prakasam Barrage Corridor), Andhra Pradesh, India  
**Satellite Imagery:** Copernicus Sentinel-2B Level-2A BOA (`S2B_44QMD_20260208_0_L2A`, `08 Feb 2026`, `0.001426%` cloud cover)  
**Coordinate Reference System:** `WGS 84 / UTM Zone 44N` (`EPSG:32644`)  
**Study Area Extent:** `298.9525 km²` (`1,553 × 1,925` pixels at `10 m × 10 m`)

---

## Overview

This repository contains an end-to-end geospatial pipeline, QGIS project, high-resolution cartographic outputs, and a comprehensive technical report ([`Surface_Water_Mapping_NDWI_Report.pdf`](Surface_Water_Mapping_NDWI_Report.pdf)) for **AI-Assisted Surface Water Body Extraction using NDWI and Unsupervised Machine Learning**.

Instead of relying on static manual thresholds (`NDWI > 0`), the workflow applies unsupervised statistical optimization (**Otsu between-class variance maximization** and **1D 2-class K-Means clustering**) combined with spatial morphological noise filtering (`3×3` majority opening + 8-connected `500 m²` sieve filter) to separate open river/reservoir/canal water from urban shadows and exposed dry sandbars.

![Final Surface Water Bodies Map](p1_assets/figures/fig4_final_water_bodies_map.png)

---

## Key Results & Validation Benchmark

| Pipeline Stage | Adaptive Threshold | Extracted Polygons | Area (km²) | Overall Accuracy | Precision | Recall | IoU (%) | F1-Score (%) | Cohen's Kappa |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Fixed Threshold (`NDWI > 0.0000`) | `0.0000` | — | `22.3971` | `98.29%` | `85.13%` | `91.40%` | `78.82%` | `88.15%` | `0.8723` |
| AI Otsu Raw (`NDWI > T_Otsu`) | `-0.0050` | `1,150` | `22.4748` | `98.27%` | `84.91%` | `91.47%` | `78.68%` | `88.07%` | `0.8714` |
| **AI Otsu + Morph. Sieve (Refined)** | **`-0.0050`** | **`307`** | **`22.1585`** | **`98.38%`** | **`86.13%`** | **`91.49%`** | **`79.74%`** | **`88.73%`** | **`0.8786`** |

- **Noise Reduction:** Removed `843` isolated urban shadow and rooftop noise fragments (`-73.3%` polygon clutter).
- **Hydrological Breakdown (`307` valid vector polygons in `EPSG:32644`):**
  - **Main River / Reservoir (`>= 1.0 km²`):** `2` polygons (`18.8934 km²` / `85.26%` of water)
  - **Canals & Channels (`0.05 – 1.0 km²`):** `12` polygons (`1.5809 km²` / `7.13%`)
  - **Minor Ponds & Patches (`< 0.05 km²`):** `293` polygons (`1.6842 km²` / `7.60%`)
  - **Total Surface Water:** **`22.1585 km²`** (`2,215.85 ha`, `7.41%` of Vijayawada AOI)

![NDWI Bimodal Histogram and Threshold Optimization](p1_assets/figures/fig5_ndwi_histogram_ai_threshold.png)

---

## Repository Structure

```text
.
├── Surface_Water_Mapping_NDWI_Report.pdf # Complete technical report (PDF)
├── isa_2026.qgz                        # QGIS 3.44.7 project with 7 relative layers & 4 print layouts
├── krishna_vijayawada.qml              # QML administrative style template
├── requirements.txt                    # Python dependencies for charting & reporting
└── p1_assets/
    ├── data/
    │   ├── aoi_vijayawada.gpkg         # Clipped Vijayawada AOI boundary (EPSG:32644)
    │   ├── scene_metadata.json         # Sentinel-2B L2A STAC scene & solar metadata
    │   ├── s2_b02_blue.tif             # 10m clipped Blue band
    │   ├── s2_b03_green.tif            # 10m clipped Green band
    │   ├── s2_b04_red.tif              # 10m clipped Red band
    │   ├── s2_b08_nir.tif              # 10m clipped NIR band
    │   ├── s2_scl.tif                  # Sen2Cor Scene Classification Layer (SCL=6 water ref.)
    │   ├── s2_rgb_truecolor.tif        # True-color composite GeoTIFF
    │   ├── ndwi_vijayawada.tif         # Continuous Float32 NDWI raster
    │   ├── water_mask_fixed.tif        # Fixed threshold mask (NDWI > 0)
    │   ├── water_mask_ai_raw.tif       # Raw unsupervised Otsu mask (NDWI > -0.0050)
    │   ├── water_mask_refined.tif      # Morphologically filtered mask (>= 500 m² MMU)
    │   ├── water_bodies_vijayawada.gpkg# Final 307 categorized water polygons
    │   └── analysis_metrics.json       # Full histogram, category, and accuracy metrics
    ├── figures/
    │   ├── fig1_study_area_aoi.png
    │   ├── fig2_ndwi_continuous.png
    │   ├── fig3_water_extraction_comparison.png
    │   ├── fig4_final_water_bodies_map.png
    │   ├── fig5_ndwi_histogram_ai_threshold.png
    │   ├── fig6_water_area_breakdown.png
    │   └── fig7_workflow_diagram.png
    └── scripts/
        ├── test_stac.py                # STAC API scene discovery
        ├── fetch_s2_vijayawada.py      # Download & clip Sentinel-2 L2A bands via GDAL
        ├── run_ndwi_pipeline.py        # NDWI, Otsu/K-Means, sieve filtering, vectorization & metrics
        ├── build_qgis_and_maps.py      # Headless PyQGIS styling, layouts & 300 DPI map export
        ├── generate_charts.py          # Diagnostic histogram, area breakdown & workflow diagrams
        └── build_report.py             # Anonymized technical report builder
```

---

## Reproducing the Workflow

1. **QGIS / GDAL Environment (`QGIS 3.44.7+`):**
   ```bash
   python-qgis.bat p1_assets/scripts/fetch_s2_vijayawada.py
   python-qgis.bat p1_assets/scripts/run_ndwi_pipeline.py
   python-qgis.bat p1_assets/scripts/build_qgis_and_maps.py
   ```
2. **Charts & Technical Report (`Python 3.10+`):**
   ```bash
   pip install -r requirements.txt
   python p1_assets/scripts/generate_charts.py
   python p1_assets/scripts/build_report.py --out-docx Surface_Water_Mapping_NDWI_Report_tmp.docx
   ```
3. **Open in QGIS:** Open `isa_2026.qgz` directly in QGIS Desktop to inspect all 7 layers and 4 preconfigured Print Layouts (`Project -> Layouts`).
