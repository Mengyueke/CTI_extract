import argparse
import os
import sqlite3
from py2neo import Graph
from urllib.parse import urlparse
import tldextract
from datetime import datetime
from dateutil.relativedelta import relativedelta
from collections import Counter
import json

from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False
CORS(app, resources={r"/*": {"origins": "*"}})

color_map = {
    "event":            { "background": "#fff5cc", "border": "#ffcc00" },   
    "attack_pattern":   { "background": "#fbe0e6", "border": "#e3364c" },   
    "vulnerability":    { "background": "#ccecff", "border": "#14a7ff" },  
    "affected_product": { "background": "#d4f6d4", "border": "#32b643" },   
    "mitigation":       { "background": "#e0f7fa", "border": "#00acc1" },   
    "victim":           { "background": "#e1f5e7", "border": "#1b8f46" },   
    "tool":             { "background": "#ffe0b2", "border": "#fb8c00" },   
    "time":             { "background": "#eeeeee", "border": "#9e9e9e" },  
    "capability":       { "background": "#f3d1f4", "border": "#c850c2" },   
    "threat_actor":     { "background": "#f7d6e0", "border": "#d81b60" },   
    "technique":        { "background": "#f0d1f2", "border": "#ab47bc" },   
    "patch":            { "background": "#d7e9ff", "border": "#5e92f3" },   
    "discoverer":       { "background": "#e8f5e9", "border": "#66bb6a" },   
    "releaser":         { "background": "#e3f2fd", "border": "#42a5f5" }   
    }

def query_database(query, params=()):
    """执行查询操作并返回结果"""
    conn = sqlite3.connect(app.config["DB_PATH"])
    cursor = conn.cursor()
    cursor.execute(query, params)
    results = cursor.fetchall()
    conn.close()
    return results

def datetime_processs(dates,record_nums=150):
    """排序返回月份记录"""
    def sorted_time(x):
        y, m = x[0].split('-')
        return datetime(int(y), int(m), 1)
    dates = dict(sorted(dates.items(), key=sorted_time, reverse=True))
    dates = dict(list(dates.items())[:record_nums])
    # dates = [(k,v) for k,v in dates.items()]
    return dates

def url_process(url):
    """
    提取URL中的主域名（不包含子域和后缀）
    """
    if not url:
        return ""
    host = urlparse(url).netloc
    ext = tldextract.extract(host)
    return ext.domain  # 只返回主域名部分

@app.route('/graph/graph_overview', methods=['GET'])
def graph_overview():
    """页面初始化，返回基本统计信息和初始化图谱节点"""
    graph = app.config["NEO4J"]
    
    # region--- 基础统计信息 ---
    # 实体信息
    label_query = "MATCH (n) RETURN labels(n) AS labels, count(n) AS count ORDER BY count DESC"
    labels = list(graph.run(label_query))
    ent_types = {rec["labels"][0]:rec["count"] for rec in labels if rec["labels"][0] != "event"}
    # endregion
        
    # region--- 事件类型统计信息 ---
    event_type_query = """
    MATCH (e:event)
    WITH e.event_type AS type, count(e) AS count
    RETURN type, count
    ORDER BY count DESC
    LIMIT 5
    """
    event_types = list(graph.run(event_type_query))
    event_types = {rec["type"]: rec["count"] for rec in event_types if rec["type"]}
    # endregion
    
    # region--- 事件时间统计（按月，全量） ---
    date_query = """
    MATCH (e:event)
    WHERE e.date IS NOT NULL
    RETURN e.date AS date
    """
    event_dates = Counter(["-".join([rec["date"].split("-")[0],rec["date"].split("-")[1].zfill(2)]) for rec in graph.run(date_query)])
    event_dates = datetime_processs(event_dates)
    # endregion
    
    # region--- 事件来源统计（提取 domain，全量） ---
    source_query = """
    MATCH (e:event)
    WHERE e.source IS NOT NULL
    RETURN e.source AS source
    """
    event_sources = Counter([url_process(rec["source"]) for rec in graph.run(source_query)])
    event_sources = {k:v for k,v in event_sources.items() if k}
    # endregion
    
    return jsonify({
        "ent_types":ent_types,
        "event_types":event_types,
        "event_dates":event_dates,
        "event_sources":event_sources
    })

