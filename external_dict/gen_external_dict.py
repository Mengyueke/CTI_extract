import os
import argparse
import pandas as pd
from collections import defaultdict
import json

def gen_external_dict(out_path:str):
    
    os.makedirs(out_path,exist_ok=True)
    
    mal_mapping = []
    actor_mappig = []
    
    # 处理malpedia
    malpedia_data = json.load(open("./event_graph/external_dict/malpedia/data.json"))
    
    for mal in malpedia_data["malware"]:
        # 获取所有别名
        common_name = malpedia_data["malware"][mal].get("common_name")
        all_names = [mal] if not common_name else [mal,common_name]
        all_names.extend(malpedia_data["malware"][mal].get("alt_names",[]))
        
        mal_mapping.append(all_names)
                    
    for actor in malpedia_data["actor"]:
        # 获取所有别名
        all_names = [actor]
        all_names.extend(malpedia_data["actor"][actor].get("meta",{}).get("synonyms",[]))
        
        actor_mappig.append(all_names)
    
    # 处理mitre
    mitre_files = [os.path.join("./event_graph/external_dict/mitre",file) for file in os.listdir("./event_graph/external_dict/mitre")]
    
    for file in mitre_files:
        actor_df = pd.read_excel(file, sheet_name='groups')
        mal_df = pd.read_excel(file, sheet_name='software')
        
        for idx, row in actor_df.iterrows():
            # 处理 name 列
            all_names = []
            name_cell = str(row.get('name', '')).strip()
            if name_cell:
                all_names.extend([n.strip() for n in name_cell.split(',') if n.strip()])

            # 处理 associated groups 列
            assoc_cell = str(row.get('associated groups', '')).strip()
            if assoc_cell == "nan":
                continue
            if assoc_cell:
                all_names.extend([g.strip() for g in assoc_cell.split(',') if g.strip()])
            actor_mappig.append(all_names)
            
        for idx, row in mal_df.iterrows():
            # 处理 name 列
            all_names = []
            name_cell = str(row.get('name', '')).strip()
            if name_cell:
                all_names.extend([n.strip() for n in name_cell.split(',') if n.strip()])

            # 处理 associated groups 列
            assoc_cell = str(row.get('aliases', '')).strip()
            if assoc_cell == "nan":
                continue
            if assoc_cell:
                all_names.extend([g.strip() for g in assoc_cell.split(',') if g.strip()])
            
            mal_mapping.append(all_names)
            
    mal_mapping = [group for group in mal_mapping if len(group)>1]
    actor_mappig = [group for group in actor_mappig if len(group)>1]
    json.dump({"tool":mal_mapping,"threat_actor":actor_mappig},open(os.path.join(out_path,"external_dict.json"),"w"),indent=2)    
    return mal_mapping,actor_mappig


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--out_path',default='./event_graph/data/external_dict')
    args = parser.parse_args()
    gen_external_dict(args.out_path)
    
    