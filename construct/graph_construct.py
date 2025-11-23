"""论元抽取"""
import os
os.system("export VLLM_LOGGING_LEVEL=ERROR")
import json
from transformers import AutoTokenizer
import torch
import gc,ray
from vllm import LLM, SamplingParams
from .prompts import sys_prompts,content_template,event_roles
from nltk import sent_tokenize
import re

# for bug
import torch._dynamo
torch._dynamo.config.suppress_errors = True


class LLMGraphConstructor():
    """事件论元抽取"""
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
        prompts = [
            self.tokenizer.apply_chat_template(
                message,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False
            ) for message in messages
        ]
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
                json_str = text[start_index:end_index + 1]
                json_dict = json.loads(json_str)
                json_res.append(json_dict)
            except Exception as e:
                print(e)
                json_res.append({})
        return json_res

    def __get_ab(self,data):
        """摘要提取模块"""
        # 生成摘要提取prompts
        contents = [
            content_template.ab_content.format(title=line["title"],text="\n".join(line["text"])) for line in data
        ]
        
        messages = [
            [{"role":"system","content":sys_prompts.ab_sys_prompt},{"role":"user","content":content}] for content in contents
        ]
        
        # 生成回复
        res = self.__get_response(messages)
        json_res = self.__load_res(res)
        
        # 生成evnet_list和info_list
        event_sum_list = []
        info_list = []
        
        for event_dict,doc_info in zip(json_res,data):
            doc_info = {k:v for k,v in doc_info.items() if k in ["title","text","date","source"]}
            events = event_dict.get("events",[])
            for event in events:
                event_sum_list.append(event)
                info_list.append(doc_info)
        return event_sum_list,info_list
    
    def get_event_roles(self,event_sum_list,info_list):
        """论元提取模块"""
        # 生成论元提取prompt
        contents = [
            content_template.eae_content.format(title=doc_info['title'],
                                                text=doc_info['text'],
                                                summary=event.get("abstract",""),
                                                event_name=event.get('event_name',""),event_type=event.get('event_type',""),argument_roles=event_roles.event_roles.get(event.get('event_type',""),{})
                                                ) for event,doc_info in zip(event_sum_list,info_list)
        ]
        # print(contents[0])
        messages = [
            [{"role":"system","content":sys_prompts.eae_sys_prompt},{"role":"user","content":content}] for content in contents
        ]
        
        # 生成回复
        res = self.__get_response(messages)
        json_res = self.__load_res(res)
        
        event_roles_list = json_res
        return event_roles_list

    def __call__(self,data):
        # 获取事件摘要以及论元
        event_sum_list,info_list = self.__get_ab(data)
        event_roles_list = self.get_event_roles(event_sum_list,info_list)
        
        # 返回结果
        graph = []
        
        for event_sum,event_role,doc_info in zip(event_sum_list,event_roles_list,info_list):
            event_item = {
                "title": doc_info.get("title", ""),
                "text": doc_info.get("text", ""),
                "date": doc_info.get("date", ""),
                "source":doc_info.get("source", ""),
                "event_type": event_role.get("event_type", ""),
                "event_name": event_role.get("event_name", ""),
                "summary": event_sum.get("abstract", ""),
                "arguments": event_role.get("arguments", {})
            }
            
            graph.append(event_item)
        return graph
    
def text_split(text,chunk_size=500,overlap=5):
    """将文本按照指定大小分块"""
    if isinstance(text,str):
        text = sent_tokenize(text)
    chunks = []
    current_chunk = []
    current_length = 0
    overlap_sentence = []
    
    for sentence in text:
        # 如果有重叠句子，先加入当前块
        if overlap_sentence:
            current_chunk.extend(overlap_sentence)
            current_length += len("\n".join(current_chunk).split()) 
            overlap_sentence = []
        
        # 检查加入新句子是否会超出长度
        if current_length + len(sentence.split()) <= chunk_size:
            current_chunk.append(sentence)
            current_length += len(sentence.split())
        else:
            if current_chunk:
                chunks.append('\n'.join(current_chunk))
                # 设置重叠句子为当前块的最后一个句子
                overlap_sentence = current_chunk[-overlap:] if len(current_chunk) > overlap else None
                # 重置当前块，从当前句子开始
                current_chunk = []
                current_length = 0
                overlap_sentence.append(sentence)
            else:
                chunks.append(sentence)
                current_chunk = []
                current_length = 0
    
    # 添加最后一个块
    if current_chunk:
        chunks.append('\n'.join(current_chunk))
    
    return chunks

graph_constructor = None

def graph_construct(base_dir:str,output_dir:str,model_path:str="/data1/mengyueke/Qwen3-8B"):
    """
    base_dir: 文件保存在{base_dir}/{website}/{date_str}/data.json
    output_dir: 输出保存在{out_dir}/{website}/{date_str}/raw_graph.json
    """
    # 如果没有模型则先加载
    global graph_constructor
    if not graph_constructor:
        graph_constructor = LLMGraphConstructor(model_path=model_path)
    
    # 读取所有数据源文件
    os.makedirs(output_dir,exist_ok=True)
    websites = sorted(os.listdir(base_dir))
    
    for website in websites:
        # 跳过非文件夹
        print(f"Process {website}")
        if not os.path.isdir(website_dir := os.path.join(base_dir,website)):
            continue
        
        os.makedirs(out_website_dir := os.path.join(output_dir,website),exist_ok=True)
        
        # 读取目标的所有时间的文件夹
        processed_record = [record for record in os.listdir(out_website_dir)]
  
        # 读取源文件中所有未处理的文件夹
        doc_record = [os.path.join(website_dir,record) for record in os.listdir(website_dir) if record not in processed_record]
        doc_record = [record_dir for record_dir in doc_record if os.path.isdir(record_dir)]
        
        # 处理每一个日期的文件
        for record_dir in doc_record:
            # 检查当前日期是否有数据
            if not os.path.exists(data_path := os.path.join(record_dir,'data.json')):
                continue
            data = json.load(open(data_path))
            
            if not data:
                continue
            
            # 进行论元抽取
            graph = graph_constructor(data)
            
            # 保存图谱
            out_record_dir = os.path.join(out_website_dir,os.path.basename(record_dir))
            
            # 保存结果
            os.makedirs(out_record_dir,exist_ok=True)
            json.dump(graph,open(os.path.join(out_record_dir,"graph.json"),"w"),indent=4)
            
    return 
