"""事件关系抽取"""
import os
import json
from transformers import AutoTokenizer
import torch
import gc,ray
from vllm import LLM, SamplingParams
import re
from tqdm import tqdm
import math
from datetime import datetime
from collections import defaultdict
import numpy as np
import chromadb

from .event_rel_prompts import predifine_prompt, open_prompt
from .time_dealer import normalize_time

# for bug
import torch._dynamo
torch._dynamo.config.suppress_errors = True
# =========================
# 超参数配置（按需调整）
# =========================
TOPK_SUMMARY = 50               # 摘要通道每个事件召回多少邻居
MAX_CANDIDATES_PER_EVENT = 50   # 每个事件最终保留的候选对数量上限

W_SUMMARY = 0.7                 # 语义组合中摘要权重
W_ARGS = 0.3                    # 语义组合中论元权重
SEM_THRESHOLD = 0.5            # 语义门槛：S_sem < 这个值直接丢弃

T_WINDOW_DAYS = 180             # 时间窗口（天），超过视为时间无关
TAU_DAYS = 30                   # 时间相似度衰减尺度

ALPHA = 0.6                     # 综合分数：Score = α*S_sem + β*S_time + γ*S_sem*S_time
BETA = 0.1
GAMMA = 0.3
SCORE_THRESHOLD = 0.7          # 综合分数阈值

