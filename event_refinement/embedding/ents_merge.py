"""实体聚类统一节点生成"""
import os
os.system("export VLLM_LOGGING_LEVEL=ERROR")
import json
from transformers import AutoTokenizer
import torch
import gc,ray
from vllm import LLM, SamplingParams
from .ents_merge_prompts import ents_merge_prompts
from collections import defaultdict
import re
import xxhash

# for bug
import torch._dynamo
torch._dynamo.config.suppress_errors = True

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

class LLMEntityMerge():
    def __init__(self,model_path='/data1/mengyueke/Qwen3-8B') -> None:
        self.llm = None
        self.llm = LLM(
            model_path,
            max_model_len=8192,
            tensor_parallel_size=torch.cuda.device_count(),
            gpu_memory_utilization=0.8,
            )
        self.sampling_params = SamplingParams(temperature=0, top_p=0.95 ,max_tokens=10000)
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        self.decoder = json.JSONDecoder()
        return 
    
    def __del__(self):
        """清除所有显存占用"""
        if not self.llm:
            return 
        del self.llm.llm_engine.model_executor.driver_worker
        del self.llm
        torch.distributed.destroy_process_group()
        gc.collect()
        torch.cuda.empty_cache()
        ray.shutdown()
    
    def __get_response(self,messages):
        # 保证不超过最大长度
        prompts = []
        max_len = int(self.llm.llm_engine.model_config.max_model_len*0.9)
        
        for message in messages:
            prompt = self.tokenizer.apply_chat_template(
                message,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False
            )
            # 按 token 截断
            token_ids = self.tokenizer(prompt)["input_ids"]
            if len(token_ids) > max_len:
                print(f"[WARN] prompt too long ({len(token_ids)} tokens), truncating...")
                token_ids = token_ids[:max_len] 
                token_ids.append(self.tokenizer.eos_token_id)

                # 解码回字符串
                prompt = self.tokenizer.decode(token_ids, skip_special_tokens=False)
            
            prompts.append(prompt)
        
        # print(prompts[1])
        outputs = self.llm.generate(prompts,self.sampling_params)
        responses = [output.outputs[0].text for output in outputs]
        return responses

    def __load_res(self,res):
        if not isinstance(res,list):
            res = [res]
        # 使用正则表达式匹配第一个 JSON 字典
        json_res = []
        for text in res:
            try:
                text = re.sub(r"<think>[\s\S]*?</think>","",text)
                start_index = text.find('{')
                end_index = text.rfind('}')

                if start_index == -1 or end_index == -1:
                    json_res.append({})
                    continue 
                json_str = text[start_index:end_index + 1]
                json_dict, _ = self.decoder.raw_decode(json_str)
                json_res.append(json_dict)
            except Exception as e:
                print(e)
                json_res.append({})
        return json_res

    def __get_name(self,ent,role):
        """获取实体名称，优先匹配name，否则用role"""
        ent_name = ent.get("name","")
        if ent_name:
            return ent_name
        ent_name = ent.get(role,"")
        return ent_name        
        
    
    def __call__(self,role,clusters):
        # 保留size大于1的cluster
        clusters = [cluster for cluster in clusters if cluster.get("size",1) > 1]
        
        # 生成输入
        input_items = []
        for cluster in clusters:
            nodes = []
            for cluster_item in cluster["member_ids"]:
                nodes.append({k:v for k,v in cluster_item["node"].items() if k != "id"})
            input_items.append({
                "cluster":nodes,
                "aliases_list":cluster["aliases_list"]
            })
        
        contents = [
            ents_merge_prompts.content.format(cluster=cluster) for cluster in input_items
        ]
        
        messages = [
            [{"role":"system","content":ents_merge_prompts.system_prompt},{"role":"user","content":content}] for content in contents
        ]
        # 获取模型回复
        
        res = self.__get_response(messages)
        json_res = self.__load_res(res)
        
        # 获取聚合mapping
        ents_mapping = {}
        merged_ents = {}
        for i,(cluster,merged_ent) in enumerate(zip(clusters,json_res)):
            merged_name = self.__get_name(merged_ent,role)
            if not merged_ent or not merged_name:
                continue
            merged_ent["id"] = create_id_by_string(role,merged_name)
            merged_ents[merged_ent["id"]] = merged_ent
            for node in cluster["member_ids"]:
                if node["id"] != merged_ent["id"]:
                    ents_mapping[node["id"]] = merged_ent["id"]
            
        return merged_ents,ents_mapping
    

def run_ents_merge(graph_path: str,clusters_path:str,out_path:str):
    """
    合并所有 clusters，生成新的聚合节点。
    如果模型判断无法聚合，则保留原 cluster 中的所有节点。
    最终结果将保存在 merge.json 文件中。
    """
    # 读取 graph.json 和 clusters.json
    with open(graph_path, "r", encoding="utf-8") as f:
        graph_data = json.load(f)
    with open(clusters_path, "r", encoding="utf-8") as f:
        clusters_data = json.load(f)

    # 原始实体和三元组
    nodes_dict = graph_data.get("nodes_dict", {})
    triples_dict = graph_data.get("triples_dict", {})
    clusters = clusters_data.get("roles", [])

    # 聚合后三元组（实体原地更新）
    merged_triples_dict = defaultdict(list)
    
    # 聚合后的实体列表和映射
    merged_ents,ents_mapping = {},{}
    # 实例化聚合模型
    merger = LLMEntityMerge()

    # 分别处理每个role
    for role_data in clusters:
        role = role_data["role"]
        if role not in nodes_dict:
            print(f"  - 跳过没有原始节点数据的 role: {role}")
            continue

        clusters_in_role = role_data["clusters"]

        print(f"  - 正在处理 role: {role}, 共有 {len(clusters_in_role)} 个 cluster")


        # 调用 LLMEntityMerge 聚合 clusters
        role_merged_ents,role_ents_mapping = merger(role,clusters_in_role)

        nodes_dict[role].update(role_merged_ents)
        ents_mapping.update(role_ents_mapping)
        
        # 为聚合前后的实体添加similar_to关系
        for s_id,t_id in role_ents_mapping.items():
            merged_triples_dict[str((role,role,"similar_to"))].append(
                { 
                'start_type':role,
                'start_id':s_id,
                'end_type': role,
                'end_id':t_id,
                'relation': "similar_to"
                }
            )
        
    
    # 更新triple_map
    for triple_type in triples_dict:
        merged_triples_dict[triple_type] = []
        for triple in triples_dict[triple_type]:
            merged_triple = triple.copy()
            merged_triple["start_id"] = ents_mapping.get(triple["start_id"],triple["start_id"])
            merged_triple["end_id"] = ents_mapping.get(triple["end_id"],triple["end_id"])
            merged_triples_dict[triple_type].append(merged_triple)
    
        
    # 将合并后的结果保存为 merge.json
    merge_file_path = out_path
    with open(merge_file_path, "w", encoding="utf-8") as f:
        json.dump({"nodes_dict": nodes_dict,"triples_dict":merged_triples_dict}, f, indent=4)

    print(f"[OK] 合并结果已保存至 {merge_file_path}")


