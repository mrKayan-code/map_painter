import xml.etree.ElementTree as ET
import json
import math
from shapely.geometry import Point, LineString, Polygon, box
from collections import defaultdict



unmarked_stats = defaultdict(int)
# ================= КОНФИГУРАЦИЯ =================
# Эти параметры должны строго совпадать с твоей картинкой и OSM файлом
OSMFILE = "map_boroda.osm"

def setbounds(**kwargs):
    res = {}
    for key in kwargs.keys():
        res[key] = float(kwargs[key])
    return res

        

BOUNDS = setbounds(minlat="56.4667200", minlon="84.9401200", maxlat="56.4720100", maxlon="84.9543300")

CONFIG = {
    "output_json": "map_grid_for2.json",
    "image_width": 7744,
    "image_height": 5216,
    "cell_size_px": 24,
    "bounds": BOUNDS,
    "weights": {
        'water': 9999999,
        'fence': 999999,
        'building': 1000,
        'grass': 500,
        # Детализация дорог
        'road_motorway': 5000,   # Трассы (избегать)
        'road_primary': 2000,    # Главные проспекты
        'road_secondary': 1000,  # Обычные улицы
        'road_residential': 200, # Дворы
        'road_service': 100,     # Подъезды
        'walk': 1,               # Тротуары и тропинки
        'unmarked': -1
    }
}
# ==================================================

def get_weight_from_tags(tags):
    """
    Определяет вес клетки с приоритетами.
    Порядок проверки: Вода -> Заборы -> Здания -> Дороги -> Земля -> Пешеходы
    """
    global unmarked_stats
    current_weight = CONFIG['weights']['unmarked']
    
    # --- 1. ВОДА (Самый высокий приоритет) ---
    if tags.get('natural') == 'water' or tags.get('waterway') or \
       tags.get('landuse') in ['basin', 'reservoir'] or \
       tags.get('leisure') == 'swimming_pool':
        return CONFIG['weights']['water']

    # --- 2. БАРЬЕРЫ ---
    barrier = tags.get('barrier')
    if barrier:
        if barrier in ['fence', 'wall', 'hedge', 'retaining_wall']:
            return max(current_weight, CONFIG['weights']['fence'])
        elif barrier == 'gate':
            # Ворота проходимы
            current_weight = max(current_weight, CONFIG['weights']['walk'])

    # --- 3. ЗДАНИЯ ---
    if tags.get('building') or tags.get('building:part'):
        return max(current_weight, CONFIG['weights']['building'])

    # --- 4. ДОРОГИ (Автомобильные) ---
    highway = tags.get('highway')
    if highway:
        if highway in ['motorway']:
            return max(current_weight, CONFIG['weights']['road_motorway'])
        if highway in ['primary', 'trunk']:
            return max(current_weight, CONFIG['weights']['road_primary'])
        if highway in ['secondary']:
            return max(current_weight, CONFIG['weights']['road_secondary'])
        if highway in ['tertiary', 'unclassified']:
            return max(current_weight, CONFIG['weights']['road_secondary']) # Приравняем к вторичным
        if highway in ['residential']:
            return max(current_weight, CONFIG['weights']['road_residential'])
        if highway in ['service']:
            return max(current_weight, CONFIG['weights']['road_service'])
            
        # --- 5. ПЕШЕХОДНЫЕ ПУТИ (Самый низкий вес) ---
        # ВАЖНО: Добавлен 'path' для тропинок в роще!
        if highway in ['footway', 'path', 'pedestrian', 'steps', 'cycleway']:
            weight = CONFIG['weights']['walk']
            
            # Если есть покрытие, убедимся, что вес минимальный
            surface = tags.get('surface')
            if surface in ['asphalt', 'paving_stones', 'concrete']:
                weight = CONFIG['weights']['walk'] # 1
            elif surface in ['gravel', 'dirt', 'ground']:
                weight = max(CONFIG['weights']['walk'], 10) # Чуть сложнее, но все еще путь
            
            # Уточнение для тротуаров
            if tags.get('footway') == 'sidewalk':
                weight = CONFIG['weights']['walk']
                
            return max(current_weight, weight)

    # --- 6. ЗЕМЛЯ / ТРАВА / ПАРКИ ---
    # Проверяем, если не перебили дороги выше
    if tags.get('landuse') in ['grass', 'meadow', 'park', 'forest', 'cemetery', 
                               'residential', 'flowerbed', 'commercial', 'village_green', 'construction']:
        current_weight = max(current_weight, CONFIG['weights']['grass'])
        
    if tags.get('natural') in ['grassland', 'wood', 'scrub', 'earth_bank', 'tree_row']:
        current_weight = max(current_weight, CONFIG['weights']['grass'])
        
    if tags.get('leisure') in ['park', 'garden', 'pitch', 'fitness_station']:
        # Спортплощадки часто проходимы как тротуары
        if tags.get('surface') in ['acrylic', 'asphalt']:
            current_weight = max(current_weight, CONFIG['weights']['walk'])
        else:
            current_weight = max(current_weight, CONFIG['weights']['grass'])

    # --- 7. ИНФРАСТРУКТУРА ---
    if tags.get('amenity') in ['parking', 'bicycle_parking']:
        current_weight = max(current_weight, CONFIG['weights']['road_service'])
    if tags.get('man_made') == 'pier':
        current_weight = max(current_weight, CONFIG['weights']['walk'])
    if tags.get('railway') in ['tram', 'tram_crossing']:
        current_weight = max(current_weight, CONFIG['weights']['road_service'])

    # --- СТАТИСТИКА НЕРАЗМЕЧЕННЫХ ---
    if current_weight == -1:
        if tags:
            tag_signature = "; ".join([f"{k}={v}" for k, v in sorted(tags.items())])
            unmarked_stats[tag_signature] += 1
        else:
            unmarked_stats["NOTAG"] += 1

    return current_weight

