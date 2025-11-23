"""对比事件库和漏洞库的实体类型"""
from py2neo import Graph
import json


def show_labels_and_properties(graph, min_count=100):
    """
    先展示所有 label 的节点数量，
    再展示节点数量超过 min_count 的 label 及其属性。
    """
    try:
        # 测试连接
        graph.run("RETURN 1").data()
        print("✅ 成功连接 Neo4j！\n")
    except Exception as e:
        print(f"❌ 连接 Neo4j 失败: {e}")
        return

    # 获取所有节点的 label
    labels = graph.run("CALL db.labels()").data()
    labels = [l['label'] for l in labels]

    if not labels:
        print("图中没有节点 label。")
        return

    print(f"发现 {len(labels)} 个节点 label：\n")

    label_counts = []
    for label in labels:
        count_query = f"MATCH (n:`{label}`) RETURN count(n) AS cnt"
        count = graph.evaluate(count_query)
        label_counts.append((label, count))

    # --- 第一部分：展示所有 label 的节点数量 ---
    print("📊 所有节点类型及数量：")
    for label, count in label_counts:
        if count > min_count:
            print(f"  • {label:<25} {count:>6} 个节点")
    print("\n" + "=" * 70 + "\n")

    # --- 第二部分：展示节点数量超过 min_count 的 label ---
    print(f"🔍 节点数量超过 {min_count} 的 label 及其属性：\n")

    for label, count in label_counts:
        if count > min_count:
            prop_query = f"""
            MATCH (n:`{label}`)
            UNWIND keys(n) AS key
            RETURN DISTINCT key
            """
            props = graph.run(prop_query).data()
            prop_set = sorted(set(p['key'] for p in props))

            print(f"Label: {label} (节点数量: {count})")
            if prop_set:
                print(f"Properties: {prop_set}")
            else:
                print("Properties: 无")
            print("-" * 50)

# --- 用法 ---
if __name__ == "__main__":
    
    graph1 = Graph("bolt://localhost:7687", auth=("neo4j", "mengyk19"))
    graph2 = Graph("bolt://101.6.69.161:7688", auth=("neo4j", "neo4jneo4jgo"))
    show_labels_and_properties(graph1)
    show_labels_and_properties(graph2)

    label_mapping = {
    "event": [],
    "vulnerability": ["vuln"],
    "capability": ["skill", "resource", "technique"],
    "victim": ["asset"],
    "affected_product": ["cpe", "version", "asset"],
    "threat_actor": ["group", "author"],
    "time": [],
    "attack_pattern": ["attack_pattern", "attack_technique"],
    "mitigation": ["mitigation", "defend_technique"],
    "tool": ["malware"],
    "patch": ["patch"],
    "technique": ["technique", "analytic_technique", "defend_technique"],
    "discoverer": ["assigner", "author"],
    "releaser": ["vendor", "assigner"]
}