class EventRelExtractor():
    def __init__(self,model_path='/data1/mengyueke/Qwen3-8B') -> None:
        self.llm = None
        self.llm = LLM(
            model_path,
            max_model_len=32768,
            tensor_parallel_size=torch.cuda.device_count(),
            gpu_memory_utilization=0.8,
            )
        self.sampling_params = SamplingParams(temperature=0, top_p=0.95 ,max_tokens=10000)
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
    
    # def __del__(self):
    #     """清除所有显存占用"""
    #     if not self.llm:
    #         return 
    #     del self.llm.llm_engine.model_executor.driver_worker
    #     del self.llm
    #     torch.distributed.destroy_process_group()
    #     gc.collect()
    #     torch.cuda.empty_cache()
    #     ray.shutdown()
    
    def __get_response(self,messages,use_tqdm=True):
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
        outputs = self.llm.generate(prompts,self.sampling_params,use_tqdm=use_tqdm)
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
                json_dict = json.loads(json_str)
                json_res.append(json_dict)
            except Exception as e:
                print(e)
                json_res.append({})
        return json_res

    def extract_predefine(self, events, event_pairs):
        """
        分别抽取预定义的关系
        """
        # 生成messages
        messages = []
        input_events = []
        for event_pair in event_pairs:
            event_a = events.get(event_pair["event1"],{})
            event_b = events.get(event_pair["event2"],{})
            for rel_type,prompt in predifine_prompt.prompts.items():
                content = prompt["content"].format(
                    event_a_name=event_a["name"],
                    event_a_sum=event_a["summary"],
                    event_a_args=event_a["arguments"],
                    event_a_date=event_a["date"],
                    
                    event_b_name=event_b["name"],
                    event_b_sum=event_b["summary"],
                    event_b_args=event_b["arguments"],
                    event_b_date=event_b["date"],
                    
                    sim_summary=event_pair["sim_summary"],
                    sim_args=event_pair["sim_args"],
                    sim_time=event_pair["sim_time"]
                )
                message = [
                    {"role":"system","content":prompt["sys_prompt"]},{"role":"user","content":content}
                ]
                messages.append(message)
                input_events.append((event_pair["event1"],event_pair["event2"]))
        
        # 获得回复
        res = self.__get_response(messages)
        json_res = self.__load_res(res)
        if len(json_res) != len(res):
            raise ValueError(f"json_res length {len(json_res)} != res length {len(res)}")
        
        # 解析回复获得对应关系
        event_rels = []
        res_check = []
        for (event_a,event_b),event_rel in zip(input_events,json_res):
            rel = event_rel.get("relation_type","")
            # 用于观察
            res_check.append(
                {
                    "event_a":events.get(event_a,{}),
                    "event_b":events.get(event_b,{}),
                    "relation":event_rel
                }
            )
            if not rel or "no_" in rel.lower():
                continue
            rel = rel.split('_')
            if len(rel) == 1:
                event_rels.append({
                    "start_type":"event",
                    "start_id":event_a,
                    "end_type":"event",
                    "end_id":event_b,
                    "relation": "_".join(rel)
                })
                event_rels.append({
                    "start_type":"event",
                    "start_id":event_b,
                    "end_type":"event",
                    "end_id":event_a,
                    "relation": "_".join(rel)
                })
            elif len(rel)==3:
                if "a" in rel[0].lower():
                    event_rels.append({
                        "start_type":"event",
                        "start_id":event_a,
                        "end_type":"event",
                        "end_id":event_b,
                        "relation": rel[1]
                        })
                elif "b" in rel[0].lower():
                    event_rels.append({
                        "start_type":"event",
                        "start_id":event_b,
                        "end_type":"event",
                        "end_id":event_a,
                        "relation": rel[1]
                        })
        return event_rels,res_check
    
    def extract_open(self, events, event_pairs):
        """
        每个事件对只进行一次抽取
        """
        # 生成messages
        messages = []
        input_events = []
        for event_pair in event_pairs:
            event_a = events.get(event_pair["event1"],{})
            event_b = events.get(event_pair["event2"],{})

            content = open_prompt.content.format(
                event_a_name=event_a["name"],
                event_a_sum=event_a["summary"],
                event_a_args=event_a["arguments"],
                event_a_date=event_a["date"],
                
                event_b_name=event_b["name"],
                event_b_sum=event_b["summary"],
                event_b_args=event_b["arguments"],
                event_b_date=event_b["date"],
                
                sim_summary=event_pair["sim_summary"],
                sim_args=event_pair["sim_args"],
                sim_time=event_pair["sim_time"]
            )
            message = [
                {"role":"system","content":open_prompt.sys_prompt},{"role":"user","content":content}
            ]
            messages.append(message)
            input_events.append((event_pair["event1"],event_pair["event2"]))
        
        # 获得回复
        res = self.__get_response(messages)
        json_res = self.__load_res(res)
        if len(json_res) != len(res):
            raise ValueError(f"json_res length {len(json_res)} != res length {len(res)}")
        
        # 解析回复获得对应关系
        event_rels = []
        res_check = []
        for (event_a,event_b),event_rel in zip(input_events,json_res):
            rel = event_rel.get("relation_type","")
            direct = event_rel.get("direction","")
            # --------用于观察---------
            res_check.append(
                {
                    "event_a":events.get(event_a,{}),
                    "event_b":events.get(event_b,{}),
                    "relation":event_rel
                }
            )
            # --------用于观察---------
            if rel == "none":
                continue
            if direct.lower().startswith("a"):
                event_rels.append({
                    "start_type":"event",
                    "start_id":event_a,
                    "end_type":"event",
                    "end_id":event_b,
                    "relation": rel
                })
            elif direct.lower().startswith("b"):
                event_rels.append({
                    "start_type":"event",
                    "start_id":event_b,
                    "end_type":"event",
                    "end_id":event_a,
                    "relation": rel
                })
            else:
                event_rels.append({
                    "start_type":"event",
                    "start_id":event_b,
                    "end_type":"event",
                    "end_id":event_a,
                    "relation": rel
                })
                event_rels.append({
                    "start_type":"event",
                    "start_id":event_a,
                    "end_type":"event",
                    "end_id":event_b,
                    "relation": rel
                })
        return event_rels,res_check
            
# =========================
# 工具函数
# =========================


def parse_date(date_str: str):
    """
    解析 yyyy-mm-dd，其中月/日可以为 0 表示未知：
    - 2015-0-0  -> 2015-01-01
    - 2021-09-0 -> 2021-09-01
    """
    if not date_str:
        return None
    s = str(date_str).strip()
    if not s:
        return None

    parts = s.split("-")
    if len(parts) != 3:
        return None

    try:
        y = int(parts[0])
        m = int(parts[1])
        d = int(parts[2])
    except ValueError:
        return None

    if y <= 0:
        return None
    if m <= 0:
        m = 1
    if d <= 0:
        d = 1

    try:
        return datetime(y, m, d)
    except ValueError:
        return None