def parse_osm(filepath):
    """Парсит OSM файл и возвращает список геометрий с тегами."""
    tree = ET.parse(filepath)
    root = tree.getroot()
    
    nodes = {}
    ways = []
    
    # 1. Считываем узлы
    for node in root.iter('node'):
        node_id = node.get('id')
        lat = float(node.get('lat'))
        lon = float(node.get('lon'))
        tags = {tag.get('k'): tag.get('v') for tag in node.iter('tag')}
        nodes[node_id] = {'lat': lat, 'lon': lon, 'tags': tags}

    # 2. Считываем пути (ways) и строим геометрию
    for way in root.iter('way'):
        way_tags = {tag.get('k'): tag.get('v') for tag in way.iter('tag')}
        refs = [ref.get('ref') for ref in way.iter('nd')]
        
        coords = []
        for ref in refs:
            if ref in nodes:
                coords.append((nodes[ref]['lon'], nodes[ref]['lat']))
        
        if len(coords) < 2:
            continue
            
        # Определяем тип геометрии (полигон или линия)
        is_area = way_tags.get('area') == 'yes' or \
                  way_tags.get('building') or \
                  way_tags.get('landuse') or \
                  (coords[0] == coords[-1] and len(coords) > 2)
        
        if is_area:
            geom = Polygon(coords)
        else:
            geom = LineString(coords)
            
        ways.append({'geometry': geom, 'tags': way_tags})
        
    return ways

def lat_lon_to_grid(lat, lon, bounds, rows, cols):
    """Преобразует координаты в индексы сетки (row, col)."""
    # Нормализация (0.0 ... 1.0)
    x_norm = (lon - bounds['minlon']) / (bounds['maxlon'] - bounds['minlon'])
    y_norm = (bounds['maxlat'] - lat) / (bounds['maxlat'] - bounds['minlat']) # Инвертируем Y, т.к. на карте верх - это макс широта
    
    col = int(x_norm * cols)
    row = int(y_norm * rows)
    
    # Ограничиваем границами массива
    col = max(0, min(cols - 1, col))
    row = max(0, min(rows - 1, row))
    
    return row, col

def get_cell_bounds(row, col, bounds, rows, cols):
    """Возвращает Shapely box для конкретной клетки сетки в координатах Lat/Lon."""
    lon_step = (bounds['maxlon'] - bounds['minlon']) / cols
    lat_step = (bounds['maxlat'] - bounds['minlat']) / rows
    
    min_lon = bounds['minlon'] + col * lon_step
    max_lon = min_lon + lon_step
    
    # Y инвертирован (row 0 - это верх карты, maxlat)
    max_lat = bounds['maxlat'] - row * lat_step
    min_lat = max_lat - lat_step
    
    return box(min_lon, min_lat, max_lon, max_lat)

def fill_gaps(matrix, iterations=1):
    """
    Заполняет дыры (-1), расширяя соседние размеченные области.
    """
    rows = len(matrix)
    cols = len(matrix[0])
    
    for _ in range(iterations):
        changes = 0
        new_matrix = [row[:] for row in matrix]
        
        for r in range(rows):
            for c in range(cols):
                if matrix[r][c] == -1:
                    neighbors = []
                    if r > 0: neighbors.append(matrix[r-1][c])
                    if r < rows-1: neighbors.append(matrix[r+1][c])
                    if c > 0: neighbors.append(matrix[r][c-1])
                    if c < cols-1: neighbors.append(matrix[r][c+1])
                    
                    marked_neighbors = [n for n in neighbors if n != -1]
                    if marked_neighbors:
                        # Берем минимальный вес (самый проходимый путь)
                        new_matrix[r][c] = min(marked_neighbors)
                        changes += 1
        
        matrix[:] = new_matrix
        print(f"  Заполнено клеток за проход: {changes}")
        if changes == 0:
            break
            
    return matrix

def finalize_unmarked(matrix):
    """Заменяет оставшиеся -1 на проходимость (grass)"""
    for r in range(len(matrix)):
        for c in range(len(matrix[0])):
            if matrix[r][c] == -1:
                matrix[r][c] = 500  # Считаем неизвестное место травой/землей
    return matrix

