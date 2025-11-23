import requests
import json


def update_malpedia_dict():
    base = "https://malpedia.caad.fkie.fraunhofer.de/api/get"

    # 获取恶意软件家族数据
    families = requests.get(f"{base}/families").json()
    # 获取攻击组织数据
    actors = requests.get(f"{base}/actors").json()
    
    json.dump({"malware":families,"actor":actors},open("./event_graph/external_dict/malpedia/data.json","w"),indent=2)


if __name__ == "__main__":
    update_malpedia_dict()