@app.route("/graph/graph_init", methods=["GET"])
def graph_init():
    # region--- 随机选取图节点进行初始化 ---
    query = """
    MATCH (n:event)
    WITH n, rand() AS rand
    ORDER BY rand
    LIMIT 5
    MATCH (n)-[r]-(m)
    RETURN n, r, m
    """

    result = graph.run(query)
    
    nodes = {}
    links = []

    for record in result:
        n, m, r = record["n"], record["m"], record["r"]

        # ---- 节点处理 ----
        for node in [n, m]:
            if node.identity not in nodes:
                labels = list(node.labels)
                label = labels[0] if labels else "event"
                color = color_map.get(label.lower(), {"background": "#eeeeee", "border": "#999999"})
                nodes[node.identity] = {
                    **dict(node),
                    "id": node.identity,  
                    "ent_id": node.get("id",""),  
                    "label":label,                       
                    "name": node.get("name", node.get(label,label)),                
                    "desc": node.get("description", node.get(label,node.get("summary",""))),                 
                    "background_color": color["background"],        
                    "border_color": color["border"],                
                    "show": 1
                }

        # ---- 边处理 ----
        links.append({
            "source": n.identity,                  
            "target": m.identity,
            "name": type(r).__name__,   
            "directed": 1,
            "show": 1      
        })

    return jsonify({
        "node_list": list(nodes.values()),
        "link_list": links
    })

