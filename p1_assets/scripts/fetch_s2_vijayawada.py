import json
import os
import urllib.request
from osgeo import gdal, ogr, osr
import numpy as np

gdal.UseExceptions()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "p1_assets", "data")
os.makedirs(DATA_DIR, exist_ok=True)

# Vijayawada - Krishna River - Prakasam Barrage AOI (WGS84 lon/lat)
LON_MIN, LAT_MIN, LON_MAX, LAT_MAX = 80.52, 16.44, 80.70, 16.58

# 1. Create AOI GeoPackage in EPSG:32644
srs_4326 = osr.SpatialReference()
srs_4326.ImportFromEPSG(4326)
srs_4326.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

srs_32644 = osr.SpatialReference()
srs_32644.ImportFromEPSG(32644)
srs_32644.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

ct = osr.CoordinateTransformation(srs_4326, srs_32644)

ring_4326 = ogr.Geometry(ogr.wkbLinearRing)
for lon, lat in [
    (LON_MIN, LAT_MIN),
    (LON_MAX, LAT_MIN),
    (LON_MAX, LAT_MAX),
    (LON_MIN, LAT_MAX),
    (LON_MIN, LAT_MIN),
]:
    ring_4326.AddPoint(lon, lat)

poly_4326 = ogr.Geometry(ogr.wkbPolygon)
poly_4326.AddGeometry(ring_4326)
poly_32644 = poly_4326.Clone()
poly_32644.Transform(ct)

