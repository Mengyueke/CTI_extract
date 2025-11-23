
"""文本预处理，同时过滤与攻击事件以及漏洞事件无关的情报"""
import os
# os.environ['CUDA_VISIBLE_DEVICES'] = "2,3" 
os.system("export VLLM_LOGGING_LEVEL=ERROR")
from transformers import AutoTokenizer
import torch
import gc,ray
from vllm import LLM,SamplingParams
import argparse
import json,jsonlines
import re

# prompts 
from .preprocess_prompts import preprocess_prompts
# for bug
import torch._dynamo
torch._dynamo.config.suppress_errors = True

class TextProcessor():
    def __call__(self,data):
        return data

class LLMFilter():
    """情报过滤"""
    def __init__(self,model_path='/data1/mengyueke/Qwen3-8B') -> None:
        self.llm = None
        self.llm = LLM(
            model_path,
            max_model_len=32768,
            tensor_parallel_size=torch.cuda.device_count(),
            gpu_memory_utilization=0.8,
            )
        self.sampling_params = SamplingParams(temperature=0, 
                                              top_p=0.95,
                                              max_tokens=10000,
                                              repetition_penalty=1.1)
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
            ) for message in messages
        ]
        
        outputs = self.llm.generate(prompts,self.sampling_params)
        responses = [output.outputs[0].text for output in outputs]
        return responses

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

    def __call__(self,data):
        event_data,irrelevant_data = [], []
        
        # 生成prompt
        contents = [
            preprocess_prompts.content_template.format(title=line["title"],text=self.__text_select(line['text'])) for line in data
        ]
        messages = [
            [{"role":"system","content":preprocess_prompts.system_prompt},{"role":"user","content":content}] for content in contents
        ]
        
        # 获取回复
        responses = self.__get_response(messages)
        
        # 根据回复筛选相关情报
        for line, response in zip(data,responses):
            line["filter_response"] = response
            response = re.sub(r"<think>[\s\S]*?</think>","",response.lower())
            if "yes" in response:
                event_data.append(line)
            else:
                irrelevant_data.append(line)
        return event_data,irrelevant_data

def data_preprocess(base_dir,output_dir):
    """
    数据预处理函数
    base_dir： 原始数据保存文件夹 
        内部结构应为{base_dir}/{website}/{date_str}/data.json(l)
    output_dir: 输出文件夹
    
    输出：
    对于原始数据的每一个date_str下的记录进行是否与威胁情报相关的二分类
    保存为{output_dir}/{website}/{date_str}/data.json
            以及{output_dir}/{website}/{date_str}/irr_data.json
    """
    os.makedirs(output_dir,exist_ok=True)
    # 读取文件夹/加载文本预处理和过滤方法
    websites = os.listdir(base_dir)
    
    llm_filter = LLMFilter()
    text_processor = TextProcessor()
    
    for website in websites:
        # 跳过非文件夹
        print(f"Process {website}")
        if not os.path.isdir(website_dir := os.path.join(base_dir,website)):
            continue
        
        os.makedirs(out_website_dir := os.path.join(output_dir,website),exist_ok=True)
        
        # 读取目标的所有时间的文件夹
        processed_record = [record for record in os.listdir(out_website_dir)]
  
        # 读取源文件中所有未处理的文件夹
        crawl_record = [os.path.join(website_dir,record) for record in os.listdir(website_dir) if record not in processed_record]
        crawl_record = [record_dir for record_dir in crawl_record if os.path.isdir(record_dir)]
          
        # 处理每个日期的数据文件
        for record_dir in crawl_record:
            data = []
            for data_file in os.listdir(record_dir):
                with jsonlines.open(os.path.join(record_dir,data_file)) as f:
                    for item in f:
                        data.append(item)
            data = text_processor(data)
            event_data,irrelevant_data = llm_filter(data)
            
            out_record_dir = os.path.join(out_website_dir,os.path.basename(record_dir))
            
            # 保存结果
            os.makedirs(out_record_dir,exist_ok=True)
            json.dump(event_data,open(os.path.join(out_record_dir,"data.json"),"w"),indent=4)
            json.dump(irrelevant_data,open(os.path.join(out_record_dir,"irr_data.json"),"w"),indent=4)
    # torch.cuda.empty_cache()

    

    

       
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="原始数据的过滤与预处理")
    parser.add_argument('--base_dir',default='/home/mengyueke/ZGCFrontEnd/event_graph/data/raw',help='原始数据文件夹')
    parser.add_argument('--output_dir',default='/home/mengyueke/ZGCFrontEnd/event_graph/data/document',help='输出文件夹')
    args = parser.parse_args()
    
    data_preprocess(args.base_dir,args.output_dir)
    
            



