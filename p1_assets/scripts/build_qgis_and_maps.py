import os
from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
    QgsColorRampShader,
    QgsRasterShader,
    QgsSingleBandPseudoColorRenderer,
    QgsPalettedRasterRenderer,
    QgsFillSymbol,
    QgsSingleSymbolRenderer,
    QgsPrintLayout,
    QgsLayoutItemPage,
    QgsLayoutItemMap,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemScaleBar,
    QgsLayoutItemPicture,
    QgsLayoutItemShape,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLayoutMeasurement,
    QgsUnitTypes,
    QgsLayoutExporter,
    QgsLayoutItemMapGrid,
    QgsLegendStyle,
    QgsCoordinateReferenceSystem,
    QgsRectangle,
)
from qgis.PyQt.QtGui import QColor, QFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "p1_assets", "data")
FIG_DIR = os.path.join(BASE_DIR, "p1_assets", "figures")
os.makedirs(FIG_DIR, exist_ok=True)


def style_aoi_layer(lyr):
    sym = QgsFillSymbol.createSimple(
        {
            "color": "0,0,0,0",
            "outline_color": "#d62828",
            "outline_width": "0.8",
            "outline_style": "dash",
        }
    )
    lyr.setRenderer(QgsSingleSymbolRenderer(sym))


def style_water_polygons(lyr):
    sym = QgsFillSymbol.createSimple(
        {
            "color": "#0077b6",
            "outline_color": "#023e8a",
            "outline_width": "0.22",
            "outline_style": "solid",
        }
    )
    lyr.setRenderer(QgsSingleSymbolRenderer(sym))


def style_ndwi_raster(lyr):
    shader = QgsRasterShader()
    ramp = QgsColorRampShader()
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    items = [
        QgsColorRampShader.ColorRampItem(-0.6, QColor("#8c510a"), "-0.60 (Vegetation)"),
        QgsColorRampShader.ColorRampItem(-0.25, QColor("#d8b365"), "-0.25 (Urban / Soil)"),
        QgsColorRampShader.ColorRampItem(0.0, QColor("#f5f5f5"), " 0.00 (Threshold)"),
        QgsColorRampShader.ColorRampItem(0.25, QColor("#48cae4"), "+0.25 (Shallow Water)"),
        QgsColorRampShader.ColorRampItem(0.6, QColor("#03045e"), "+0.60 (Deep Water)"),
    ]
    ramp.setColorRampItemList(items)
    shader.setRasterShaderFunction(ramp)
    renderer = QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, shader)
    renderer.setClassificationMin(-0.6)
    renderer.setClassificationMax(0.6)
    lyr.setRenderer(renderer)


def style_binary_mask(lyr, color_hex, label, opacity=0.88):
    # Render only class 1 so class 0 is omitted from legend and transparent
    classes = [
        QgsPalettedRasterRenderer.Class(1, QColor(color_hex), label),
    ]
    renderer = QgsPalettedRasterRenderer(lyr.dataProvider(), 1, classes)
    lyr.setRenderer(renderer)
    lyr.setOpacity(opacity)


