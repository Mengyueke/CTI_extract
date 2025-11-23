"""实体聚类生成"""
import os, json, math, argparse, re
from collections import defaultdict, Counter
from itertools import combinations
from tqdm import tqdm
import numpy as np

import chromadb

# ------- 可按需调整：字段定义-------
# 现在仅用于筛选要处理的 role（集合），不再承载字段名列表
FIELDS = set([
    # "event",
    # "vulnerability",
    # "affected_product",
    "victim",
    "threat_actor",
    # "capability",
    # "mitigation",
    "tool",
    # "patch",
    # "technique",
    # "attack_pattern",
    "discoverer",
    "releaser"
])
# -------------------------------------------------------------

# ------- 全局主键配置（不同 role 可不同）-------
# 若某个 role 未出现在 PK_MAP 中，则该 role 仅按向量相似度聚类
PK_MAP: dict[str, list[str]] = {
    "event": ["name"],
    "vulnerability": ["id"],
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
    "releaser": ["name"],
}
# -------------------------------------------------------------

# ------- 全局阈值配置（支持每个 role 单独阈值）-------
# 未指定的 role 使用 DEFAULT_THRESHOLD
DEFAULT_THRESHOLD: float = 0.9
THRESHOLDS: dict[str, float] = {
    # 示例（按需启用/修改）
    # "event": 0.90,
    # "vulnerability": 0.88,
    # "tool": 0.87,
}
# -------------------------------------------------------------

def normalize_text(s: str) -> str:
    if s is None:
        return ""
    # 去除多余空白、统一小写
    s = re.sub(r"\s+", " ", str(s)).strip().lower()
    return s

def build_pk(ent: dict, pk_fields: list[str]) -> str:
    parts = []
    for f in pk_fields:
        v = ent.get(f)
        if v:
            parts.append(normalize_text(v))
    return " | ".join(parts)

