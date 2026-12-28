// Exporta o NDVI e as 10 bandas de cada imagem limpa, para todos os talhões (set/2020 a ago/2021)
var fields = ee.FeatureCollection('projects/ee-jvfontenelli/assets/mt_summer_winter')
  .select(['fkey']);

var s2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(fields.geometry().bounds())
  .filterDate('2020-09-01', '2021-09-01')
  .linkCollection(ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED'), ['cs']);

var BANDAS = ['B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8', 'B8A', 'B11', 'B12'];

// Mesmo cálculo do piloto: só os pixels limpos
function bandasLimpas(img) {
  var limpo = img.select('cs').gte(0.6);
  return img.normalizedDifference(['B8', 'B4']).updateMask(limpo).rename('NDVI')
    .addBands(img.select(BANDAS).updateMask(limpo))    // reflectância x 10000
    .addBands(limpo.unmask(0).rename('limpo'));
}

// Uma linha por talhão e por imagem em que a maior parte do talhão está limpa
var series = ee.FeatureCollection(s2.map(function (img) {
  var data = img.date().format('YYYY-MM-dd');
  return bandasLimpas(img).reduceRegions({
    collection: fields.filterBounds(img.geometry()),
    reducer: ee.Reducer.median(),
    scale: 10,
    tileScale: 4
  }).map(function (f) { return f.set('data', data); });
})).flatten()
  .filter(ee.Filter.and(ee.Filter.eq('limpo', 1), ee.Filter.notNull(['NDVI'])));

Export.table.toDrive({
  collection: series,
  description: 'series_todos_talhoes',
  folder: 'CROP_DATASET',
  fileFormat: 'CSV',
  selectors: ['fkey', 'data', 'NDVI'].concat(BANDAS)
});
