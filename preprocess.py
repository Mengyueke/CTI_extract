import os
import argparse

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="原始数据的过滤与预处理")
    parser.add_argument('--base_dir',default='/home/mengyueke/ZGCFrontEnd/event_graph/data/raw',help='原始数据文件夹')
    parser.add_argument('--output_dir',default='/home/mengyueke/ZGCFrontEnd/event_graph/data/document',help='输出文件夹')
    parser.add_argument('--gpus',default='2,3',help='使用GPU编号，数量需要为2^n')
    args = parser.parse_args()
    
    # 设置GPU编号
    os.environ["CUDA_VISIBLE_DEVICES"] = args.gpus
    
    # 数据预处理
    from graph_service.preprocess import data_preprocess
    
    data_preprocess(args.base_dir,args.output_dir)
    
# nohup python /home/mengyueke/ZGCFrontEnd/event_graph/preprocess.py >> /home/mengyueke/ZGCFrontEnd/event_graph/preprocess.log 2>&1 &

