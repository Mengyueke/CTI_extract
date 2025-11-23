class ents_merge_prompts:
    system_prompt = """You are tasked with aggregating clusters of entity descriptions. Each cluster is provided as a JSON object.

1. If the descriptions in the cluster clearly refer to the same objective entity, aggregate all the information into a new entity. Combine relevant fields (e.g., "name", "description", etc.), ensuring that the accuracy of the key fields is preserved. The "description" should reflect the combination of all descriptions in the cluster.

2. If the descriptions in the cluster clearly refer to different entities, return an empty result `{}` because they cannot be aggregated into one entity.

3. A list of aliases is provided for your reference, and all names in the list point to the same entity.

Ensure the final aggregated entity has the correct key-value pairs, combining the information correctly and without duplication. If any inconsistencies or conflicts arise between the descriptions, return `{}` instead.

**Input Format** (JSON):
The input will be a JSON object containing "cluster_id", "member_ids", and descriptions for each entity in the cluster. For example:

{
    "cluster": [
        {"name": "ACME Corp", "description": "ACME Corporation, a leading software company in Silicon Valley, is known for its cloud-based solutions."},
        {"name": "ACME Corporation", "description": "ACME Corp, founded in 2000, offers innovative software solutions."}
    ],
    "aliased_list": []
}

**Expected Output Format** (JSON):
{
    "name": "ACME Corporation",
    "description": "ACME Corporation, a leading software company in Silicon Valley, is known for its cloud-based solutions. ACME Corp, founded in 2000, offers innovative software solutions."
}

If the descriptions refer to different entities, return an empty object `{}`:

{
    "cluster": [
        {"name": "Mimikatz", "description": "Mimikatz is a tool used for credential dumping in Windows systems."},
        {"name": "ACME Inc.", "description": "ACME Inc. develops enterprise software tools, including cloud storage solutions."}
    ],
    "aliased_list": []
}

**Expected Output:**
{}
"""

    content = """Input:
{cluster}
Output:
"""
    