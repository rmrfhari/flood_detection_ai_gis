import json
import os
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "p1_assets", "data")
FIG_DIR = os.path.join(BASE_DIR, "p1_assets", "figures")
os.makedirs(FIG_DIR, exist_ok=True)

with open(os.path.join(DATA_DIR, "analysis_metrics.json"), "r", encoding="utf-8") as f:
    M = json.load(f)

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#334155"
plt.rcParams["axes.linewidth"] = 0.8


def make_histogram_chart():
    bins = np.array(M["histogram"]["bin_centers"])
    counts = np.array(M["histogram"]["counts"]) / 1000.0  # thousands of pixels

    t_otsu = M["thresholds"]["otsu"]
    t_km = M["thresholds"]["kmeans_midpoint"]
    c_land = M["thresholds"]["kmeans_land_centroid"]
    c_water = M["thresholds"]["kmeans_water_centroid"]

    fig, ax = plt.subplots(figsize=(9.5, 4.8), dpi=300)
    mask_land = bins <= t_otsu
    mask_water = bins > t_otsu

    ax.bar(bins[mask_land], counts[mask_land], width=0.01, color="#b45309", alpha=0.72, label="Non-Water (Vegetation / Urban / Soil)")
    ax.bar(bins[mask_water], counts[mask_water], width=0.01, color="#0284c7", alpha=0.85, label="Water Pixels (NDWI > T_Otsu)")

    ax.axvline(0.0, color="#475569", linestyle=":", linewidth=1.6, label="Fixed Threshold (0.000)")
    ax.axvline(t_km, color="#7c3aed", linestyle="--", linewidth=1.6, label=f"K-Means Midpoint ({t_km:.4f})")
    ax.axvline(t_otsu, color="#dc2626", linestyle="-", linewidth=2.0, label=f"Otsu Optimal Threshold ({t_otsu:.4f})")

    ax.scatter([c_land, c_water], [4, 4], color=["#78350f", "#0369a1"], s=70, zorder=5)
    ax.annotate(f"Land Centroid\n({c_land:.3f})", xy=(c_land, 4), xytext=(c_land - 0.16, 42),
                arrowprops=dict(arrowstyle="->", color="#78350f", lw=1.2), fontsize=8.5, fontweight="bold", color="#78350f")
    ax.annotate(f"Water Centroid\n(+{c_water:.3f})", xy=(c_water, 4), xytext=(c_water + 0.04, 42),
                arrowprops=dict(arrowstyle="->", color="#0369a1", lw=1.2), fontsize=8.5, fontweight="bold", color="#0369a1")

    ax.set_xlim(-0.82, 0.85)
    ax.set_xlabel("NDWI Value = (B03 - B08) / (B03 + B08)", fontsize=10, fontweight="bold")
    ax.set_ylabel("Pixel Count (Thousands of 10m Pixels)", fontsize=10, fontweight="bold")
    ax.set_title("NDWI Distribution & AI-Assisted Threshold Optimization (Otsu & K-Means)", fontsize=11.5, fontweight="bold", pad=10)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=8.2, framealpha=0.95)
    fig.tight_layout()
    out = os.path.join(FIG_DIR, "fig5_ndwi_histogram_ai_threshold.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print("Saved", out)


def make_breakdown_chart():
    cats = M["categories"]
    labels = ["Main River &\nReservoir (>=1 km2)", "Canals & Channels\n(0.05 - 1.0 km2)", "Minor Ponds &\nPatches (<0.05 km2)"]
    areas = [
        cats["Main River / Reservoir (>=1.0 km2)"]["area_km2"],
        cats["Canals & Channels (0.05-1.0 km2)"]["area_km2"],
        cats["Minor Ponds & Patches (<0.05 km2)"]["area_km2"],
    ]
    counts = [
        cats["Main River / Reservoir (>=1.0 km2)"]["count"],
        cats["Canals & Channels (0.05-1.0 km2)"]["count"],
        cats["Minor Ponds & Patches (<0.05 km2)"]["count"],
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.4), dpi=300)

    # Panel 1: Area by category
    colors = ["#03045e", "#0077b6", "#48cae4"]
    bars = ax1.bar(labels, areas, color=colors, width=0.55, edgecolor="#0f172a", linewidth=0.7)
    for bar, a, c in zip(bars, areas, counts):
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.4,
                 f"{a:.2f} km2\n({c} poly)", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax1.set_ylim(0, max(areas) * 1.22)
    ax1.set_ylabel("Extracted Water Area (km2)", fontsize=9.5, fontweight="bold")
    ax1.set_title("Water Area by Feature Category\n(Total: 22.16 km2 | 307 Polygons)", fontsize=10.5, fontweight="bold")
    ax1.tick_params(axis="x", labelsize=8.3)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    # Panel 2: Method comparison (IoU, F1, Precision vs SCL + Polygon Noise Reduction)
    acc = M["accuracy_vs_scl"]
    methods = ["Fixed\n(NDWI > 0)", "AI Otsu\n(Raw Mask)", "AI Otsu +\nSpatial Filter"]
    iou_vals = [acc["fixed_ndwi_gt_0"]["iou_pct"], acc["ai_otsu_raw"]["iou_pct"], acc["ai_otsu_refined"]["iou_pct"]]
    f1_vals = [acc["fixed_ndwi_gt_0"]["f1_pct"], acc["ai_otsu_raw"]["f1_pct"], acc["ai_otsu_refined"]["f1_pct"]]
    prec_vals = [acc["fixed_ndwi_gt_0"]["precision_pct"], acc["ai_otsu_raw"]["precision_pct"], acc["ai_otsu_refined"]["precision_pct"]]

    x = np.arange(len(methods))
    w = 0.24
    b1 = ax2.bar(x - w, iou_vals, width=w, label="IoU (%)", color="#0284c7")
    b2 = ax2.bar(x, f1_vals, width=w, label="F1-Score (%)", color="#0d9488")
    b3 = ax2.bar(x + w, prec_vals, width=w, label="Precision (%)", color="#6366f1")
    for grp in [b1, b2, b3]:
        for bar in grp:
            ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.4,
                     f"{bar.get_height():.1f}", ha="center", va="bottom", fontsize=7.2)

    ax2.set_ylim(72, 94)
    ax2.set_xticks(x)
    ax2.set_xticklabels(methods, fontsize=8.5)
    ax2.set_ylabel("Score vs. Sen2Cor SCL Water (%)", fontsize=9.5, fontweight="bold")
    ax2.set_title("Validation Metrics & Noise Reduction\n(Raw 1,150 -> Refined 307 Polygons: -73.3%)", fontsize=10.5, fontweight="bold")
    ax2.legend(loc="lower right", fontsize=8, framealpha=0.95)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)

    fig.tight_layout()
    out = os.path.join(FIG_DIR, "fig6_water_area_breakdown.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print("Saved", out)


def make_workflow_diagram():
    fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")

    # Section banners
    ax.add_patch(patches.FancyBboxPatch((2, 49), 96, 5.5, boxstyle="round,pad=0.4", fc="#0d1b2a", ec="#0d1b2a"))
    ax.text(50, 51.75, "Dual Geospatial Processing Architecture: QGIS Desktop & Google Earth Engine (GEE)",
            ha="center", va="center", color="white", fontsize=11.5, fontweight="bold")

    # Left Track: QGIS
    ax.add_patch(patches.FancyBboxPatch((2, 3), 46, 44, boxstyle="round,pad=0.5", fc="#f8fafc", ec="#0284c7", lw=1.4))
    ax.text(25, 44.5, "Track A: QGIS + GDAL/Python Workflow", ha="center", va="center", color="#0369a1", fontsize=10, fontweight="bold")

    q_steps = [
        ("1. Data Acquisition & AOI Clip", "Sentinel-2 L2A (B02, B03, B04, B08) clipped to Vijayawada AOI (EPSG:32644)"),
        ("2. Spectral Index Calculation", "NDWI = (B03 - B08) / (B03 + B08) -> Float32 [-1, +1]"),
        ("3. AI Threshold Optimization", "Otsu Variance Maximization (-0.0050) & 1D K-Means Clustering"),
        ("4. Spatial Post-Processing", "3x3 Majority Filter + GDAL Sieve (<8 px / 800 m2 removal)"),
        ("5. Vectorization & Cartography", "Polygonize -> Area (km2 / ha) -> 300 DPI Print Layouts"),
    ]
    y = 37.5
    for title, desc in q_steps:
        ax.add_patch(patches.FancyBboxPatch((4.5, y - 2.6), 41, 5.6, boxstyle="round,pad=0.35", fc="#e0f2fe", ec="#0284c7", lw=0.9))
        ax.text(25, y + 1.0, title, ha="center", va="center", fontsize=8.4, fontweight="bold", color="#0c4a6e")
        ax.text(25, y - 1.1, desc, ha="center", va="center", fontsize=6.9, color="#1e293b")
        if y > 10:
            ax.annotate("", xy=(25, y - 4.7), xytext=(25, y - 2.7), arrowprops=dict(arrowstyle="->", color="#0284c7", lw=1.3))
        y -= 7.8

    # Right Track: GEE
    ax.add_patch(patches.FancyBboxPatch((52, 3), 46, 44, boxstyle="round,pad=0.5", fc="#f8fafc", ec="#0d9488", lw=1.4))
    ax.text(75, 44.5, "Track B: Google Earth Engine (Cloud Workflow)", ha="center", va="center", color="#0f766e", fontsize=10, fontweight="bold")

    g_steps = [
        ("1. Cloud Image Collection", "COPERNICUS/S2_SR_HARMONIZED filtered by AOI, date & <10% cloud"),
        ("2. Normalized Difference", "image.normalizedDifference(['B3', 'B8']).rename('NDWI')"),
        ("3. Dynamic Otsu / Stats", "reduceRegion(histogram) -> Dynamic Otsu water/non-water separation"),
        ("4. Contextual Focal Mode", "focal_mode(1.5, 'square') + connectedPixelCount refinement"),
        ("5. Cloud Export & Validation", "Export.image.toDrive(scale=10) + Cross-check in QGIS"),
    ]
    y = 37.5
    for title, desc in g_steps:
        ax.add_patch(patches.FancyBboxPatch((54.5, y - 2.6), 41, 5.6, boxstyle="round,pad=0.35", fc="#ccfbf1", ec="#0d9488", lw=0.9))
        ax.text(75, y + 1.0, title, ha="center", va="center", fontsize=8.4, fontweight="bold", color="#134e4a")
        ax.text(75, y - 1.1, desc, ha="center", va="center", fontsize=6.9, color="#1e293b")
        if y > 10:
            ax.annotate("", xy=(75, y - 4.7), xytext=(75, y - 2.7), arrowprops=dict(arrowstyle="->", color="#0d9488", lw=1.3))
        y -= 7.8

    fig.tight_layout()
    out = os.path.join(FIG_DIR, "fig7_workflow_diagram.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print("Saved", out)


if __name__ == "__main__":
    make_histogram_chart()
    make_breakdown_chart()
    make_workflow_diagram()
