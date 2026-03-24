from pyproj import Transformer
import requests

# Координаты в EPSG:3857 (Web Mercator) - возьмем из bounds вашего JSON
# Из файла: minlon, minlat, maxlon, maxlat
# coords_3857 = [
#     (9455533.9182, 7652884.5213),  # Пример: нижний левый угол
#     (9457057.1533, 7651795.1087),  # Пример: верхний правый угол
# ]

# # Конвертер: EPSG:3857 → EPSG:4326
transformer = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)

# print("Координаты в градусах (lon, lat):")
# for coord in coords_3857:
#     # Берем только первые 2 значения
#     x = coord[0]
#     y = coord[1]
#     lon, lat = transformer.transform(x, y)
#     print(f"  {lon:.6f}, {lat:.6f}")

# Или если хотите конвертировать границы из вашего JSON:
print("\nГраницы области:")
min_lon_3857 = 9457072.5973
min_lat_3857 = 7652958.0556
max_lon_3857 = 9455490.7151
max_lat_3857 = 7651892.5730

min_lon, min_lat = transformer.transform(min_lon_3857, min_lat_3857)
max_lon, max_lat = transformer.transform(max_lon_3857, max_lat_3857)

print(f"  MinLon: {min_lon:.6f}, MinLat {min_lat:.6f}")
print(f"  MaxLon: {max_lon:.6f}, MaxLat {max_lat:.6f}")

bbox = f"{min_lon:.6f},{min_lat:.6f},{max_lon:.6f},{max_lat:.6f}"

# bbox = '84.941247,56.4676,84.950387,56.471694'


url = f"https://api.openstreetmap.org/api/0.6/map?bbox= {bbox}"

print(url)

response = requests.get(url)

with open('area.osm', 'wb') as f:
    f.write(response.content)

print("Данные сохранены в area.osm")


# # Ссылка для OSM export:
# print(f"\nСсылка для OpenStreetMap:")
# print(f"https://www.openstreetmap.org/export#map=16/{(min_lat+max_lat)/2:.6f}/{(min_lon+max_lon)/2:.6f}")
# # print(f"https://www.openstreetmap.org/export#map=16/{(min_lat+max_lat)/2:.5f}/{(min_lon+max_lon)/2:.5f}")