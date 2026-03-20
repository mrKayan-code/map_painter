import json
import numpy as np
from PIL import Image
import sys
from collections import Counter

class CampusMapLabeler:
    def __init__(self, cell_size=8):
        self.cell_size = cell_size
        self.weights = {
            'water': 9999999,
            'fence': 999999,
            'building': 1000,
            'grass': 500,
            'road': 100,
            'walk': 1,
            'unmarked': -1
        }
    
    def load_image(self, image_path):
        img = Image.open(image_path).convert('RGB')
        return np.array(img)
    
    def get_cell_stats(self, image, row, col):
        """Получаем детальную статистику по клетке"""
        y1 = row * self.cell_size
        y2 = min((row + 1) * self.cell_size, image.shape[0])
        x1 = col * self.cell_size
        x2 = min((col + 1) * self.cell_size, image.shape[1])
        
        cell = image[y1:y2, x1:x2]
        pixels = cell.reshape(-1, 3)
        
        # Считаем гистограмму цветов
        color_counts = Counter()
        for pixel in pixels:
            # Округляем цвета для группировки (шаг 30)
            rounded = tuple((pixel // 30) * 30)
            color_counts[rounded] += 1
        
        # Находим доминирующие цвета (топ 5)
        top_colors = color_counts.most_common(5)
        
        # Средний цвет
        avg_color = np.mean(pixels, axis=0)
        
        return {
            'avg': avg_color,
            'top_colors': top_colors,
            'total_pixels': len(pixels),
            'color_diversity': len(color_counts)
        }
    
    def is_water(self, stats):
        """Вода - ярко-голубой/синий цвет"""
        r, g, b = stats['avg']
        
        # Проверяем средний цвет
        if b > 180 and g > 140 and r < 120:
            return True
        
        # Проверяем топ цвета
        for color, count in stats['top_colors']:
            cr, cg, cb = color
            if cb > 150 and cg > 120 and cr < 100:
                if count > stats['total_pixels'] * 0.3:  # Хотя бы 30% пикселей
                    return True
        
        return False
    
    def is_grass(self, stats):
        """Газон - зеленый цвет (разных оттенков)"""
        r, g, b = stats['avg']
        
        # Зеленый должен быть доминирующим
        if g > r + 20 and g > b + 20:
            # Разные оттенки зеленого
            if 100 < g < 240:  # От темно-зеленого до светло-зеленого
                return True
        
        # Проверяем топ цвета
        green_pixels = 0
        for color, count in stats['top_colors']:
            cr, cg, cb = color
            if cg > cr + 20 and cg > cb + 20:  # Зеленый преобладает
                green_pixels += count
        
        if green_pixels > stats['total_pixels'] * 0.4:  # 40% зеленых пикселей
            return True
        
        return False
    
    def is_building(self, stats):
        """Здания - серые/белые/светло-коричневые"""
        r, g, b = stats['avg']
        
        # Серый цвет (все компоненты близки)
        if abs(r - g) < 25 and abs(g - b) < 25:
            if 160 < r < 240:  # Светло-серый (здания)
                return True
        
        # Проверяем топ цвета
        for color, count in stats['top_colors']:
            cr, cg, cb = color
            if abs(cr - cg) < 30 and abs(cg - cb) < 30:
                if 150 < cr < 240:  # Светло-серый
                    if count > stats['total_pixels'] * 0.3:
                        return True
        
        return False
    
    def is_road(self, stats):
        """Дороги - белые/светло-серые/оранжевые/желтые"""
        r, g, b = stats['avg']
        
        # Оранжевая/желтая дорога (проспект Ленина)
        if r > 200 and g > 150 and b < 100:
            return True
        
        # Белая/очень светло-серая дорога
        if abs(r - g) < 20 and abs(g - b) < 20:
            if r > 230:  # Почти белый
                return True
        
        # Проверяем топ цвета
        for color, count in stats['top_colors']:
            cr, cg, cb = color
            
            # Оранжевый/желтый
            if cr > 180 and cg > 140 and cb < 100:
                if count > stats['total_pixels'] * 0.2:
                    return True
            
            # Белый
            if cr > 240 and cg > 240 and cb > 240:
                if count > stats['total_pixels'] * 0.25:
                    return True
        
        return False
    
    def is_walk(self, stats):
        """Тропинки - тонкие белые/светлые линии на зеленом фоне"""
        r, g, b = stats['avg']
        
        # Очень светлый цвет
        if r > 240 and g > 240 and b > 240:
            # Проверяем, есть ли зеленый в соседях (контекст парка)
            for color, count in stats['top_colors']:
                cr, cg, cb = color
                if cg > cr and cg > cb:  # Зеленый присутствует
                    return True
        
        return False
    
    def classify_cell(self, stats):
        """Классификация с приоритетами"""
        # Приоритет 1: Вода (самый однозначный цвет)
        if self.is_water(stats):
            return self.weights['water']
        
        # Приоритет 2: Газон (зеленый)
        if self.is_grass(stats):
            return self.weights['grass']
        
        # Приоритет 3: Здания (серые)
        if self.is_building(stats):
            return self.weights['building']
        
        # Приоритет 4: Дороги (белые/оранжевые)
        if self.is_road(stats):
            return self.weights['road']
        
        # Приоритет 5: Тропинки
        if self.is_walk(stats):
            return self.weights['walk']
        
        return self.weights['unmarked']
    
    def create_matrix(self, image):
        rows = (image.shape[0] + self.cell_size - 1) // self.cell_size
        cols = (image.shape[1] + self.cell_size - 1) // self.cell_size
        
        matrix = []
        stats_counter = Counter()
        
        print(f"📊 Разметка карты: {rows}x{cols} клеток...")
        print(f"📐 Размер изображения: {image.shape[1]}x{image.shape[0]}px")
        print(f"📏 Размер клетки: {self.cell_size}px\n")
        
        for row in range(rows):
            matrix_row = []
            for col in range(cols):
                cell_stats = self.get_cell_stats(image, row, col)
                weight = self.classify_cell(cell_stats)
                matrix_row.append(weight)
                stats_counter[weight] += 1
            matrix.append(matrix_row)
            
            if (row + 1) % 20 == 0:
                progress = (row + 1) / rows * 100
                print(f"  Прогресс: {progress:.1f}% ({row + 1}/{rows} строк)")
        
        return matrix, stats_counter
    
    def save_json(self, matrix, image_path, output_path, stats):
        data = {
            "matrix": matrix,
            "config": {
                "cellSize": self.cell_size,
                "rows": len(matrix),
                "cols": len(matrix[0]) if matrix else 0,
                "sourceImage": image_path,
                "statistics": {str(k): v for k, v in stats.items()}
            }
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
        
        print(f"\n✅ Разметка сохранена в: {output_path}")
        
        # Красивая статистика
        weight_names = {
            9999999: '💧 ВОДА',
            999999: '🚧 ОГРАДА',
            1000: '🏢 ЗДАНИЯ',
            500: '🌳 ГАЗОН',
            100: '🛣️ ДОРОГИ',
            1: '🚶 ТРОПИНКИ',
            -1: '⬜ НЕ РАЗМЕЧЕНО'
        }
        
        total_cells = sum(stats.values())
        print("\n📈 СТАТИСТИКА РАЗМЕТКИ:")
        print("=" * 60)
        
        for weight in [9999999, 999999, 1000, 500, 100, 1, 0]:
            count = stats.get(weight, 0)
            if count > 0:
                name = weight_names.get(weight, f'Вес {weight}')
                percentage = (count / total_cells) * 100
                bar = '█' * int(percentage / 2) + '░' * (50 - int(percentage / 2))
                print(f"{name:15} ({weight:7}): {count:5} клеток ({percentage:5.1f}%)")
                print(f"                 {bar}")
        
        print("=" * 60)
    
    def process(self, image_path, output_path):
        print("=" * 60)
        print("🗺️  АВТОМАТИЧЕСКАЯ РАЗМЕТКА КАРТЫ КАМПУСА v2.0")
        print("=" * 60)
        print(f"📁 Изображение: {image_path}\n")
        
        image = self.load_image(image_path)
        matrix, stats = self.create_matrix(image)
        self.save_json(matrix, image_path, output_path, stats)
        
        print("\n✅ ГОТОВО!")
        print("=" * 60)

def main():
    if len(sys.argv) < 3:
        print("Использование: python map_labeler_v2.py <карта.png> <выход.json> [размер_клетки]")
        print("Пример: python map_labeler_v2.py campus_map.png map_matrix.json 8")
        sys.exit(1)
    
    image_path = sys.argv[1]
    output_path = sys.argv[2]
    cell_size = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    
    labeler = CampusMapLabeler(cell_size=cell_size)
    labeler.process(image_path, output_path)

if __name__ == "__main__":
    main()