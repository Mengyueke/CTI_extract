import os
import argparse

if __name__ == "__main__":
    
    parser = argparse.ArgumentParser(description="原始数据的过滤与预处理")
    parser.add_argument('--base_dir',default='./event_graph/data/document',help='预处理后的数据文件夹')
    parser.add_argument('--output_dir',default='./event_graph/data/graph_v2',help='模型抽取结果输出文件夹')
    parser.add_argument('--db_dir',default='./event_graph/data/graph_embed_db_v2',help='向量数据库文件夹')
    parser.add_argument("--alias_file", default='./event_graph/data/external_dict/external_dict.json')
    # 模型设置
    # parser.add_argument('--model_path',default='/data1/mengyueke/Qwen3-8B',help='事件抽取模型')
    parser.add_argument('--model_path',default='/data1/mengyueke/qwen2p5_14b',help='事件抽取模型')
    parser.add_argument('--embedding_model_path',default='/data1/mengyueke/bge-m3',help='嵌入模型')
    parser.add_argument('--gpus',default='0,1,2,3',help='使用GPU编号，数量需要为2^n')
    # 数据库设置
    parser.add_argument('--neo4j_url',default="bolt://localhost:7687")
    parser.add_argument('--user_name',default="neo4j")
    parser.add_argument('--pwd',default="mengyk19")
    
    args = parser.parse_args()
    
    # 设置GPU编号
    os.environ["CUDA_VISIBLE_DEVICES"] = args.gpus
    
    # 论元抽取
    # from graph_service.graph_construct import graph_construct
    # graph_construct(args.base_dir,args.output_dir,args.model_path)
    
    # 简单转为三元组
    # from event_refinement.graph2triple import simple_graph2triple,graph2triple
    # simple_graph2triple(args.output_dir,os.path.join(args.output_dir,"graph.json"))
    
    # 存储为向量库并进行实体聚合
    # from event_refinement.embedding.gen_embedding import graph2embedding
    # graph2embedding(
    #     graph_path=os.path.join(args.output_dir,"graph.json"),
    #     model_path=args.embedding_model_path,
    #     db_path=args.db_dir,
    #     batch_size=128
    #     )
    
    # 实体、事件聚类
    # from event_refinement.embedding.ents_cluster import run_ent_clustering
    # run_ent_clustering(
    #     graph_path=os.path.join(args.output_dir,"graph.json"),
    #     db_dir=args.db_dir,
    #     alias_file=args.alias_file,
    #     out_path=os.path.join(args.output_dir,"clusters.json")
    # )
    
    # 生成聚合图谱
    # from event_refinement.embedding.ents_merge import run_ents_merge
    # run_ents_merge(
    #     graph_path=os.path.join(args.output_dir,"graph.json"),
    #     clusters_path=os.path.join(args.output_dir,"clusters.json"),
    #     out_path=os.path.join(args.output_dir,"merge.json"))
    
    from event_refinement.event_rel.event_rel_extract import run_event_time_dealer,event_rel_recall, event_rel_filter
    
    # run_event_time_dealer(
    #     graph_path=os.path.join(args.output_dir,"merge.json"),
    #     out_path=os.path.join(args.output_dir,"norm_time.json")
    # )
    
    # event_rel_recall(
    #     graph_path=os.path.join(args.output_dir,"norm_time.json"),
    #     db_dir=args.db_dir,
    #     out_path=os.path.join(args.output_dir,"event_pair_candidates.json")
    # )
    
    event_rel_filter(
        graph_path=os.path.join(args.output_dir,"norm_time.json"),
        candidates_path=os.path.join(args.output_dir,"event_pair_candidates.json"),
        out_path=os.path.join(args.output_dir,"neo4j.json")
    )
    # 存储到数据库
    # from event_refinement.triple2neo4j import triple2neo4j
    # triple2neo4j(
    #     graph_path=os.path.join(args.output_dir,"neo4j.json"),
    #     neo4j_url=args.neo4j_url,
    #     user_name=args.user_name,
    #     pwd=args.pwd)

# nohup python /home/mengyueke/ZGCFrontEnd/event_graph/construct.py >> /home/mengyueke/ZGCFrontEnd/event_graph/construct1.log 2>&1 &
    