@app.route("/graph/graph_search",methods=["GET"])
def graph_search():
    """
    根据 keyword / start_date / end_date 搜索事件节点及其关联节点
    支持在多个属性字段中进行模糊匹配
    """
    keyword = request.args.get("keyword", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    # === 构造搜索条件 ===
    conditions = []
    params = {}

    # 支持多字段模糊搜索
    if keyword:
        search_fields = ["n.name", "n.description", "n.summary", "n.title", "n.type"]
        fuzzy_parts = [f"{field} CONTAINS $keyword" for field in search_fields]
        conditions.append("(" + " OR ".join(fuzzy_parts) + ")")
        params["keyword"] = keyword

    # 时间范围过滤（假设事件节点有 n.date 属性）
    if start_date:
        conditions.append("n.date >= $start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("n.date <= $end_date")
        params["end_date"] = end_date

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

    # === Cypher 查询 ===
    query = f"""
    MATCH (n:event)
    {where_clause}
    WITH n LIMIT 10
    MATCH (n)-[r]-(m)
    RETURN n, r, m
    """

    result = graph.run(query, params)
    nodes = {}
    links = []

    for record in result:
        n, m, r = record["n"], record["m"], record["r"]

        # ---- 节点处理 ----
        for node in [n, m]:
            if node.identity not in nodes:
                labels = list(node.labels)
                label = labels[0] if labels else "event"
                color = color_map.get(label.lower(), {"background": "#eeeeee", "border": "#999999"})
                nodes[node.identity] = {
                    **dict(node),
                    "id": node.identity,
                    "ent_id": node.get("id", ""),
                    "label": label,
                    "name": node.get("name", node.get(label, label)),
                    "desc": node.get("description", node.get("summary", "")),
                    "background_color": color["background"],
                    "border_color": color["border"],
                    "show": 1
                }

        # ---- 边处理 ----
        links.append({
            "source": n.identity,
            "target": m.identity,
            "name": type(r).__name__,
            "directed": 1,
            "show": 1
        })

    return jsonify({
        "node_list": list(nodes.values()),
        "link_list": links
    })
    
@app.route("/graph/graph_expand", methods=["GET"])
def graph_expand():
    """
    点击节点时扩展：根据 node_id 查询该节点的所有直接邻居及边
    """
    node_id = request.args.get("node_id", "").strip()
    if not node_id:
        return jsonify({"node_list": [], "link_list": []})

    # === Cypher 查询：获取指定节点及其直接连接的所有节点和关系 ===
    query = """
    MATCH (n)-[r]->(m)
    WHERE n.id = $id OR m.id = $id
    RETURN n, r, m
    """
    params = {"id": node_id}

    result = graph.run(query, params)
    nodes = {}
    links = []

    for record in result:
        n, m, r = record["n"], record["m"], record["r"]

        # ---- 节点处理 ----
        for node in [n, m]:
            if node.identity not in nodes:
                labels = list(node.labels)
                label = labels[0] if labels else "event"
                color = color_map.get(label.lower(), {"background": "#eeeeee", "border": "#999999"})
                nodes[node.identity] = {
                    **dict(node),
                    "id": node.identity,
                    "ent_id": node.get("id", ""),
                    "label": label,
                    "name": node.get("name", node.get(label, label)),
                    "desc": node.get("description", node.get("summary", "")),
                    "background_color": color["background"],
                    "border_color": color["border"],
                    "show": 1
                }

        # ---- 边处理 ----
        links.append({
            "source": n.identity,
            "target": m.identity,
            "name": type(r).__name__,
            "directed": 1,
            "show": 1
        })
    # print(list(nodes.values()))
    return jsonify({
        "node_list": list(nodes.values()),
        "link_list": links
    })

@app.route("/db_search", methods=["POST"])
def db_search():
    """
    前端点击事件节点后，根据 source 查询关系数据库，
    返回原始文档的 title、text、link 以及 text 中匹配到的 arguments（带高亮）。
    """
    data = request.get_json()
    source = data.get("source")
    arguments = data.get("arguments")

    # arguments 可能是字符串或 JSON 字符串
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except Exception:
            arguments = [arguments]

    if not source:
        return jsonify({"error": "Missing source"}), 400

    # === 查询数据库 ===
    conn = sqlite3.connect(app.config["DB_PATH"])
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT title, text, link FROM cyber_reports  WHERE link=?", (source,))
    row = cur.fetchone()
    conn.close()

    if not row:
        return jsonify({"error": "No record found"}), 404

    title, text, link = row["title"], row["text"], row["link"]

    # === 匹配正文中的 arguments ===
    matched_arguments = []
    text_highlighted = text

    # 为防止重复高亮或嵌套，按词长降序处理
    sorted_args = sorted(set(arguments), key=len, reverse=True)

    for arg in sorted_args:
        if arg and arg in text:
            matched_arguments.append(arg)
            # 使用 HTML 安全替换
            text_highlighted = text_highlighted.replace(arg, f"<mark>{arg}</mark>")

    # === 返回结果 ===
    return jsonify({
        "title": title,
        "link": link,
        "text": text_highlighted
    })

@app.route("/event_extract", methods=["GET"])
def event_extract():
    # 从 URL 参数中取出参数
    url = request.args.get("url")
    file_text = request.args.get("file_text")
    
    # 获取文本
    if not file_text and not url:
        return jsonify({"error": "Missing content"}), 400
    elif not url:
        data = app.config["GET_FILE"](file_text)
    else:
        data = app.config["GET_URL"](url)
    
    data = [data]
    
    # 获取抽取结果
    graph = app.config["MODEL"](data)
    
    doc_info = {
        "title": data[0].get("title",""),
        "text": "\n".join(data[0].get("text",[])),
        "link": data[0].get("source","")
    }
    return jsonify({
        "data": doc_info,
        "graph": graph
    })

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="事件图谱后端")

    # ---- 基本配置 ----
    parser.add_argument('--port', type=int, default=5002, help='Flask运行端口')
    parser.add_argument('--db_path', default='/home/mengyueke/ZGCFrontEnd/event_graph/data/sqlite/data.db', help='威胁情报数据库')

    # ---- 模型配置 ----
    parser.add_argument('--model_path', default='/data1/mengyueke/qwen2p5_14b', help='模型路径')
    parser.add_argument('--gpus', default='1', help='使用GPU编号')

    # ---- 数据库配置 ----
    parser.add_argument('--neo4j_url', default="bolt://localhost:7687", help='Neo4j连接地址')
    parser.add_argument('--user_name', default="neo4j", help='Neo4j用户名')
    parser.add_argument('--pwd', default="mengyk19", help='Neo4j密码')

    args = parser.parse_args()

    # 设置 GPU 环境变量
    os.environ["CUDA_VISIBLE_DEVICES"] = args.gpus
    print(f"[INFO] Using GPU(s): {args.gpus}")

    # 导入推理服务模块
    from inference_service import InferenceService,get_data_from_url,get_data_from_file 

    # 加载推理模型
    infer_model = None
    print(f"[INFO] Loading model from {args.model_path} ...")
    infer_model = InferenceService(model_path=args.model_path)
    print("[INFO] Model loaded successfully.")

    # 建立Neo4j连接
    graph = Graph(args.neo4j_url, auth=(args.user_name, args.pwd))
    
    # 保存配置到 app.config
    app.config.update({
        "MODEL": infer_model,
        "MODEL_PATH": args.model_path,
        "DB_PATH": args.db_path,
        "NEO4J":graph,
        "GET_URL": get_data_from_url,
        "GET_FILE": get_data_from_file
    })

    # 启动 Flask 服务
    print(f"[INFO] Server starting at port {args.port} ...")
    app.run(host='0.0.0.0', port=args.port, debug=False)


# python ./event_graph/ekg_app.py --port 5002
# /data1/mengyueke/neo4j-community-3.4.9/bin/neo4j start
# /data1/mengyueke/neo4j-community-3.4.9/bin/neo4j stop

# curl http://127.0.0.1:5002/graph/graph_overview
# curl http://127.0.0.1:5002/graph/graph_init
# curl http://127.0.0.1:5002/event_extract?url=https://research.checkpoint.com/2019/15th-july-threat-intelligence-bulletin/

# nohup python ./event_graph/ekg_app.py --port 5002 > ./event_graph/ekg_app.log 2>&1 &