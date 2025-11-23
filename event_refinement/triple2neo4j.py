"""将三元组存储到neo4j中"""
import os
import json
from py2neo import Graph, Node, Relationship,Subgraph
from tqdm import tqdm

from .graph2triple import simple_graph2triple



def safe_dump(item):
    if isinstance(item,str):
        return item
    return json.dumps(item)

def triple2neo4j(graph_path:str,neo4j_url:str="http://localhost:7474",user_name:str="neo4j",pwd:str="mengyk19"):

    neo4j = Graph(
    neo4j_url,  
    auth=(user_name, pwd)  # 用户名和密码
    )
    neo4j.delete_all()
    
    graph_nodes = {}
    graph_rels = []
    
    graph = json.load(open(graph_path))
    # 生成节点
    for node_type in tqdm(graph["nodes_dict"]):
        for node_id,node in graph["nodes_dict"][node_type].items():
            node = {k:safe_dump(v) for k,v in node.items()}
            graph_nodes[node_id] = Node(node_type,**node)
    
    for rel_type in tqdm(graph["triples_dict"]):
        for rel in graph["triples_dict"][rel_type]:
            start_node = graph_nodes[rel["start_id"]]
            relation = rel["relation"]
            end_node = graph_nodes[rel["end_id"]]
            
            args = {k:safe_dump(v) for k,v in rel.items() if k not in ["start_id","relation","end_id","start_type","end_type"]}
            graph_rels.append(Relationship(start_node,relation,end_node,**args))
    
    
    # 上传内容
    # subgraph = Subgraph(list(graph_nodes.values()), graph_rels)
    # tx = neo4j.begin() 
    # tx.create(subgraph)
    # neo4j.commit(tx)
    
    
    # for rel in graph_rels:
    #     if rel.start_node == rel.end_node:
    #         print("⚠️ 自指关系：", rel)
    

    upload_in_batches(neo4j=neo4j, 
                      node_list=list(graph_nodes.values()), 
                      rel_list=graph_rels, 
                      node_batch_size=5000, 
                      rel_batch_size=10000
                      )
    
    print(f"Triples to Neo4j Done. {len(graph_nodes)} Node and {len(graph_rels)} Relations")

    
def upload_in_batches(neo4j: Graph, node_list=None, rel_list=None, 
                      node_batch_size=5000, rel_batch_size=10000):
    """
    分批上传节点和关系到 Neo4j，避免大事务导致内存或连接中断问题。
    
    参数：
        neo4j : Graph
            已连接的 py2neo Graph 对象
        node_list : list
            Node 对象列表
        rel_list : list
            Relationship 对象列表
        node_batch_size : int
            每批上传节点数量
        rel_batch_size : int
            每批上传关系数量
    """
    
    # 先上传节点
    if node_list:
        total_nodes = len(node_list)
        print(f"🚀 开始上传 {total_nodes} 个节点，分批大小 {node_batch_size}")
        
        for i in tqdm(range(0, total_nodes, node_batch_size), desc="Uploading Nodes"):
            batch_nodes = node_list[i : i + node_batch_size]
            subgraph = Subgraph(batch_nodes)
            
            tx = neo4j.begin()
            tx.create(subgraph)
            neo4j.commit(tx)
    
    # 再上传关系
    if rel_list:
        total_rels = len(rel_list)
        print(f"🔗 开始上传 {total_rels} 条关系，分批大小 {rel_batch_size}")
        
        for i in tqdm(range(0, total_rels, rel_batch_size), desc="Uploading Relationships"):
            batch_rels = rel_list[i : i + rel_batch_size]
            subgraph = Subgraph((), batch_rels)
            
            tx = neo4j.begin()
            tx.create(subgraph)
            neo4j.commit(tx)
    
    
    

    


