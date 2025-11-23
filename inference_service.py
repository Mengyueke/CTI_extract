"""推理后端，用于支持前端输入推理"""
import os
os.system("export VLLM_LOGGING_LEVEL=ERROR")
import json
from transformers import AutoTokenizer
import torch
from vllm import LLM, SamplingParams
from graph_service.construct_prompts import sys_prompts,content_template,event_roles
from graph_service.preprocess_prompts import preprocess_prompts
from crawler.local_trafilatura.trafilatura import extract,fetch_url
from nltk import sent_tokenize
import re

# for bug
import torch._dynamo
torch._dynamo.config.suppress_errors = True


class InferenceService():
    """事件论元抽取"""
    def __init__(self,model_path='/data1/mengyueke/Qwen3-8B') -> None:
        self.llm = None
        self.llm = LLM(
            model_path,
            max_model_len=32768,
            tensor_parallel_size=torch.cuda.device_count(),
            gpu_memory_utilization=0.9,
            )
        self.sampling_params = SamplingParams(temperature=0, top_p=0.95 ,max_tokens=10000)
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        return 
    
    def __get_response(self,messages):
        prompts = [
            self.tokenizer.apply_chat_template(
                message,
                tokenize=False,
                add_generation_prompt=True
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

    def __text_select(self,content):
        
        """截取报告第一段文本作为输入"""
        if not isinstance(content,list):
            content = content.split('\n')
        content_iter = iter(content)
        sample_content = next(content_iter)
        # a = tokenizer.tokenize(sample_content)
        while len(self.tokenizer.tokenize(sample_content)) < 200 and content_iter:
            try:
                sample_content += " " + next(content_iter)
            except StopIteration:
                break
        
        if len(self.tokenizer.tokenize(sample_content)) > 500:
            sample_content = " ".join(sample_content.split()[:300])
        return sample_content
    
    def __preprocess(self,data):
        # 生成prompt
        contents = [
            preprocess_prompts.content_template.format(title=line["title"],text=self.__text_select(line['text'])) for line in data
        ]
        messages = [
            [{"role":"system","content":preprocess_prompts.system_prompt},{"role":"user","content":content}] for content in contents
        ]
        
        # 获取回复
        response = self.__get_response(messages)[0]
        
        # 根据回复筛选相关情报
        response = re.sub(r"<think>[\s\S]*?</think>","",response.lower())
        if "yes" in response:
            return True 
        return False
    
    def __get_ab(self,data):
        """摘要提取模块"""
        # 生成摘要提取prompts
        contents = [
            content_template.ab_content.format(title=line["title"],text="\n".join(line["text"])) for line in data
        ]
        
        messages = [
            [{"role":"system","content":sys_prompts.ab_sys_prompt1},{"role":"user","content":content}] for content in contents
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
    
    def __get_event_roles(self,event_sum_list,info_list):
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

    def __call__(self,data:list):
        if not self.__preprocess(data):
            return []
        # 获取事件摘要以及论元
        event_sum_list,info_list = self.__get_ab(data)
        event_roles_list = self.__get_event_roles(event_sum_list,info_list)
        
        # 返回结果
        graph = []
        
        for event_sum,event_role,doc_info in zip(event_sum_list,event_roles_list,info_list):
            event_item = {
                "event_type": event_role.get("event_type", ""),
                "event_name": event_role.get("event_name", ""),
                "summary": event_sum.get("abstract", ""),
                "arguments": event_role.get("arguments", {})
            }
            
            graph.append(event_item)
        return graph
    

def get_data_from_url(url):
    data = json.loads(extract(fetch_url(url),with_metadata=True,output_format="json"))
    data["text"] = data.get("text","").split('\n')
    return data

def get_data_from_file(file_text):
    return {
        "title": "",
        "text":file_text.split('\n')
    }
    
    