def main():
    print("Загрузка конфигурации...")
    bounds = CONFIG['bounds']
    img_w = CONFIG['image_width']
    img_h = CONFIG['image_height']
    cell_size = CONFIG['cell_size_px']
    
    # Вычисляем размеры матрицы
    cols = int(img_w / cell_size)
    rows = int(img_h / cell_size)
    
    print(f"Размер сетки: {cols}x{rows} клеток")
    
    # Инициализация матрицы (вес unmarked)
    default_weight = CONFIG['weights']['unmarked']
    matrix = [[default_weight for _ in range(cols)] for _ in range(rows)]
    
    print("Парсинг OSM файла...")
    features = parse_osm(OSMFILE)
    print(f"Найдено объектов: {len(features)}")
    
    print(CONFIG)
    print("Растеризация (нанесение на сетку)...")
    
    # Для оптимизации: проходим по объектам, а не по клеткам
    for feat in features:
        geom = feat['geometry']
        weight = get_weight_from_tags(feat['tags'])
        if weight != 500:
            continue
        
        if weight == default_weight:
            continue
            
        # Получаем ограничивающий прямоугольник объекта (bounding box)
        min_x, min_y, max_x, max_y = geom.bounds
        
        # Находим диапазон клеток, которые пересекает этот bbox
        start_row, start_col = lat_lon_to_grid(max_y, min_x, bounds, rows, cols) # min_x -> left col
        end_row, end_col = lat_lon_to_grid(min_y, max_x, bounds, rows, cols)     # max_x -> right col
        
        # Проходим по всем клеткам в диапазоне bbox
        for r in range(start_row, end_row + 1):
            for c in range(start_col, end_col + 1):
                # Точная проверка пересечения
                cell_poly = get_cell_bounds(r, c, bounds, rows, cols)
                if geom.intersects(cell_poly):
                    # Обновляем вес, если новый вес больше текущего (приоритет препятствий)
                    if weight == -1:
                        continue
                    if weight > matrix[r][c]:
                        matrix[r][c] = weight

    for feat in features:
        geom = feat['geometry']
        weight = get_weight_from_tags(feat['tags'])
        if weight == 500:
            continue
        
        if weight == default_weight:
            continue
            
        # Получаем ограничивающий прямоугольник объекта (bounding box)
        min_x, min_y, max_x, max_y = geom.bounds
        
        # Находим диапазон клеток, которые пересекает этот bbox
        start_row, start_col = lat_lon_to_grid(max_y, min_x, bounds, rows, cols) # min_x -> left col
        end_row, end_col = lat_lon_to_grid(min_y, max_x, bounds, rows, cols)     # max_x -> right col
        
        # Проходим по всем клеткам в диапазоне bbox
        for r in range(start_row, end_row + 1):
            for c in range(start_col, end_col + 1):
                # Точная проверка пересечения
                cell_poly = get_cell_bounds(r, c, bounds, rows, cols)
                if geom.intersects(cell_poly):
                    # Обновляем вес, если новый вес больше текущего (приоритет препятствий)
                    if weight == -1:
                        continue
                    if weight == 1:
                        matrix[r][c] = weight
                    if weight > 6000:
                        matrix[r][c] = weight
                    elif weight == 1000:
                        matrix[r][c] = weight
                    elif weight == 1 or weight == 100 or weight == 200:
                        matrix[r][c] = weight
                    elif weight > matrix[r][c]:
                         matrix[r][c] = weight


    print("Заполнение промежутков...")
    matrix = fill_gaps(matrix, iterations=1)  # 2 прохода захватят большинство щелей

    matrix = finalize_unmarked(matrix)
    
    # Сбор статистики
    stats = defaultdict(int)
    for r in range(rows):
        for c in range(cols):
            stats[matrix[r][c]] += 1
            
    # Формирование результата
    result = {
        "matrix": matrix,
        "config": {
            "cellSize": cell_size,
            "rows": rows,
            "cols": cols,
            "imageWidth": img_w,
            "imageHeight": img_h,
            "osmBounds": bounds,
            "statistics": {str(k): v for k, v in stats.items()}
        }
    }
    
    print(f"Сохранение в {CONFIG['output_json']}...")
    with open(CONFIG['output_json'], 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        
    print("Готово!")

    if unmarked_stats:
        print("\n" + "="*50)
        print(f"⚠️ ВНИМАНИЕ: Найдено объектов без веса: {sum(unmarked_stats.values())}")
        print("Топ-20 комбинаций тегов, которые остались как unmarked (-1):")
        print("="*50)
        
        # Сортируем по частоте встречаемости
        sorted_stats = sorted(unmarked_stats.items(), key=lambda x: x[1], reverse=True)
        
        for i, (tags_str, count) in enumerate(sorted_stats[:20]):
            print(f"{i+1:2}. [{count:4} шт] | {tags_str}")
            
        print("\n💡 Совет: Добавьте обработку этих тегов в функцию get_weight_from_tags")
    else:
        print("\n✅ Все объекты успешно размечены!")

if __name__ == "__main__":
    main()