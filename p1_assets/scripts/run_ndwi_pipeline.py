import json
import os
import numpy as np
from osgeo import gdal, ogr, osr
from scipy.ndimage import uniform_filter

gdal.UseExceptions()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "p1_assets", "data")


def compute_otsu_threshold(values, bins=256, vmin=-1.0, vmax=1.0):
    hist, bin_edges = np.histogram(values, bins=bins, range=(vmin, vmax))
    bin_centers = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    hist = hist.astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 0.0, hist, bin_centers
    weight1 = np.cumsum(hist)
    weight2 = np.cumsum(hist[::-1])[::-1]
    mean1 = np.cumsum(hist * bin_centers) / np.maximum(weight1, 1e-12)
    mean2 = (np.cumsum((hist * bin_centers)[::-1]) / np.maximum(weight2[::-1], 1e-12))[::-1]
    var_between = weight1[:-1] * weight2[1:] * (mean1[:-1] - mean2[1:]) ** 2
    idx = int(np.argmax(var_between))
    return float(bin_centers[idx]), hist, bin_centers


def compute_kmeans_1d(values, max_iter=30):
    # Initialize centroids using 15th and 95th percentiles for water/land stability
    c0 = float(np.percentile(values, 25))
    c1 = float(np.percentile(values, 95))
    for _ in range(max_iter):
        mid = 0.5 * (c0 + c1)
        mask1 = values >= mid
        new_c0 = float(values[~mask1].mean()) if np.any(~mask1) else c0
        new_c1 = float(values[mask1].mean()) if np.any(mask1) else c1
        if abs(new_c0 - c0) < 1e-5 and abs(new_c1 - c1) < 1e-5:
            c0, c1 = new_c0, new_c1
            break
        c0, c1 = new_c0, new_c1
    return min(c0, c1), max(c0, c1), 0.5 * (c0 + c1)


def majority_filter_binary(mask):
    # Exact 3x3 majority filter for binary {0,1} arrays using integer neighbor count
    pad = np.pad(mask.astype(np.uint8), 1, mode="edge")
    s = (
        pad[:-2, :-2] + pad[:-2, 1:-1] + pad[:-2, 2:]
        + pad[1:-1, :-2] + pad[1:-1, 1:-1] + pad[1:-1, 2:]
        + pad[2:, :-2] + pad[2:, 1:-1] + pad[2:, 2:]
    )
    return (s >= 5).astype(np.uint8)


def write_raster(path, arr, geotransform, proj, gdal_type, nodata=None):
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(
        path,
        arr.shape[1],
        arr.shape[0],
        1,
        gdal_type,
        options=["COMPRESS=DEFLATE", "TILED=YES"],
    )
    ds.SetGeoTransform(geotransform)
    ds.SetProjection(proj)
    band = ds.GetRasterBand(1)
    if nodata is not None:
        band.SetNoDataValue(nodata)
    band.WriteArray(arr)
    band.ComputeStatistics(False)
    ds = None


def polygonize_mask(mask_tif, out_gpkg, layer_name):
    src_ds = gdal.Open(mask_tif)
    src_band = src_ds.GetRasterBand(1)
    srs = osr.SpatialReference()
    srs.ImportFromWkt(src_ds.GetProjection())
    if os.path.exists(out_gpkg):
        os.remove(out_gpkg)
    drv = ogr.GetDriverByName("GPKG")
    dst_ds = drv.CreateDataSource(out_gpkg)
    dst_lyr = dst_ds.CreateLayer(layer_name, srs, ogr.wkbPolygon)
    dst_lyr.CreateField(ogr.FieldDefn("DN", ogr.OFTInteger))
    gdal.Polygonize(src_band, None, dst_lyr, 0, [], callback=None)

    # Keep only water (DN == 1) and enrich with area attributes
    fids_to_del = []
    dst_lyr.CreateField(ogr.FieldDefn("area_m2", ogr.OFTReal))
    dst_lyr.CreateField(ogr.FieldDefn("area_ha", ogr.OFTReal))
    dst_lyr.CreateField(ogr.FieldDefn("area_km2", ogr.OFTReal))
    dst_lyr.CreateField(ogr.FieldDefn("perim_m", ogr.OFTReal))
    dst_lyr.CreateField(ogr.FieldDefn("water_cat", ogr.OFTString))

    areas_km2 = []
    cats = {"Main River / Reservoir (>=1.0 km2)": [0, 0.0],
            "Canals & Channels (0.05-1.0 km2)": [0, 0.0],
            "Minor Ponds & Patches (<0.05 km2)": [0, 0.0]}

    for feat in dst_lyr:
        if feat.GetField("DN") != 1:
            fids_to_del.append(feat.GetFID())
            continue
        geom = feat.GetGeometryRef()
        area_m2 = float(geom.GetArea())
        area_ha = area_m2 / 10000.0
        area_km2 = area_m2 / 1e6
        perim_m = float(geom.Boundary().Length()) if geom.Boundary() else 0.0
        if area_km2 >= 1.0:
            cat = "Main River / Reservoir (>=1.0 km2)"
        elif area_km2 >= 0.05:
            cat = "Canals & Channels (0.05-1.0 km2)"
        else:
            cat = "Minor Ponds & Patches (<0.05 km2)"
        cats[cat][0] += 1
        cats[cat][1] += area_km2
        feat.SetField("area_m2", round(area_m2, 2))
        feat.SetField("area_ha", round(area_ha, 4))
        feat.SetField("area_km2", round(area_km2, 6))
        feat.SetField("perim_m", round(perim_m, 2))
        feat.SetField("water_cat", cat)
        dst_lyr.SetFeature(feat)
        areas_km2.append(area_km2)

    for fid in fids_to_del:
        dst_lyr.DeleteFeature(fid)
    dst_ds.ExecuteSQL("VACUUM")
    dst_ds = None
    src_ds = None
    return len(areas_km2), sum(areas_km2), max(areas_km2) if areas_km2 else 0.0, cats


