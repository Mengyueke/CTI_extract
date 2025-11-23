"""检查graph的基本信息"""
import os
import json

graph_path = "./event_graph/data/graph/graph.json"

data = json.load(open(graph_path))

# 统计空节点比例
node_cnt = 0
empty_cnt = 0
for role in data["nodes_dict"]:
    for node_id in data["nodes_dict"][role]:
        node_cnt += 1
        node = data["nodes_dict"][role][node_id]
        if not (node.get("name","") or node.get(role,"") or node.get("description","") or node.get("cve_id","")):
            empty_cnt += 1
print(f"空节点比例： {empty_cnt/node_cnt}")      
 
# 统计漏洞有编号和无编号比例
vuln_wi_id = []
vuln_wo_id = []
for vuln in data["nodes_dict"]["vulnerability"]:
    if "cve" in vuln.lower():
        vuln_wi_id.append(data["nodes_dict"]["vulnerability"][vuln])
    else:
        vuln_wo_id.append(data["nodes_dict"]["vulnerability"][vuln])

print(f"无编号漏洞比例:{len(vuln_wo_id)/(len(vuln_wo_id)+len(vuln_wi_id))}")


# time_list = [time_mention.get("time","") for time_mention in list(data["nodes_dict"]["time"].values())]
# print(time_list)

# 查看文档时间和抽取时间

event_time_ls = []

for et_triple in data["triples_dict"]["('event', 'time', 'time')"]:
    report_time = data["nodes_dict"]["event"].get(et_triple["start_id"],{})
    event_time = data["nodes_dict"]["time"].get(et_triple["end_id"],{})
    event_time_ls.append((report_time.get('date'),event_time.get("time")))
    
# print(event_time_ls)