def add_layout_chrome(
    project,
    layout_name,
    title_text,
    subtitle_text,
    layers,
    extent_rect,
    legend_layers,
    footer_note,
    extra_box_text=None,
    grid_interval=5000.0,
    scale_units_per_seg=2.0,
):
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(layout_name)

    page = layout.pageCollection().page(0)
    page.setPageSize("A4", QgsLayoutItemPage.Landscape)  # 297 x 210 mm

    # Outer border frame
    frame = QgsLayoutItemShape(layout)
    frame.setShapeType(QgsLayoutItemShape.Rectangle)
    frame.attemptMove(QgsLayoutPoint(4, 4, QgsUnitTypes.LayoutMillimeters))
    frame.attemptResize(QgsLayoutSize(289, 202, QgsUnitTypes.LayoutMillimeters))
    frame.symbol().symbolLayer(0).setColor(QColor(255, 255, 255, 0))
    frame.symbol().symbolLayer(0).setStrokeColor(QColor("#1b263b"))
    frame.symbol().symbolLayer(0).setStrokeWidth(0.5)
    layout.addLayoutItem(frame)

    # Header bar
    header_bg = QgsLayoutItemShape(layout)
    header_bg.setShapeType(QgsLayoutItemShape.Rectangle)
    header_bg.attemptMove(QgsLayoutPoint(4, 4, QgsUnitTypes.LayoutMillimeters))
    header_bg.attemptResize(QgsLayoutSize(289, 20, QgsUnitTypes.LayoutMillimeters))
    header_bg.symbol().symbolLayer(0).setColor(QColor("#0d1b2a"))
    header_bg.symbol().symbolLayer(0).setStrokeColor(QColor("#0d1b2a"))
    layout.addLayoutItem(header_bg)

    title_lbl = QgsLayoutItemLabel(layout)
    title_lbl.setText(title_text)
    title_lbl.setFont(QFont("Calibri", 15, QFont.Bold))
    title_lbl.setFontColor(QColor("#ffffff"))
    title_lbl.attemptMove(QgsLayoutPoint(8, 5.5, QgsUnitTypes.LayoutMillimeters))
    title_lbl.attemptResize(QgsLayoutSize(278, 9, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(title_lbl)

    sub_lbl = QgsLayoutItemLabel(layout)
    sub_lbl.setText(subtitle_text)
    sub_lbl.setFont(QFont("Calibri", 10))
    sub_lbl.setFontColor(QColor("#cbd5e1"))
    sub_lbl.attemptMove(QgsLayoutPoint(8, 14.5, QgsUnitTypes.LayoutMillimeters))
    sub_lbl.attemptResize(QgsLayoutSize(278, 7, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(sub_lbl)

    # Main Map Item: 196 x 160 mm (aspect 1.225 matching 20250x16530 AOI)
    map_item = QgsLayoutItemMap(layout)
    map_item.setRect(20, 20, 20, 20)
    map_item.attemptMove(QgsLayoutPoint(15, 29, QgsUnitTypes.LayoutMillimeters))
    map_item.attemptResize(QgsLayoutSize(196, 160, QgsUnitTypes.LayoutMillimeters))
    map_item.setLayers(layers)
    map_item.setKeepLayerSet(True)
    map_item.setCrs(QgsCoordinateReferenceSystem("EPSG:32644"))
    map_item.zoomToExtent(extent_rect)
    map_item.setFrameEnabled(True)
    map_item.setFrameStrokeColor(QColor("#1b263b"))
    map_item.setFrameStrokeWidth(QgsLayoutMeasurement(0.4, QgsUnitTypes.LayoutMillimeters))

    # Coordinate Grid
    grid = QgsLayoutItemMapGrid("UTM Grid", map_item)
    grid.setEnabled(True)
    grid.setStyle(QgsLayoutItemMapGrid.FrameAnnotationsOnly)
    grid.setFrameStyle(QgsLayoutItemMapGrid.Zebra)
    grid.setFrameWidth(1.5)
    grid.setIntervalX(grid_interval)
    grid.setIntervalY(grid_interval)
    grid.setAnnotationEnabled(True)
    grid.setAnnotationPrecision(0)
    grid.setAnnotationFont(QFont("Calibri", 7))
    grid.setAnnotationPosition(QgsLayoutItemMapGrid.OutsideMapFrame, QgsLayoutItemMapGrid.Left)
    grid.setAnnotationPosition(QgsLayoutItemMapGrid.OutsideMapFrame, QgsLayoutItemMapGrid.Bottom)
    grid.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Left)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.ShowAll, QgsLayoutItemMapGrid.Left)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.ShowAll, QgsLayoutItemMapGrid.Bottom)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.HideAll, QgsLayoutItemMapGrid.Top)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.HideAll, QgsLayoutItemMapGrid.Right)
    map_item.grids().addGrid(grid)
    layout.addLayoutItem(map_item)

    # Right sidebar panel: x=216..289 (73 mm wide)
    side_x = 216
    side_w = 73

    # North Arrow
    north_path = r"C:\Program Files\QGIS 3.44.7\apps\qgis\svg\arrows\NorthArrow_04.svg"
    if os.path.exists(north_path):
        north = QgsLayoutItemPicture(layout)
        north.setPicturePath(north_path)
        north.attemptMove(QgsLayoutPoint(side_x + 28, 28, QgsUnitTypes.LayoutMillimeters))
        north.attemptResize(QgsLayoutSize(16, 20, QgsUnitTypes.LayoutMillimeters))
        layout.addLayoutItem(north)

    # Legend
    legend = QgsLayoutItemLegend(layout)
    legend.setTitle("Legend")
    legend.setLinkedMap(map_item)
    legend.setAutoUpdateModel(False)
    root = legend.model().rootGroup()
    root.clear()
    for lyr in legend_layers:
        root.addLayer(lyr)
    legend.setStyleFont(QgsLegendStyle.Title, QFont("Calibri", 10, QFont.Bold))
    legend.setStyleFont(QgsLegendStyle.Subgroup, QFont("Calibri", 9, QFont.Bold))
    legend.setStyleFont(QgsLegendStyle.SymbolLabel, QFont("Calibri", 8))
    legend.setSymbolWidth(5.0)
    legend.setSymbolHeight(3.2)
    legend.setBoxSpace(2.5)
    legend.setResizeToContents(False)
    legend.setFrameEnabled(True)
    legend.setFrameStrokeColor(QColor("#cbd5e1"))
    legend.setFrameStrokeWidth(QgsLayoutMeasurement(0.3, QgsUnitTypes.LayoutMillimeters))
    legend.attemptMove(QgsLayoutPoint(side_x, 51, QgsUnitTypes.LayoutMillimeters))
    legend.attemptResize(QgsLayoutSize(side_w, 73, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(legend)

    # Optional Stats / Info Box
    if extra_box_text:
        info = QgsLayoutItemLabel(layout)
        info.setText(extra_box_text)
        info.setFont(QFont("Calibri", 8))
        info.setFontColor(QColor("#0f172a"))
        info.setBackgroundEnabled(True)
        info.setBackgroundColor(QColor("#f1f5f9"))
        info.setFrameEnabled(True)
        info.setFrameStrokeColor(QColor("#94a3b8"))
        info.setFrameStrokeWidth(QgsLayoutMeasurement(0.3, QgsUnitTypes.LayoutMillimeters))
        info.setMarginX(2.5)
        info.setMarginY(2.5)
        info.attemptMove(QgsLayoutPoint(side_x, 128, QgsUnitTypes.LayoutMillimeters))
        info.attemptResize(QgsLayoutSize(side_w, 42, QgsUnitTypes.LayoutMillimeters))
        layout.addLayoutItem(info)

    # Scale bar in sidebar bottom
    scalebar = QgsLayoutItemScaleBar(layout)
    scalebar.setStyle("Single Box")
    scalebar.setLinkedMap(map_item)
    scalebar.applyDefaultSize()
    scalebar.setUnits(QgsUnitTypes.DistanceKilometers)
    scalebar.setUnitLabel("km")
    scalebar.setNumberOfSegments(3)
    scalebar.setNumberOfSegmentsLeft(0)
    scalebar.setUnitsPerSegment(scale_units_per_seg)
    scalebar.setFont(QFont("Calibri", 8))
    scalebar.setHeight(2.8)
    scalebar.attemptMove(QgsLayoutPoint(side_x, 174, QgsUnitTypes.LayoutMillimeters))
    scalebar.attemptResize(QgsLayoutSize(side_w, 14, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(scalebar)

    # Footer bar
    footer = QgsLayoutItemLabel(layout)
    footer.setText(footer_note)
    footer.setFont(QFont("Calibri", 8))
    footer.setFontColor(QColor("#334155"))
    footer.attemptMove(QgsLayoutPoint(8, 198, QgsUnitTypes.LayoutMillimeters))
    footer.attemptResize(QgsLayoutSize(281, 6, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(footer)

    project.layoutManager().addLayout(layout)
    return layout


def export_layout_png(layout, out_png, dpi=300):
    exporter = QgsLayoutExporter(layout)
    settings = QgsLayoutExporter.ImageExportSettings()
    settings.dpi = dpi
    res = exporter.exportToImage(out_png, settings)
    print(f"Exported {os.path.basename(out_png)} -> status={res}")


def main():
    QgsApplication.setPrefixPath(r"C:\Program Files\QGIS 3.44.7\apps\qgis", True)
    qgs = QgsApplication([], False)
    qgs.initQgis()

    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32644"))

    # Load permanent layers
    lyr_aoi = QgsVectorLayer(os.path.join(DATA_DIR, "aoi_vijayawada.gpkg"), "AOI Boundary (Vijayawada)", "ogr")
    lyr_poly = QgsVectorLayer(os.path.join(DATA_DIR, "water_bodies_vijayawada.gpkg"), "Extracted Water Polygons", "ogr")
    lyr_rgb = QgsRasterLayer(os.path.join(DATA_DIR, "s2_rgb_truecolor.tif"), "Sentinel-2 True Color RGB")
    lyr_ndwi = QgsRasterLayer(os.path.join(DATA_DIR, "ndwi_vijayawada.tif"), "NDWI (Continuous)")
    lyr_raw = QgsRasterLayer(os.path.join(DATA_DIR, "water_mask_ai_raw.tif"), "Raw Otsu Mask (Speckles)")
    lyr_ref = QgsRasterLayer(os.path.join(DATA_DIR, "water_mask_refined.tif"), "AI-Refined Water Mask")

    for lyr in [lyr_aoi, lyr_poly, lyr_rgb, lyr_ndwi, lyr_raw, lyr_ref]:
        assert lyr.isValid(), f"Invalid layer: {lyr.name()}"

    style_aoi_layer(lyr_aoi)
    style_water_polygons(lyr_poly)
    style_ndwi_raster(lyr_ndwi)
    style_binary_mask(lyr_raw, "#f97316", "Removed Speckles (Otsu > -0.005)", opacity=0.95)
    style_binary_mask(lyr_ref, "#0077b6", "Retained Water (Majority + Sieve)", opacity=0.88)

    project.addMapLayer(lyr_aoi)
    project.addMapLayer(lyr_poly)
    project.addMapLayer(lyr_ref)
    project.addMapLayer(lyr_raw)
    project.addMapLayer(lyr_ndwi)
    project.addMapLayer(lyr_rgb)

    root = project.layerTreeRoot()
    for lyr, vis in [
        (lyr_aoi, True),
        (lyr_poly, True),
        (lyr_ref, False),
        (lyr_raw, False),
        (lyr_ndwi, False),
        (lyr_rgb, True),
    ]:
        node = root.findLayer(lyr.id())
        if node:
            node.setItemVisibilityChecked(vis)

    # Exact aspect-matched full extent (1.225 ratio -> 196 x 160 mm)
    ext = lyr_aoi.extent()
    pad_ext = QgsRectangle(ext.xMinimum() - 500, ext.yMinimum() - 500, ext.xMaximum() + 500, ext.yMaximum() + 500)

    # Zoom extent centered on Prakasam Barrage & Vijayawada (9800 x 8000 m = 1.225 ratio)
    zoom_ext = QgsRectangle(454000, 1821500, 463800, 1829500)

    footer = (
        "Data: Sentinel-2B L2A (S2B_44QMD_20260208_0_L2A, 10 m) | CRS: WGS 84 / UTM Zone 44N (EPSG:32644) | "
        "Vijayawada Surface Water & Flood Mapping"
    )

    # Map 1: Study Area & AOI (omit raw RGB band entries from legend for clarity)
    l1 = add_layout_chrome(
        project,
        "P1_Map1_Study_Area_AOI",
        "Study Area & Area of Interest: Vijayawada - Krishna River Basin",
        "Sentinel-2 Level-2A True-Color Composite (Bands 4, 3, 2 | 08 Feb 2026 | Cloud Cover: 0.001%)",
        [lyr_aoi, lyr_rgb],
        pad_ext,
        [lyr_aoi],
        footer,
        extra_box_text=(
            "Study Area Summary\n"
            "Region: Vijayawada, AP\n"
            "River: Krishna River\n"
            "AOI Area: 298.95 km2\n"
            "Lon: 80.52E - 80.70E\n"
            "Lat: 16.44N - 16.58N"
        ),
        grid_interval=5000.0,
        scale_units_per_seg=2.0,
    )
    export_layout_png(l1, os.path.join(FIG_DIR, "fig1_study_area_aoi.png"))

    # Map 2: Continuous NDWI
    l2 = add_layout_chrome(
        project,
        "P1_Map2_NDWI_Distribution",
        "Normalized Difference Water Index (NDWI) Spatial Distribution",
        "NDWI = (B03_Green - B08_NIR) / (B03_Green + B08_NIR) | Range: -0.802 to +0.996",
        [lyr_aoi, lyr_ndwi],
        pad_ext,
        [lyr_aoi, lyr_ndwi],
        footer,
        extra_box_text=(
            "NDWI Statistics\n"
            "Min: -0.8023\n"
            "Max: +0.9955\n"
            "Mean: -0.3301 (SD 0.252)\n"
            "Otsu Threshold: -0.0050\n"
            "K-Means Mid: -0.0027"
        ),
        grid_interval=5000.0,
        scale_units_per_seg=2.0,
    )
    export_layout_png(l2, os.path.join(FIG_DIR, "fig2_ndwi_continuous.png"))

    # Map 3: Spatial Filtering Comparison (Prakasam Barrage & Vijayawada Zoom)
    l3 = add_layout_chrome(
        project,
        "P1_Map3_Filtering_Comparison",
        "AI Thresholding & Spatial Filtering Comparison (Prakasam Barrage Zoom)",
        "Raw Otsu Mask Speckles (Orange) vs. 3x3 Majority + 8-px Sieve Retained Water (Blue)",
        [lyr_ref, lyr_raw, lyr_rgb],
        zoom_ext,
        [lyr_ref, lyr_raw],
        footer,
        extra_box_text=(
            "Post-Processing Impact\n"
            "Raw Polygons: 1,150\n"
            "Refined Polygons: 307\n"
            "Speckles Removed: 843\n"
            "Noise Reduction: 73.3%\n"
            "IoU vs SCL: 79.74%"
        ),
        grid_interval=2000.0,
        scale_units_per_seg=1.0,
    )
    export_layout_png(l3, os.path.join(FIG_DIR, "fig3_water_extraction_comparison.png"))

    # Map 4: Final Vectorized Surface Water Bodies
    lyr_rgb_bg = QgsRasterLayer(os.path.join(DATA_DIR, "s2_rgb_truecolor.tif"), "Sentinel-2 RGB (Background)")
    lyr_rgb_bg.setOpacity(0.55)
    project.addMapLayer(lyr_rgb_bg, False)
    l4 = add_layout_chrome(
        project,
        "P1_Map4_Final_Water_Bodies",
        "Final Extracted Surface Water Bodies - Vijayawada Region",
        "AI-Assisted Otsu NDWI + Spatial Refinement + Vectorized Polygons (307 Features)",
        [lyr_aoi, lyr_poly, lyr_rgb_bg],
        pad_ext,
        [lyr_aoi, lyr_poly],
        footer,
        extra_box_text=(
            "Water Area Summary\n"
            "Total Water: 22.16 km2\n"
            "Total (ha): 2,215.85 ha\n"
            "AOI Share: 7.41%\n"
            "Polygons: 307\n"
            "Krishna River: 16.73 km2"
        ),
        grid_interval=5000.0,
        scale_units_per_seg=2.0,
    )
    export_layout_png(l4, os.path.join(FIG_DIR, "fig4_final_water_bodies_map.png"))

    qgz_path = os.path.join(BASE_DIR, "isa_2026.qgz")
    project.writeEntry("Paths", "/Absolute", False)
    ok = project.write(qgz_path)
    print(f"Saved QGIS project {qgz_path}: {ok}")

    qgs.exitQgis()
    sanitize_qgz(qgz_path)


def sanitize_qgz(qgz_path):
    """Strip local username and cached absolute paths from the saved .qgz XML."""
    import re
    import zipfile

    tmp_path = qgz_path + ".tmp"
    with zipfile.ZipFile(qgz_path, "r") as zin, zipfile.ZipFile(
        tmp_path, "w", compression=zipfile.ZIP_DEFLATED
    ) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.endswith(".qgs"):
                txt = data.decode("utf-8")
                txt = re.sub(r'saveUserFull="[^"]*"', 'saveUserFull=""', txt)
                txt = re.sub(r'saveUser="[^"]*"', 'saveUser=""', txt)
                txt = re.sub(r"<author>[^<]*</author>", "<author></author>", txt)
                txt = re.sub(
                    r'source="[^"]*?(p1_assets[\\/][^"]*)"',
                    lambda m: 'source="./' + m.group(1).replace("\\", "/") + '"',
                    txt,
                )
                data = txt.encode("utf-8")
            zout.writestr(item, data)
    os.replace(tmp_path, qgz_path)
    print(f"Sanitized QGIS project XML in {qgz_path}")


if __name__ == "__main__":
    main()