def time_similarity(t1: datetime | None,
                    t2: datetime | None,
                    window_days: int = T_WINDOW_DAYS,
                    tau_days: int = TAU_DAYS) -> float:
    """根据时间差计算 S_time ∈ [0,1]。"""
    if t1 is None or t2 is None:
        return 0.0
    delta_days = abs((t1 - t2).days)
    if delta_days > window_days:
        return 0.0
    return math.exp(-delta_days / tau_days)

def cos_to_sim(cos_val: float) -> float:
    """
    把 [-1,1] 的 cos 映射到 [0,1]。
    简化：cos <= 0 则 0，cos > 0 直接用。
    """
    if cos_val <= 0:
        return 0.0
    return float(cos_val)

def load_graph(graph_path: str):
    """读取 graph.json，并抽取 event 节点、时间等信息。"""
    with open(graph_path, "r", encoding="utf-8") as f:
        graph = json.load(f)

    nodes_dict = graph.get("nodes_dict", {})
    events_dict = nodes_dict.get("event", {})
    if not events_dict:
        raise ValueError("graph.json 中未找到 'event' 节点信息")

    event_times = {}
    for eid, ent in events_dict.items():
        t_str = ent.get("date")
        event_times[eid] = parse_date(t_str)

    event_ids = list(events_dict.keys())
    triples_dict = graph.get("triples_dict", {})

    return graph, events_dict, event_times, event_ids, triples_dict

def build_event_arg_indices(triples_dict: dict):
    """
    从 triples_dict 构建：
      - event_args[event_id][role] = [arg_id,...]
      - arg_to_events[role][arg_id] = [event_id,...]
    """
    event_args = defaultdict(lambda: defaultdict(list))
    arg_to_events = defaultdict(lambda: defaultdict(list))

    for triple_type, triples in triples_dict.items():
        for tri in triples:
            src_role = tri.get("start_type")
            dst_role = tri.get("end_type")
            src_id = tri.get("start_id")
            dst_id = tri.get("end_id")

            # event 在 src
            if src_role == "event":
                event_id = src_id
                role = dst_role
                arg_id = dst_id
                event_args[event_id][role].append(arg_id)
                arg_to_events[role][arg_id].append(event_id)

            # event 在 dst
            if dst_role == "event":
                event_id = dst_id
                role = src_role
                arg_id = src_id
                event_args[event_id][role].append(arg_id)
                arg_to_events[role][arg_id].append(event_id)

    return event_args, arg_to_events

def get_event_embedding(eid: str,
                        event_coll,
                        cache: dict) -> np.ndarray:
    """从 Chroma 的 event collection 里取事件 embedding，并做缓存。"""
    if eid in cache:
        return cache[eid]
    res = event_coll.get(ids=[eid], include=["embeddings"])
    emb_list = res.get("embeddings")
    if emb_list is None or len(emb_list) == 0:
        raise ValueError(f"在 'event' collection 中找不到 id={eid} 的向量")
    emb = np.array(emb_list[0], dtype="float32")
    cache[eid] = emb
    return emb

def summary_neighbors(eid: str,
                      event_coll,
                      emb_cache: dict,
                      topk: int = TOPK_SUMMARY) -> dict:
    """
    基于摘要 embedding，在 event collection 中召回相似事件：
    返回 {other_id: sim_summary}，sim_summary ∈ [0,1]
    """
    emb = get_event_embedding(eid, event_coll, emb_cache)
    res = event_coll.query(
        query_embeddings=[emb.tolist()],
        n_results=topk,
        include=["distances"],
    )
    ids = res.get("ids", [[]])[0]
    dists = res.get("distances", [[]])[0]

    neighbors = {}
    for other_id, dist in zip(ids, dists):
        if other_id == eid:
            continue
        cos_val = 1.0 - float(dist)  # cosine 距离 -> cos
        sim = cos_to_sim(cos_val)
        if sim <= 0.0:
            continue
        neighbors[other_id] = max(neighbors.get(other_id, 0.0), sim)
    return neighbors

def args_similarity_binary(e1: str,
                           e2: str,
                           event_args: dict) -> float:
    """
    简化版论元相似度：
    - 若两个事件在任意角色下共享至少一个论元 id，则 sim_args=1，否则 0。
    """
    roles1 = event_args.get(e1, {})
    roles2 = event_args.get(e2, {})
    if not roles1 or not roles2:
        return 0.0

    for role, args1 in roles1.items():
        args2 = roles2.get(role)
        if not args2:
            continue
        if set(args1) & set(args2):
            return 1.0
    return 0.0

