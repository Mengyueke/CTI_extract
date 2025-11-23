import os
import json
import chromadb
import numpy as np
import torch
from transformers import AutoModel,AutoTokenizer
from dataclasses import dataclass
import numpy as np
from tqdm import tqdm
import shutil

# fields = {
#     "event": ["name","event_type","summary"],
#     "vulnerability": ["name", "cve_id", "description"],
#     "affected_product": ["vendor", "name", "version", "description"],
#     "victim": ["name", "description"],
#     "threat_actor": ["name", "description"],
#     "capability": ["capability", "description"],
#     "mitigation": ["mitigation", "description"],
#     "tool": ["name", "description"],
#     "patch": ["name", "description"],
#     "technique": ["name", "description"],
#     "attack_pattern": ["attack_pattern", "description"],
#     "discoverer": ["name", "description"],
#     "releaser": ["name", "description"]
# }
# 没有description的版本
fields = {
    "event": ["name","event_type","summary"],
    "vulnerability": ["name", "cve_id"],
    "affected_product": ["name", "version"],
    "victim": ["name"],
    "threat_actor": ["name"],
    "capability": ["capability"],
    "mitigation": ["mitigation"],
    "tool": ["name"],
    "patch": ["name"],
    "technique": ["name"],
    "attack_pattern": ["attack_pattern"],
    "discoverer": ["name"],
    "releaser": ["name"]
}

class TextEmbedding:
    def __init__(self,model_path) -> None:
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        self.model = AutoModel.from_pretrained(model_path).to("cuda")
        self.model.eval()
        
    def gen_embedding(self,texts):
        """
        输入文本，获取embedding
        """
        encoded_input = self.tokenizer(texts, padding=True, truncation=True, return_tensors='pt').to('cuda')

        with torch.no_grad():
            model_output = self.model(**encoded_input)
            sentence_embeddings = model_output[0][:, 0]

        sentence_embeddings = torch.nn.functional.normalize(sentence_embeddings, p=2, dim=1).detach().cpu()
        
        del encoded_input, model_output
        torch.cuda.empty_cache()
        return sentence_embeddings

def graph2embedding(graph_path, model_path, db_path, batch_size: int = 512):
    """
    将 {graph_dir} 的事件论元转为嵌入并保存到向量数据库（Chroma）
    - 每个 role 建立一个同名 collection
    - embeddings: 由指定模型生成的向量

    Args:
        graph_dir (str): 包含 graph.json 的目录
        model_path (str): HuggingFace 模型路径或名称
        batch_size (int): 生成与写入向量的批大小
    """

    if os.path.exists(db_path):
        shutil.rmtree(db_path)
    os.makedirs(db_path, exist_ok=True)
    client = chromadb.PersistentClient(path=db_path)

    with open(graph_path, "r", encoding="utf-8") as f:
        nodes_dict = json.load(f)["nodes_dict"]

    embedding_model = TextEmbedding(model_path=model_path)

    for role, ents in nodes_dict.items():
        print(f"Processing {role}")
        if role not in fields:
            continue

        # 取得/创建 collection）
        collection = client.get_or_create_collection(
            name=role,
            embedding_function=None,
            metadata={"hnsw:space": "cosine"}
        )

        # 构建 texts / ids
        texts, ids = [], []
        
        for ent_id, ent in list(ents.items()):
            text_parts = []
            for attr in fields[role]:
                val = ent.get(attr)
                if val:
                    text_parts.append(str(val))
           
            if not text_parts:
                continue

            text = "\n".join(text_parts)
            texts.append(text)
            ids.append(ent_id) 


        # 批量生成向量并写入
        for i in tqdm(range(0, len(texts), batch_size)):
            batch_texts = texts[i:i + batch_size]
            batch_ids = ids[i:i + batch_size]

            embeddings = embedding_model.gen_embedding(batch_texts)
            
            embeddings = embeddings.numpy().astype("float32").tolist()

            collection.add(
                ids=batch_ids,
                embeddings=embeddings
            )

    return True