xmin, xmax, ymin, ymax = poly_32644.GetEnvelope()
# Snap to 10 m grid
xmin = float(int(xmin // 10) * 10)
ymin = float(int(ymin // 10) * 10)
xmax = float(int((xmax + 9.99) // 10) * 10)
ymax = float(int((ymax + 9.99) // 10) * 10)

# Rebuild snapped polygon in EPSG:32644
ring_utm = ogr.Geometry(ogr.wkbLinearRing)
for x, y in [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax), (xmin, ymin)]:
    ring_utm.AddPoint(x, y)
aoi_geom = ogr.Geometry(ogr.wkbPolygon)
aoi_geom.AddGeometry(ring_utm)

aoi_gpkg = os.path.join(DATA_DIR, "aoi_vijayawada.gpkg")
if os.path.exists(aoi_gpkg):
    os.remove(aoi_gpkg)
drv = ogr.GetDriverByName("GPKG")
ds = drv.CreateDataSource(aoi_gpkg)
lyr = ds.CreateLayer("aoi_vijayawada", srs_32644, ogr.wkbPolygon)
lyr.CreateField(ogr.FieldDefn("name", ogr.OFTString))
lyr.CreateField(ogr.FieldDefn("district", ogr.OFTString))
lyr.CreateField(ogr.FieldDefn("state", ogr.OFTString))
lyr.CreateField(ogr.FieldDefn("area_km2", ogr.OFTReal))
feat = ogr.Feature(lyr.GetLayerDefn())
feat.SetField("name", "Vijayawada - Krishna River AOI")
feat.SetField("district", "NTR / Krishna")
feat.SetField("state", "Andhra Pradesh")
feat.SetField("area_km2", round(aoi_geom.GetArea() / 1e6, 4))
feat.SetGeometry(aoi_geom)
lyr.CreateFeature(feat)
ds = None
print(f"Saved AOI: {aoi_gpkg} | UTM bounds: {xmin}, {ymin}, {xmax}, {ymax} | Area: {aoi_geom.GetArea()/1e6:.2f} km2")

# 2. Query STAC for target Sentinel-2 L2A scene
url = "https://earth-search.aws.element84.com/v1/search"
payload = {
    "collections": ["sentinel-2-l2a"],
    "ids": ["S2B_44QMD_20260208_0_L2A"],
    "limit": 1,
}
req = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json", "Accept": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=30) as resp:
    stac = json.loads(resp.read().decode("utf-8"))

feature = stac["features"][0]
props = feature["properties"]
assets = feature["assets"]

meta = {
    "scene_id": feature["id"],
    "collection": feature["collection"],
    "datetime": props.get("datetime"),
    "platform": props.get("platform"),
    "cloud_cover_pct": props.get("eo:cloud_cover"),
    "mgrs_tile": f"{props.get('mgrs:utm_zone')}{props.get('mgrs:latitude_band')}{props.get('mgrs:grid_square')}",
    "sun_elevation": props.get("view:sun_elevation"),
    "sun_azimuth": props.get("view:sun_azimuth"),
    "aoi_wgs84_bbox": [LON_MIN, LAT_MIN, LON_MAX, LAT_MAX],
    "aoi_utm_bbox_32644": [xmin, ymin, xmax, ymax],
    "aoi_area_km2": round(aoi_geom.GetArea() / 1e6, 4),
    "assets_href": {
        "blue_B02": assets["blue"]["href"],
        "green_B03": assets["green"]["href"],
        "red_B04": assets["red"]["href"],
        "nir_B08": assets["nir"]["href"],
        "scl": assets["scl"]["href"],
    },
}

meta_path = os.path.join(DATA_DIR, "scene_metadata.json")
with open(meta_path, "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=2)
print("Saved metadata:", meta_path)

# 3. Download clipped bands via GDAL /vsicurl/
gdal.SetConfigOption("GDAL_HTTP_MULTIRANGE", "YES")
gdal.SetConfigOption("GDAL_HTTP_MERGE_CONSECUTIVE_RANGES", "YES")
gdal.SetConfigOption("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif,.TIF,.jp2")

band_map = {
    "s2_b02_blue.tif": assets["blue"]["href"],
    "s2_b03_green.tif": assets["green"]["href"],
    "s2_b04_red.tif": assets["red"]["href"],
    "s2_b08_nir.tif": assets["nir"]["href"],
    "s2_scl.tif": assets["scl"]["href"],
}

for out_name, href in band_map.items():
    out_path = os.path.join(DATA_DIR, out_name)
    vsicurl_path = f"/vsicurl/{href}"
    resamp = "near" if "scl" in out_name else "bilinear"
    print(f"Fetching {out_name} from {href} ...")
    warp_opts = gdal.WarpOptions(
        format="GTiff",
        dstSRS="EPSG:32644",
        outputBounds=[xmin, ymin, xmax, ymax],
        xRes=10.0,
        yRes=10.0,
        resampleAlg=resamp,
        creationOptions=["COMPRESS=DEFLATE", "TILED=YES"],
    )
    ds_out = gdal.Warp(out_path, vsicurl_path, options=warp_opts)
    band = ds_out.GetRasterBand(1)
    arr = band.ReadAsArray()
    print(f"  -> {out_name}: shape={arr.shape}, min={arr.min()}, max={arr.max()}, mean={arr.mean():.1f}")
    ds_out = None

# 4. Build 8-bit True Color RGB composite (B04, B03, B02) for QGIS visualization
def stretch_to_uint8(arr, p_low=2, p_high=98):
    valid = arr[arr > 0]
    lo = np.percentile(valid, p_low)
    hi = np.percentile(valid, p_high)
    scaled = np.clip((arr.astype(np.float32) - lo) / max(hi - lo, 1.0), 0.0, 1.0)
    return (scaled * 255.0).astype(np.uint8)

b04_ds = gdal.Open(os.path.join(DATA_DIR, "s2_b04_red.tif"))
b03_ds = gdal.Open(os.path.join(DATA_DIR, "s2_b03_green.tif"))
b02_ds = gdal.Open(os.path.join(DATA_DIR, "s2_b02_blue.tif"))

rgb_path = os.path.join(DATA_DIR, "s2_rgb_truecolor.tif")
gtiff_drv = gdal.GetDriverByName("GTiff")
rgb_ds = gtiff_drv.Create(
    rgb_path,
    b04_ds.RasterXSize,
    b04_ds.RasterYSize,
    3,
    gdal.GDT_Byte,
    options=["COMPRESS=DEFLATE", "TILED=YES", "PHOTOMETRIC=RGB"],
)
rgb_ds.SetGeoTransform(b04_ds.GetGeoTransform())
rgb_ds.SetProjection(b04_ds.GetProjection())
for idx, src_ds in enumerate([b04_ds, b03_ds, b02_ds], start=1):
    rgb_ds.GetRasterBand(idx).WriteArray(stretch_to_uint8(src_ds.GetRasterBand(1).ReadAsArray()))
rgb_ds = None
b04_ds = b03_ds = b02_ds = None
print("Saved True Color RGB composite:", rgb_path)