def compute_semantic_score(s_sum: float,
                           s_args: float,
                           w_summary: float = W_SUMMARY,
                           w_args: float = W_ARGS) -> float:
    """
    语义得分：
    - 如果有论元命中：用摘要 + 论元加权平均；
    - 否则只用摘要相似度。
    """
    if s_args > 0.0:
        return (w_summary * s_sum + w_args * 1.0) / (w_summary + w_args)
    return s_sum

def compute_final_score(s_sem: float,
                        s_time: float,
                        alpha: float = ALPHA,
                        beta: float = BETA,
                        gamma: float = GAMMA) -> float:
    """
    综合得分：
    Score = α*S_sem + β*S_time + γ*S_sem*S_time，并裁剪到 [0,1]。
    """
    score = alpha * s_sem + beta * s_time + gamma * s_sem * s_time
    return max(0.0, min(1.0, score))


# =========================
# 主函数
# =========================

def run_event_time_dealer(graph_path:str,out_path:str):
    """根据报告时间和抽取的事件时间，为事件生成正确的发生时间"""
    # 读取 merge.json
    graph = json.load(open(graph_path))
    # 实体关系列表
    nodes_dict = graph["nodes_dict"]
    triples_dict = graph["triples_dict"]
    
    events = nodes_dict["event"]
    
    # 解析事件发生时间
    event2time = {}
    for time_record in triples_dict["('event', 'time', 'time')"]:
        if time_record["start_id"] in event2time:
            continue
        event_time = nodes_dict["time"].get(time_record["end_id"],{}).get("time","")
        if not event_time:
            continue
        event2time[time_record["start_id"]] = event_time
    
    print("Normalizing Event Time...")
    for event_id,event in tqdm(events.items()):
        event["report_date"] = event["date"]
        if event_id not in event2time:
            continue
        event_date = event2time[event_id]
        parsed_date = normalize_time(event["report_date"],event_date)
        if parsed_date:
            event["date"] = parsed_date
    
    json.dump(graph,open(out_path,'w'),indent=4)

def event_rel_recall(graph_path: str, db_dir: str, out_path: str):
    """
    综合摘要相似度、论元共享情况与时间相似度，
    为每个事件召回一批疑似有关系的事件对，并输出到 JSON。
    """

    # 1. 读取 graph，解析 event 与时间
    graph, events_dict, event_times, event_ids, triples_dict = load_graph(graph_path)

    # 2. 从 triples_dict 构建 事件-论元 索引
    event_args, arg_to_events = build_event_arg_indices(triples_dict)

    # 3. 连接 Chroma（只用 event collection）
    client = chromadb.PersistentClient(path=db_dir)
    event_coll = client.get_collection("event")
    emb_cache: dict[str, np.ndarray] = {}

    results = []
    seen_pairs = set()  # (min(e1,e2), max(e1,e2)) 去重
    
    print("Recalling event pairs...")
    for idx, eid in tqdm(enumerate(event_ids)):

        # 摘要通道候选：{other_id: sim_summary}
        summary_cands = summary_neighbors(eid, event_coll, emb_cache, TOPK_SUMMARY)

        # 论元通道候选：所有共享任意论元的事件
        arg_cands = set()
        for role, arg_ids in event_args.get(eid, {}).items():
            for arg_id in arg_ids:
                for ev2 in arg_to_events[role].get(arg_id, []):
                    if ev2 != eid:
                        arg_cands.add(ev2)

        # 语义候选集合：摘要 ∪ 共享论元
        semantic_candidates = set(summary_cands.keys()) | arg_cands

        # 如果语义候选过多，先按摘要相似度粗截一刀
        if len(semantic_candidates) > MAX_CANDIDATES_PER_EVENT * 2:
            sorted_cands = sorted(
                semantic_candidates,
                key=lambda x: summary_cands.get(x, 0.0),
                reverse=True
            )
            semantic_candidates = set(sorted_cands[:MAX_CANDIDATES_PER_EVENT * 2])

        t1 = event_times.get(eid)
        scored_for_this_event = []

        for e2 in semantic_candidates:
            key = tuple(sorted((eid, e2)))
            if key in seen_pairs:
                continue

            s_sum = summary_cands.get(e2, 0.0)
            s_args = args_similarity_binary(eid, e2, event_args)
            s_sem = compute_semantic_score(s_sum, s_args, W_SUMMARY, W_ARGS)

            # 语义门控
            if s_sem < SEM_THRESHOLD:
                continue

            s_time = time_similarity(t1, event_times.get(e2),
                                     window_days=T_WINDOW_DAYS,
                                     tau_days=TAU_DAYS)
            score = compute_final_score(s_sem, s_time,
                                        alpha=ALPHA, beta=BETA, gamma=GAMMA)

            if score < SCORE_THRESHOLD:
                continue

            seen_pairs.add(key)
            scored_for_this_event.append((e2, score, s_sum, s_args, s_time))

        # 每个事件最多保留 N 个候选
        scored_for_this_event.sort(key=lambda x: x[1], reverse=True)
        scored_for_this_event = scored_for_this_event[:MAX_CANDIDATES_PER_EVENT]

        for e2, score, s_sum, s_args, s_time in scored_for_this_event:
            results.append({
                "event1": eid,
                "event2": e2,
                "score": score,
                "sim_summary": s_sum,
                "sim_args": s_args,
                "sim_time": s_time
            })

    # 4. 写结果
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"event_pairs": results}, f, ensure_ascii=False, indent=2)
        
