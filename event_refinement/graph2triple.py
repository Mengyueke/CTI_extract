"""抽取结果转为实体三元组形式"""
import os
import json
import re
from collections import defaultdict
import xxhash
import copy
    
def create_id_by_string(node_type, input_string):
    '''
    id 规范：实体类型-32位哈希值
    实体类型中的 “-” 和空格 “ ” 替换为 “_”
    实体类型和字符串都需要转换为小写
    '''
    node_type = node_type.lower().replace('-', '_').replace(' ', '_')
    input_string = input_string.lower().replace('-', ' ').replace('_', ' ')
    hash_value = xxhash.xxh32(input_string).hexdigest()
    return f'{node_type}-{hash_value}'

def merge_dicts_aggregate(d1: dict, d2: dict) -> dict:
    """
    聚合两个 dict：
      - 若 key 仅存在于一方，则直接使用该值；
      - 若 key 同时存在，则将两边的值聚合为一个扁平 list。
    值类型可为 str 或 list。
    """
    result = {}

    # 收集所有 key
    all_keys = set(d1.keys()) | set(d2.keys())

    for key in all_keys:
        v1 = d1.get(key)
        v2 = d2.get(key)

        if not v1:
            result[key] = v2
        elif not v2:
            result[key] = v1
        else:
            v1 = [v1] if not isinstance(v1, list) else v1
            v2 = [v2] if not isinstance(v2, list) else v2

            result[key] = v1 + v2

    return result

def extract_cve_ids(text) -> list:
    """
    从输入字符串中提取所有 CVE ID 并以列表返回。
    示例匹配：CVE-2024-12345、cve-1999-0001 等。
    """
    if isinstance(text,list):
        return text
    elif isinstance(text,str):
        pattern = re.compile(r'\bCVE-\d{4}-\d{4,}\b', re.IGNORECASE)
        matches = pattern.findall(text)
        return list(set(match.upper() for match in matches))
    else:
        return []

def simple_graph2triple(graph_dir:str,out_path:str):
    """
    简单将原始的抽取结果转为三元组格式
    
    Input：
    文件夹下应该为 {graph_dir}/{website}/{date_str}/{xxx}.json
    Todo：
    1. 维护一个graph.json,每次增量先跟原有事件去重
    2. 论元实体去重
    """
    # 读取所有数据源数据
    websites = [web for web in os.listdir(graph_dir) if os.path.isdir(os.path.join(graph_dir,web))]
    
    nodes_dict = defaultdict(dict)
    triples_dict = defaultdict(list)
    
    # 读取所有数据
    web_data = []
    for website in websites:
        # 读取文件夹
        website_dir = os.path.join(graph_dir,website)
        doc_record = [os.path.join(website_dir,record) for record in os.listdir(website_dir)]
        doc_record = [record_dir for record_dir in doc_record if os.path.isdir(record_dir)]
        
        # 读取数据
        for record_dir in doc_record:
            for file in os.listdir(record_dir):
                web_data.extend(json.load(open(os.path.join(record_dir,file))))
    
    # 将事件和论元保存为node
    for event in web_data:
        event["name"] = event.get("event_name","")
        event_node = {k:v for k,v in event.items() if k in ["date","event_type","name","source","summary"]}
        
        
        # 构建事件节点
        event_node["id"] = create_id_by_string("event","-".join([event_node["name"],*event_node["date"].split("-")[:2]]))
        nodes_dict["event"][event_node["id"]] = event_node
        
        event_node["arguments"] = []
        
        
        # 构建论元节点并添加与事件的关系
        for role in event["arguments"]:
            args = event["arguments"][role]
            if not isinstance(args,list):
                args = [args]
            for arg in args:
                if not isinstance(arg,dict):
                    continue
                
                for attr in arg:
                    if isinstance(arg[attr],str) and arg[attr] and attr != "description":
                        event_node["arguments"].append(arg[attr])
                # 保留原有id
                if "id" in arg:
                    arg["raw_id"] = arg["id"]
                
                # 添加id
                if cve_id := arg.get("cve_id",""):
                    arg["id"] = extract_cve_ids(cve_id)
                elif name := arg.get("name",""):
                    # 如果是产品要加上版本
                    if role != "affected_product":
                        arg["id"] = create_id_by_string(role,name)  
                    else:
                        version = arg.get("version","")
                        if isinstance(version,list):
                            version = "".join(version)
                        if not isinstance(version,str):
                            version = ""
                        arg["id"] = create_id_by_string(role,name+version) 
                        
                elif name := arg.get(role,""):
                    arg["id"] = create_id_by_string(role,name)
                else:
                    continue
                
                
                ids = [arg["id"]] if not isinstance(arg["id"],list) else arg["id"]
                
                # 多个id的分为不同的节点
                for arg_id in ids:
                    arg["id"] = arg_id
                    # 添加论元节点
                    nodes_dict[role][arg_id] = copy.deepcopy(arg)
                    # 添加三元组
                    triples_dict[str(("event",role,role))].append(
                        {'start_type': 'event',
                        'start_id': event_node["id"],
                        'end_type': role,
                        'end_id': arg_id,
                        'relation': role,
                        'desc': arg.get("description",""),
                        "source":event_node.get("source","")}
                    )
                    
    graph = {
        "nodes_dict":dict(nodes_dict),
        "triples_dict":dict(triples_dict)
    } 
    json.dump(graph,open(out_path,'w'),indent=4)
    print(f"Data saved to {out_path}!")
    