def accuracy_vs_scl(pred_mask, scl_water, valid):
    p = pred_mask[valid] == 1
    r = scl_water[valid] == 1
    tp = int(np.sum(p & r))
    fp = int(np.sum(p & ~r))
    fn = int(np.sum(~p & r))
    tn = int(np.sum(~p & ~r))
    total = tp + fp + fn + tn
    oa = (tp + tn) / total if total else 0.0
    iou = tp / (tp + fp + fn) if (tp + fp + fn) else 0.0
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    # Cohen's Kappa
    pe = (((tp + fp) * (tp + fn)) + ((fn + tn) * (fp + tn))) / (total * total) if total else 0.0
    kappa = (oa - pe) / (1.0 - pe) if (1.0 - pe) > 0 else 0.0
    return {
        "tp_pixels": tp,
        "fp_pixels": fp,
        "fn_pixels": fn,
        "tn_pixels": tn,
        "overall_accuracy": round(oa * 100.0, 2),
        "iou_pct": round(iou * 100.0, 2),
        "precision_pct": round(prec * 100.0, 2),
        "recall_pct": round(rec * 100.0, 2),
        "f1_pct": round(f1 * 100.0, 2),
        "kappa": round(kappa, 4),
    }


def main():
    b03_ds = gdal.Open(os.path.join(DATA_DIR, "s2_b03_green.tif"))
    b08_ds = gdal.Open(os.path.join(DATA_DIR, "s2_b08_nir.tif"))
    scl_ds = gdal.Open(os.path.join(DATA_DIR, "s2_scl.tif"))

    gt = b03_ds.GetGeoTransform()
    proj = b03_ds.GetProjection()
    b03_band = b03_ds.GetRasterBand(1)
    b08_band = b08_ds.GetRasterBand(1)
    scale3 = b03_band.GetScale() or 0.0001
    offset3 = b03_band.GetOffset() or 0.0
    scale8 = b08_band.GetScale() or 0.0001
    offset8 = b08_band.GetOffset() or 0.0
    print(f"Band metadata -> B03 scale={scale3}, offset={offset3} | B08 scale={scale8}, offset={offset8}")

    raw3 = b03_band.ReadAsArray().astype(np.float32)
    raw8 = b08_band.ReadAsArray().astype(np.float32)
    scl = scl_ds.GetRasterBand(1).ReadAsArray()

    # Check if BOA offset (-1000) is needed or already applied
    valid = (raw3 > 0) & (raw8 > 0)
    g = np.clip(raw3 * scale3 + offset3, 0.0001, 1.5)
    n = np.clip(raw8 * scale8 + offset8, 0.0001, 1.5)

    ndwi = np.where(valid, (g - n) / (g + n), -9999.0).astype(np.float32)
    ndwi_path = os.path.join(DATA_DIR, "ndwi_vijayawada.tif")
    write_raster(ndwi_path, ndwi, gt, proj, gdal.GDT_Float32, nodata=-9999.0)

    valid_vals = ndwi[valid]
    t_otsu, hist_counts, bin_centers = compute_otsu_threshold(valid_vals, bins=200, vmin=-1.0, vmax=1.0)
    c_land, c_water, t_kmeans = compute_kmeans_1d(valid_vals)
    print(f"Otsu threshold: {t_otsu:.4f} | KMeans centroids: land={c_land:.4f}, water={c_water:.4f}, mid={t_kmeans:.4f}")

    # Use Otsu optimal threshold as primary AI threshold
    t_opt = t_otsu
    mask_fixed = np.where(valid & (ndwi > 0.0), 1, 0).astype(np.uint8)
    mask_ai_raw = np.where(valid & (ndwi > t_opt), 1, 0).astype(np.uint8)
    mask_maj = majority_filter_binary(mask_ai_raw)

    write_raster(os.path.join(DATA_DIR, "water_mask_fixed.tif"), mask_fixed, gt, proj, gdal.GDT_Byte, nodata=255)
    raw_mask_path = os.path.join(DATA_DIR, "water_mask_ai_raw.tif")
    write_raster(raw_mask_path, mask_ai_raw, gt, proj, gdal.GDT_Byte, nodata=255)

    # Sieve filter (remove isolated patches < 8 pixels = 800 m2) after majority filter
    maj_path = os.path.join(DATA_DIR, "water_mask_maj_tmp.tif")
    write_raster(maj_path, mask_maj, gt, proj, gdal.GDT_Byte, nodata=255)
    ref_path = os.path.join(DATA_DIR, "water_mask_refined.tif")
    src_m = gdal.Open(maj_path)
    drv = gdal.GetDriverByName("GTiff")
    dst_m = drv.CreateCopy(ref_path, src_m, options=["COMPRESS=DEFLATE", "TILED=YES"])
    gdal.SieveFilter(src_m.GetRasterBand(1), None, dst_m.GetRasterBand(1), 8, 8)
    dst_m.GetRasterBand(1).ComputeStatistics(False)
    mask_refined = dst_m.GetRasterBand(1).ReadAsArray()
    src_m = None
    dst_m = None
    os.remove(maj_path)

    # Polygonize both raw AI mask (for comparison count) and refined AI mask (final deliverable)
    raw_gpkg = os.path.join(DATA_DIR, "water_bodies_raw_tmp.gpkg")
    raw_count, raw_area_km2, _, _ = polygonize_mask(raw_mask_path, raw_gpkg, "water_raw")
    if os.path.exists(raw_gpkg):
        os.remove(raw_gpkg)

    final_gpkg = os.path.join(DATA_DIR, "water_bodies_vijayawada.gpkg")
    ref_count, ref_area_km2, max_poly_km2, cats = polygonize_mask(ref_path, final_gpkg, "water_bodies_vijayawada")

    # Compare vs Sentinel-2 SCL Class 6 (Water)
    scl_water = (scl == 6).astype(np.uint8)
    acc_fixed = accuracy_vs_scl(mask_fixed, scl_water, valid)
    acc_ai_raw = accuracy_vs_scl(mask_ai_raw, scl_water, valid)
    acc_refined = accuracy_vs_scl(mask_refined, scl_water, valid)

    px_area_km2 = 100.0 / 1e6  # 10m x 10m = 100 m2
    total_aoi_km2 = float(np.sum(valid)) * px_area_km2
    fixed_area_km2 = float(np.sum(mask_fixed == 1)) * px_area_km2
    scl_area_km2 = float(np.sum(scl_water[valid] == 1)) * px_area_km2

    metrics = {
        "raster_shape": [int(ndwi.shape[0]), int(ndwi.shape[1])],
        "total_valid_pixels": int(np.sum(valid)),
        "total_aoi_area_km2": round(total_aoi_km2, 4),
        "ndwi_stats": {
            "min": round(float(valid_vals.min()), 4),
            "max": round(float(valid_vals.max()), 4),
            "mean": round(float(valid_vals.mean()), 4),
            "std": round(float(valid_vals.std()), 4),
            "p05": round(float(np.percentile(valid_vals, 5)), 4),
            "p50": round(float(np.percentile(valid_vals, 50)), 4),
            "p95": round(float(np.percentile(valid_vals, 95)), 4),
        },
        "thresholds": {
            "fixed": 0.0,
            "otsu": round(t_otsu, 4),
            "kmeans_midpoint": round(t_kmeans, 4),
            "kmeans_land_centroid": round(c_land, 4),
            "kmeans_water_centroid": round(c_water, 4),
        },
        "water_extraction": {
            "fixed_threshold_area_km2": round(fixed_area_km2, 4),
            "ai_raw_pixels": int(np.sum(mask_ai_raw == 1)),
            "ai_raw_area_km2": round(raw_area_km2, 4),
            "ai_raw_polygon_count": raw_count,
            "ai_refined_pixels": int(np.sum(mask_refined == 1)),
            "ai_refined_area_km2": round(ref_area_km2, 4),
            "ai_refined_area_ha": round(ref_area_km2 * 100.0, 2),
            "ai_refined_pct_of_aoi": round(100.0 * ref_area_km2 / total_aoi_km2, 2),
            "ai_refined_polygon_count": ref_count,
            "largest_water_body_km2": round(max_poly_km2, 4),
            "noise_polygons_removed": raw_count - ref_count,
            "noise_reduction_pct": round(100.0 * (raw_count - ref_count) / max(raw_count, 1), 2),
            "scl_reference_water_km2": round(scl_area_km2, 4),
        },
        "categories": {
            k: {"count": v[0], "area_km2": round(v[1], 4), "area_ha": round(v[1] * 100.0, 2)}
            for k, v in cats.items()
        },
        "accuracy_vs_scl": {
            "fixed_ndwi_gt_0": acc_fixed,
            "ai_otsu_raw": acc_ai_raw,
            "ai_otsu_refined": acc_refined,
        },
        "histogram": {
            "bin_centers": [round(float(x), 4) for x in bin_centers],
            "counts": [int(c) for c in hist_counts],
        },
    }

    metrics_path = os.path.join(DATA_DIR, "analysis_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print("Saved metrics:", metrics_path)
    print(json.dumps({k: v for k, v in metrics.items() if k != "histogram"}, indent=2))


if __name__ == "__main__":
    main()
