import xml.etree.ElementTree as ET
from collections import defaultdict

def analyze_osm(filepath):
    tree = ET.parse(filepath)
    root = tree.getroot()
    
    tag_keys = defaultdict(int)
    tag_combinations = defaultdict(int)
    
    print(f"Анализ файла {filepath}...")
    
    for elem in root.iter():
        if elem.tag == 'tag':
            k = elem.get('k')
            v = elem.get('v')
            if k and v:
                tag_keys[k] += 1
                tag_combinations[f"{k}={v}"] += 1
                
    print("\n--- ТОП-20 КЛЮЧЕЙ (k) ---")
    for k, count in sorted(tag_keys.items(), key=lambda x: x[1], reverse=True)[:20]:
        print(f"{count:6} | {k}")
        
    print("\n--- ТОП-30 КОМБИНАЦИЙ (k=v) ---")
    for kv, count in sorted(tag_combinations.items(), key=lambda x: x[1], reverse=True)[:30]:
        print(f"{count:6} | {kv}")

if __name__ == "__main__":
    # Укажи имя своего файла
    analyze_osm("map_res_2.osm")