def event_rel_filter(graph_path:str,candidates_path:str,out_path:str):
    # 读取数据
    graph = json.load(open(graph_path))
    event_pairs = json.load(open(candidates_path)).get("event_pairs")
    
    nodes_dict,triples_dict = graph["nodes_dict"],graph["triples_dict"]
    
    # 生成事件列表
    event2arg = defaultdict(lambda : defaultdict(list))
    
    for tri_type in triples_dict:
        for tri in triples_dict[tri_type]:
            if tri["start_type"] != "event":
                continue
            event_arg = nodes_dict[tri["end_type"]].get(tri["end_id"])
            event_arg = {k:v for k,v in event_arg.items() if k not in ["cve_id","description"]}
            event2arg[tri["start_id"]][tri["end_type"]].append(event_arg)
    events = {}
    for e_id,event in nodes_dict["event"].items():
        e_type = event["event_type"]
        e_name = event["name"]
        e_sum = event["summary"]
        e_date = event["date"]
        source = event["source"]
        args = dict(event2arg[e_id])
        
        events[e_id] = {
            "event_type":e_type,
            "name":e_name,
            "summary":e_sum,
            "date":e_date,
            "source":source,
            "arguments":args
        }
    
    # 加载模型
    extractor = EventRelExtractor()
    
    # 过滤事件对
    # event_rels,res_check = extractor.extract_predefine(events=events,event_pairs=event_pairs)
    event_rels,res_check = extractor.extract_open(events=events,event_pairs=event_pairs)
    
    # 添加关系
    increment_triples = defaultdict(list)
    # 关系覆盖 共指 ＞ 子事件 ＞ 其他
    coref_set = set()
    contain_set = set()
    for event_rel in event_rels:
        event_pair = (event_rel["start_id"],event_rel["end_id"])
        if event_rel["relation"] == "coreferent":
            coref_set.add(event_pair)
        if event_rel["relation"] == "contains":
            contain_set.add(event_pair)
            
    for event_rel in event_rels:
        event_pair = (event_rel["start_id"],event_rel["end_id"])
        if event_rel["relation"] != "coreferent" and event_rel["relation"] != "contains":
            if event_pair in coref_set or  event_pair in contain_set:
                continue
        elif event_rel["relation"] == "contains":
            if event_pair in coref_set:
                continue
        increment_triples[str(("event","event",event_rel["relation"]))].append(event_rel)
    
    triples_dict.update(increment_triples)
        
    # 保存结果
    json.dump({"nodes_dict":nodes_dict,"triples_dict":triples_dict},open(out_path,"w"),indent=4)
    json.dump(res_check,open(os.path.join(os.path.dirname(out_path), "event_rel_check.json"),"w"),indent=4)