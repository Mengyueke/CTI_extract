import os
import json
from transformers import AutoTokenizer
import torch
import gc,ray
from vllm import LLM, SamplingParams
from ioc_finder import find_iocs

class IOCDealer():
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
                json_dict = json.loads(json_str)
                json_res.append(json_dict)
            except Exception as e:
                print(e)
                json_res.append({})
        return json_res

    def deal_ioc(self,):
        
def add_event_iocs(graph_dir):
    """
    为抽取的事件添加ioc
    """
    return

if __name__ == "__main__":
    