def load_graph_nodes(graph_path: str) -> dict:
    with open(graph_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["nodes_dict"]

def load_collection_all(client, name: str, batch: int = 5000):
    col = client.get_or_create_collection(name=name, embedding_function=None)
    # 读取所有 ids + embeddings
    all_ids, all_embs = [], []
    offset = 0
    while True:
        chunk = col.get(
            include=["embeddings"],  # 这里只取 embeddings
            limit=batch,
            offset=offset
        )
        ids = chunk.get("ids", [])
        embs = chunk.get("embeddings", [])
        if not ids:
            break
        all_ids.extend(ids)
        all_embs.extend(embs)
        offset += len(ids)
    if len(all_embs) == 0:
        return [], np.zeros((0, 1), dtype=np.float32)
    embs = np.array(all_embs, dtype=np.float32)
    # 保险起见再做一次 L2 归一化
    norms = np.linalg.norm(embs, axis=1, keepdims=True) + 1e-12
    embs = embs / norms
    return all_ids, embs

def pairwise_cosine_from_unit(E: np.ndarray) -> np.ndarray:
    # E 已 L2 归一化，cosine = E @ E^T
    S = E @ E.T
    return np.clip(S, -1.0, 1.0)

def apply_pk_override(S: np.ndarray, ids: list[str], id2pk: dict):
    n = len(ids)
    for i in range(n):
        pki = id2pk.get(ids[i], "")
        for j in range(i+1, n):
            pkj = id2pk.get(ids[j], "")
            if not pki or not pkj:
                continue
            # 互相包含（任一方向包含即可触发）
            if pki and pkj and (pki in pkj or pkj in pki):
                S[i, j] = 1.0
                S[j, i] = 1.0
    np.fill_diagonal(S, 1.0)
    return S

# -------------------- 新增：重名字典（alias）支持 --------------------

def load_alias_dict(path: str) -> dict:
    """
    读取外部重名字典：
    结构示例：
    {
        "victim": [
            ["ACME", "ACME Corp", "ACME Corporation"],
            ["Foo Inc", "Foo Incorporated"]
        ],
        "tool": [
            ["Mimikatz", "mimi-katz"]
        ]
    }
    """
    if not path:
        return {}
    if not os.path.exists(path):
        print(f"[Alias] 文件不存在：{path}，忽略。")
        return {}
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    # 统一归一化到小写+空白折叠（与 normalize_text 一致）
    norm = {}
    for role, groups in raw.items():
        norm_groups = []
        for g in groups:
            if isinstance(g, str):
                g = [g]  # 兼容单字符串
            norm_groups.append([normalize_text(s) for s in g if s is not None and str(s).strip() != ""])
        norm[role] = norm_groups
    return norm

def build_alias_index_for_role(alias_dict: dict, role: str) -> tuple[dict[str, int], list[list[str]]]:
    """
    为特定 role 构建：
      1) alias_to_gid: alias（归一化） -> 组 id
      2) groups: 别名组列表（每组是字符串列表，已归一化）
    """
    alias_to_gid = {}
    groups = alias_dict.get(role, []) or []
    for gid, g in enumerate(groups):
        for a in g:
            key = normalize_text(a)
            if key:
                alias_to_gid[key] = gid
    return alias_to_gid, groups

def get_ent_alias_key(ent: dict, role: str) -> str:
    """
    获取用于 alias 匹配的键：
    - 优先 'name'
    - 其次：若无 name，则尝试若干常见字段（attack_pattern/capability/mitigation/vendor/id/description）
    - 都没有则返回空
    """
    cand_order = ("name", "attack_pattern", "capability", "mitigation", "vendor", "id", "description")
    val = None
    for k in cand_order:
        v = ent.get(k)
        if isinstance(v, str) and v.strip():
            val = v
            break
    return normalize_text(val) if val else ""

def build_id2alias_gid(ids: list[str], ents: dict, role: str, alias_to_gid: dict[str, int]) -> dict[str, int]:
    """
    为当前 role 的每个样本 id 计算其别名组 id（若无匹配则不入表）。
    """
    id2gid = {}
    if not alias_to_gid:
        return id2gid
    for _id in ids:
        ent = ents.get(_id, {})
        k = get_ent_alias_key(ent, role)
        gid = alias_to_gid.get(k)
        if gid is not None:
            id2gid[_id] = gid
    return id2gid

def apply_alias_override(S: np.ndarray, ids: list[str], id2gid: dict[str, int]) -> np.ndarray:
    """
    若两个样本属于同一别名组，则把两者相似度置为 1。
    为了效率，先按组聚集，再组内两两置 1（避免 O(n^2) 全表扫描）。
    """
    if not id2gid:
        return S
    # 组 -> 索引列表
    grp = defaultdict(list)
    idx_of = {id_: i for i, id_ in enumerate(ids)}
    for id_, gid in id2gid.items():
        if id_ in idx_of:
            grp[gid].append(idx_of[id_])

    for _, idxs in grp.items():
        m = len(idxs)
        if m <= 1:
            continue
        for i in range(m):
            ii = idxs[i]
            for j in range(i + 1, m):
                jj = idxs[j]
                S[ii, jj] = 1.0
                S[jj, ii] = 1.0
    np.fill_diagonal(S, 1.0)
    return S

# ----------------------------------------------------------------------

def complete_linkage_with_scipy(S: np.ndarray, threshold: float):
    """
    使用 scipy 的层次聚类（完全链接），保证簇直径<=1-threshold，
    等价于任意两两相似度>=threshold。
    """
    try:
        from scipy.spatial.distance import squareform
        from scipy.cluster.hierarchy import linkage, fcluster
    except Exception:
        return None  # 触发外部 fallback

    # 将相似度转为距离
    D = 1.0 - S
    # 数值稳定 & 置零对角
    np.fill_diagonal(D, 0.0)
    # linkage 需要 condense 向量
    condensed = squareform(D, checks=False)
    Z = linkage(condensed, method="complete")  # 完全链接
    # 距离阈值 = 1 - sim_threshold
    max_d = 1.0 - threshold
    labels = fcluster(Z, t=max_d, criterion="distance")
    return labels  # 1..k

def greedy_pack_strict(S: np.ndarray, threshold: float):
    """
    无 scipy 时的严格贪心：顺序遍历，把样本放入首个满足
    “与簇内所有成员相似度>=阈值”的簇，否则新建簇。
    该方法保证每簇两两>=阈值，但结果依赖遍历顺序（可按度数排序缓解）。
    """
    n = S.shape[0]
    # 先按总体“高相似度边数量”排序，尽量让高连接度的点优先安置
    degrees = (S >= threshold).sum(axis=1)
    order = np.argsort(-degrees)

    clusters = []  # list[list[int]]
    labels = np.zeros(n, dtype=int)
    cid = 0
    for idx in order:
        placed = False
        for c_i, members in enumerate(clusters, start=1):
            # 与该簇所有成员相似度都>=阈值才可放入
            if all(S[idx, m] >= threshold for m in members):
                members.append(idx)
                labels[idx] = c_i
                placed = True
                break
        if not placed:
            cid += 1
            clusters.append([idx])
            labels[idx] = cid
    return labels

def cluster_one_role(role: str,
                     ids: list[str],
                     embs: np.ndarray,
                     ents: dict,
                     primary_key_fields: list[str],
                     threshold: float,
                     alias_to_gid_for_role: dict[str, int] | None = None,
                     alias_groups_for_role: list[list[str]] | None = None):
    if len(ids) == 0:
        return {}

    # 构建 id -> pk
    id2pk = {}
    for ent_id, ent in ents.items():
        if ent_id in ids:
            id2pk[ent_id] = build_pk(ent, primary_key_fields)

    # 计算相似度矩阵并应用主键覆盖/别名覆盖
    S = pairwise_cosine_from_unit(embs)
    S = apply_pk_override(S, ids, id2pk)

    # 准备别名匹配映射
    id2gid = {}
    if alias_to_gid_for_role:
        id2gid = build_id2alias_gid(ids, ents, role, alias_to_gid_for_role)
        S = apply_alias_override(S, ids, id2gid)

    # 先试 scipy 完全链接
    labels = complete_linkage_with_scipy(S, threshold)
    if labels is None:
        print("Scipy Failed. Use Greedy pack instead.")
        labels = greedy_pack_strict(S, threshold)

    # 组织输出
    clusters = defaultdict(list)
    for i, lab in enumerate(labels):
        clusters[int(lab)].append(i)

    result = []
    for lab, member_idx in clusters.items():
        # 防守式检查：任意两两 >= 阈值
        for a, b in combinations(member_idx, 2):
            assert S[a, b] + 1e-6 >= threshold, \
                f"Internal check failed: role={role}, pair=({a},{b}) sim={S[a,b]} < {threshold}"

        # 组装成员输出
        members_full = []
        for i in member_idx:
            node_id = ids[i]
            node_obj = ents.get(node_id, {})
            members_full.append({"id": node_id, "node": node_obj})

        # 构建 aliases_list：收集本簇内命中的别名组（若有）
        aliases_list = []
        if alias_groups_for_role and id2gid:
            used_gids = []
            for i in member_idx:
                node_id = ids[i]
                gid = id2gid.get(node_id)
                if gid is not None:
                    used_gids.append(gid)
            # 去重并按 gid 升序稳定输出
            used_gids = sorted(set(used_gids))
            for gid in used_gids:
                if 0 <= gid < len(alias_groups_for_role):
                    # 放入该组全体别名（已归一化）
                    aliases_list.append(alias_groups_for_role[gid])

        result.append({
            "cluster_id": lab,
            "size": len(member_idx),
            "member_ids": members_full,   # [{id, node}, ...]
            "aliases_list": aliases_list if aliases_list else [],  # 若无命中，返回 []
        })

    # 可按簇大小降序
    result.sort(key=lambda x: (-x["size"], x["cluster_id"]))
    return {
        "role": role,
        "threshold_used": threshold,
        "num_clusters": len(result),
        "clusters": result
    }

def resolve_threshold(role: str) -> float:
    """返回该 role 使用的聚类阈值。"""
    t = THRESHOLDS.get(role, DEFAULT_THRESHOLD)
    # 守护：钳制到[0,1]
    t = float(max(0.0, min(1.0, t)))
    return t

def run_ent_clustering(
    graph_path: str,
    db_dir: str,
    alias_file: str,
    out_path:str
):
    """
    可供外部调用的入口函数。
    返回 (all_output, out_path)
    """
    nodes_dict = load_graph_nodes(graph_path)
    alias_dict = load_alias_dict(alias_file) if alias_file else {}

    client = chromadb.PersistentClient(path=db_dir)

    all_output = {
        "default_threshold": DEFAULT_THRESHOLD,
        "role_thresholds": THRESHOLDS,  # 原样记录配置
        "roles": []
    }

    for role, ents in nodes_dict.items():
        print(f"== Role: {role} ==")
        if role not in FIELDS:
            print(f"  - 跳过：不在字段定义表中")
            continue

        ids, embs = load_collection_all(client, role)
        if len(ids) == 0:
            print("  - 无向量，跳过")
            continue

        pk_fields = PK_MAP.get(role, [])
        if not pk_fields:
            print(f"  - 警告：该 role 未指定主键字段，将仅按向量相似度聚类")

        role_threshold = resolve_threshold(role)
        print(f"  - 使用阈值：{role_threshold}")

        # 对齐 ents：Chroma 的 ids 必须在原 nodes 里
        ents_subset = {k: v for k, v in ents.items() if k in set(ids)}

        # 为当前 role 构建 alias 索引与组列表
        alias_index, alias_groups = build_alias_index_for_role(alias_dict, role)
        if alias_index:
            print(f"  - 载入别名组：{len(set(alias_index.values()))} 组，别名条目：{len(alias_index)}")
        else:
            print("  - 无别名数据，跳过别名覆盖")

        # 执行聚类
        role_out = cluster_one_role(
            role, ids, embs, ents_subset, pk_fields, role_threshold,
            alias_to_gid_for_role=alias_index,
            alias_groups_for_role=alias_groups
        )
        all_output["roles"].append(role_out)

    out_path = out_path
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_output, f, ensure_ascii=False, indent=4)
    print(f"[OK] 写出聚类结果：{out_path}")

    return all_output, out_path