def graph2triple(graph_dir:str,out_path:str):
    """
    实体聚合
    
    Input：
    {graph_dir}/graph.json 
    Ouput：
    覆盖文件 {graph_dir}/graph.json 
    """
    # 读取所有数据源数据
    websites = [web for web in os.listdir(graph_dir) if os.path.isdir(os.path.join(graph_dir,web))]
    
    nodes_dict = defaultdict(dict)
    triples_dict = defaultdict(list)
    
    # 读取所有数据
    web_data = []
    for website in websites:
        # 读取文件夹
        website_dir = os.path.join(graph_dir,website)
        doc_record = [os.path.join(website_dir,record) for record in os.listdir(website_dir)]
        doc_record = [record_dir for record_dir in doc_record if os.path.isdir(record_dir)]
        
        # 读取数据
        for record_dir in doc_record:
            for file in os.listdir(record_dir):
                web_data.extend(json.load(open(os.path.join(record_dir,file))))
    
    # 将事件和论元保存为node
    for event in web_data:
        event["name"] = event.get("event_name","")
        event_node = {k:v for k,v in event.items() if k in ["date","event_type","name","source","summary"]}
        
        
        # 构建事件节点
        event_node["id"] = create_id_by_string("event","-".join([event_node["name"],*event_node["date"].split("-")[:2]]))
        nodes_dict["event"][event_node["id"]] = event_node
        
        event_node["arguments"] = []
        
        
        # 构建论元节点并添加与事件的关系
        for role in event["arguments"]:
            args = event["arguments"][role]
            if not isinstance(args,list):
                args = [args]
            for arg in args:
                if not isinstance(arg,dict):
                    continue
                
                for attr in arg:
                    if isinstance(arg[attr],str) and arg[attr] and attr != "description":
                        event_node["arguments"].append(arg[attr])
                # 保留原有id
                if "id" in arg:
                    arg["raw_id"] = arg["id"]
                
                # 添加id
                if cve_id := arg.get("cve_id",""):
                    arg["id"] = extract_cve_ids(cve_id)
                elif name := arg.get("name",""):
                    # 如果是产品要加上版本
                    if role != "affected_product":
                        arg["id"] = create_id_by_string(role,name)  
                    else:
                        version = arg.get("version","")
                        if isinstance(version,list):
                            version = "".join(version)
                        if not isinstance(version,str):
                            version = ""
                        arg["id"] = create_id_by_string(role,name+version) 
                        
                elif name := arg.get(role,""):
                    arg["id"] = create_id_by_string(role,name)
                else:
                    continue
                
                
                ids = [arg["id"]] if not isinstance(arg["id"],list) else arg["id"]
                
                # 多个id的分为不同的节点
                for arg_id in ids:
                    arg["id"] = arg_id
                    # 添加论元节点
                    nodes_dict[role][arg_id] = arg
                    # 添加三元组
                    triples_dict[str(("event",role,role))].append(
                        {'start_type': 'event',
                        'start_id': event_node["id"],
                        'end_type': role,
                        'end_id': arg_id,
                        'relation': role,
                        'desc': arg.get("description",""),
                        "source":event_node.get("source","")}
                    )
                    
    graph = {
        "nodes_dict":dict(nodes_dict),
        "triples_dict":dict(triples_dict)
    } 
    json.dump(graph,open(out_path,'w'),indent=4)
    print(f"Data saved to {out_path}!")
    