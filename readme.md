# 事件图谱构建与展示

## 爬虫

爬虫方法路径./crawler

### 爬虫接口

路径./crawler/crawler_func.py

1. 保证./crawler/config.yaml预定义了如下配置：

```
  - name: "talos_blog"   # 保存文件夹名称
    homepage: "https://blog.talosintelligence.com"   # 主页（仅爬取该页面的子页面）
    subpage_strategy: "sitemap"   # 子页面获取方式
    start_url: ["https://blog.talosintelligence.com/sitemap-posts.xml"]  # sitemap
    target_lang: "en" # 目标语言
```

2. 直接import方法即可进行爬取
```
from crawler.crawler_func import *

crawler_for_talos_blog(base_dir,date_str)

"""
base_dir: 存储原始数据的目录，文件会保存在{base_dir}/{date_str}
date_str: 爬取数据的日期，格式为 'YYYY-MM-DD'，例如 '2025-09-22'
"""
```

### 数据保存

目前数据保存在./data/raw路径，调用raw2sqlite方法可以将数据转存为./data/sqlite/data.db

### 数据库后端

启动
```
python ./event_graph/db_app.py --port 5001 --base_dir {base_dir} --db_dir {db_dir}
```

API
```
{BASE_URL}/meta_data
{BASE_URL}/search
```





## 事件图谱展示

### 文档预处理+图谱构建

./graph_service 


## 资源
- tool-非法json修复[repair](https://github.com/mangiucugna/json_repair/)
- cti-openwall邮件列表[openwall](https://www.openwall.com/lists/oss-security/)
- cti-seclists邮件列表[seclists](https://seclists.org/#:~:text=Any%20hacker%20will%20tell%20you,the%20Site%20Search%20box%20above)  漏洞主要在这[fulllist](https://seclists.org/fulldisclosure/)
- cti-开源工具[cti-tool](https://github.com/BushidoUK/Open-source-tools-for-CTI) 漏洞主要在这[漏洞](https://github.com/BushidoUK/Open-source-tools-for-CTI/blob/master/Vulnerabilities.md)
    - 安全事件[incident-report](https://start.me/p/rxr5Nm/incident-reports)
- cti-中文cti的RSS列表[cn-rss](https://github.com/zhengjim/Chinese-Security-RSS)

- Malpedia的新闻整合库[malpedia](https://malpedia.caad.fkie.fraunhofer.de/library)
- IOCs查询网站，也许可以利用[AlienVault OTX](https://otx.alienvault.com/)