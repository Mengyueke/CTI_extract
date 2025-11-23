import os
from flask import Flask, request, jsonify
import sqlite3
import argparse
from datetime import datetime
from collections import defaultdict
from flask_cors import CORS



app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

def query_database(query, params=()):
    """执行查询操作并返回结果"""
    conn = sqlite3.connect(app.config["DB_PATH"])
    cursor = conn.cursor()
    cursor.execute(query, params)
    results = cursor.fetchall()
    conn.close()
    return results

@app.route('/search', methods=['GET'])
def search():
    """根据前端的查询条件返回相应数据"""
    query_params = request.args
    title = query_params.get('title', None)
    content = query_params.get('content', None)
    date_start = query_params.get('date_start', None)
    date_end = query_params.get('date_end', None)
    data_source = query_params.get('data_source', None)
    # print(title,content,date_start,date_end,data_source)

    # 构建查询语句和参数
    sql_query = "SELECT id, data_source, title, author, date, text, link, hostname FROM cyber_reports WHERE 1=1"
    query_values = []

    # 处理title查询
    if title:
        sql_query += " AND title LIKE ?"
        query_values.append(f"%{title}%")

    # 处理content查询
    if content:
        sql_query += " AND (title LIKE ? OR text LIKE ?)"
        query_values.append(f"%{content}%")
        query_values.append(f"%{content}%")

    # 处理日期范围查询
    if date_start:
        sql_query += " AND date >= ?"
        query_values.append(date_start)
    if date_end:
        sql_query += " AND date <= ?"
        query_values.append(date_end)

    # 处理data_source查询
    if data_source:
        sql_query += " AND data_source = ?"
        query_values.append(data_source)

    # 执行查询
    results = query_database(sql_query, query_values)

    # 格式化查询结果
    data = defaultdict(list)
    for result in results:
        data[result[1]].append({
            'title': result[2],
            'author': result[3],
            'date': result[4],
            'text': result[5],
            'link': result[6],
        })
    
    # 统计各数据源结果数量并返回
    for k in data:
        data[k].sort(
            key=lambda x: datetime.strptime(x['date'], '%Y-%m-%d'),
            reverse=True
        )
    search_res = {k:{"report_count":len(data[k]),'files':data[k]} for k in data}

    return jsonify(search_res)

@app.route('/meta_data', methods=['GET'])
def get_meta():
    """返回每个数据源的统计信息及文件列表，文件列表包含详细信息"""
    # 获取所有数据源
    sql_query = "SELECT DISTINCT data_source FROM cyber_reports"
    data_sources = query_database(sql_query)

    meta_data = {}

    for data_source in data_sources:
        data_source_name = data_source[0]
        
        # 获取每个数据源的报告数量
        count_query = "SELECT COUNT(*) FROM cyber_reports WHERE data_source = ?"
        count = query_database(count_query, (data_source_name,))[0][0]
        
        # 获取每个数据源的文件列表，包括每个文件的详细信息（title, author, date, text, link）
        files_query = """
            SELECT title, author, date, text, link 
            FROM cyber_reports 
            WHERE data_source = ?
        """
        files = query_database(files_query, (data_source_name,))
        
        file_list = []
        for file in files:
            file_info = {
                'title': file[0],
                'author': file[1],
                'date': file[2],
                'text': file[3],
                'link': file[4]
            }
            file_list.append(file_info)

        # 按时间排序
        file_list.sort(
            key=lambda x: datetime.strptime(x['date'], '%Y-%m-%d'),
            reverse=True
        )
        
        # 将统计信息和文件列表加入 meta_data
        meta_data[data_source_name] = {
            'report_count': count,
            'files': file_list
        }

    return jsonify(meta_data)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="威胁情报库后端")
    parser.add_argument('--port',type= int,default=5001)
    parser.add_argument('--base_dir',default='/home/mengyueke/ZGCFrontEnd/event_graph/data/raw',help='数据保存文件夹')
    parser.add_argument('--db_dir',default='/home/mengyueke/ZGCFrontEnd/event_graph/data/sqlite',help='数据库文件夹')
    args = parser.parse_args()

    # 更新app config
    app.config.update({
        "DB_PATH": os.path.join(args.db_dir,"data.db")
    })
    # 启动后端
    app.run(host='0.0.0.0', port=args.port, debug=True)
    
# python ./event_graph/db_app.py --port 5001
