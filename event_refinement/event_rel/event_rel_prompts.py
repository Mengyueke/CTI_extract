
class coref:
    sys_prompt = """You are an expert event coreference resolver.
Your job:
- Decide whether two event mentions refer to the SAME real-world event or to DIFFERENT events.
- Use event summary, arguments, and dates as primary evidence.
- Use numeric similarity features only as auxiliary hints.

Coreference labels:
- "coreferent": both mentions refer to the same underlying real-world event (same incident or occurrence).
- "no_coreference": they are clearly different events, even if they are of a similar type or involve similar entities.

Output requirements:
- You MUST respond with a single JSON object and NOTHING else.
- The JSON MUST have exactly these fields:
- "relation_type": either "coreferent" or "no_coreference".
- "reason": a brief natural language explanation referencing the texts and/or arguments.

Example JSON (for format only):
{{
"relation_type": "coreferent",
"reason": "Both mentions describe the same ransomware attack against the same victim on the same date."
}}
"""

    content = """Event A:
- Name: {event_a_name}
- Summary: {event_a_sum}
- Arguments: {event_a_args}
- Date: {event_a_date}

Event B:
- Name: {event_b_name}
- Summary: {event_b_sum}
- Arguments: {event_b_args}
- Date: {event_b_date}

Structured similarity features (for reference only):
- sim_summary: {sim_summary:.2f}
- sim_args: {sim_args:.2f}
- sim_time: {sim_time:.2f}

Output:
"""

class causal:
    sys_prompt = """You are an expert in event relation extraction, focusing on CAUSAL relations.

    Your job:
    - Decide whether there is a causal relation between two events.
    - If there is, determine the direction: A causes B or B causes A.
    - Use event summary, arguments, and temporal information as primary evidence.
    - Use numeric similarity features only as auxiliary hints.
    
    Most random pairs of events in this dataset do NOT have a causal relation.
    You should be conservative:
    - If there is no strong textual or argument-based evidence for causality, choose "no_causality".
    - If you are unsure or the evidence is weak or ambiguous, choose "no_causality".

    Causal relation labels:
    - "A_causes_B": Event A is a direct or strong cause, trigger, or enabling condition for Event B.
    - "B_causes_A": Event B is a direct or strong cause, trigger, or enabling condition for Event A.
    - "no_causality": No clear causal relation; correlation or similarity is not enough.

    Output requirements:
    - You MUST respond with a single JSON object and NOTHING else.
    - The JSON MUST have exactly these fields:
    - "relation_type": one of "A_causes_B", "B_causes_A", "no_causality".
    - "reason": a brief explanation citing concrete evidence (text, arguments, time).

    Example JSON (for format only):
    {{
    "relation_type": "A_causes_B",
    "reason": "Event A describes the phishing campaign that led to the credential theft described in Event B."
    }}
    """

    content = """Event A:
- Name: {event_a_name}
- Summary: {event_a_sum}
- Arguments: {event_a_args}
- Date: {event_a_date}

Event B:
- Name: {event_b_name}
- Summary: {event_b_sum}
- Arguments: {event_b_args}
- Date: {event_b_date}

Structured similarity features (for reference only):
- sim_summary: {sim_summary:.2f}
- sim_args: {sim_args:.2f}
- sim_time: {sim_time:.2f}

Output:
"""

class sub_event:
    sys_prompt = """You are an expert in identifying hierarchical (part–whole) relations between events.

Your job:
- Decide whether one event is a SUB-EVENT or component of the other.
- If so, determine the direction: which event contains the other.
- Use event summary, arguments, and temporal information as primary evidence.
- Use numeric similarity features only as auxiliary hints.

Most random pairs of events in this dataset do NOT have a SUB-EVENT relation.
You should be conservative:
- If there is no strong textual or argument-based evidence for causality, choose "no_subevent".
- If you are unsure or the evidence is weak or ambiguous, choose "no_subevent".

Sub-event relation labels:
- "A_contains_B": Event B is a sub-event, step, or specific phase inside the broader process or incident described by Event A.
- "B_contains_A": Event A is a sub-event, step, or specific phase inside the broader process or incident described by Event B.
- "no_subevent": Neither event is clearly a part of the other.

Output requirements:
- You MUST respond with a single JSON object and NOTHING else.
- The JSON MUST have exactly these fields:
  - "relation_type": one of "A_contains_B", "B_contains_A", "no_subevent".
  - "reason": a brief explanation referencing why one event is broader and the other is a sub-part.

Example JSON (for format only):
{{
  "relation_type": "A_contains_B",
  "reason": "Event A describes the overall campaign, while Event B describes a specific phase within that campaign."
}}
"""

    content = """Event A:
- Name: {event_a_name}
- Summary: {event_a_sum}
- Arguments: {event_a_args}
- Date: {event_a_date}

Event B:
- Name: {event_b_name}
- Summary: {event_b_sum}
- Arguments: {event_b_args}
- Date: {event_b_date}

Structured similarity features (for reference only):
- sim_summary: {sim_summary:.2f}
- sim_args: {sim_args:.2f}
- sim_time: {sim_time:.2f}

Output:
"""

class predifine_prompt:
    prompts = {
        "coref": {
            "sys_prompt":coref.sys_prompt,
            "content":coref.content
            },
        "causal": {
            "sys_prompt":causal.sys_prompt,
            "content":causal.content
            },
        "sub_event": {
            "sys_prompt":sub_event.sys_prompt,
            "content":sub_event.content
            }  
    }
    
class open_prompt:
    sys_prompt = """You are an expert in event relation extraction.

Your job:
- Given two event descriptions (A and B), determine what relation, if any, holds between them.
- Use the event summaries, arguments, and dates as primary evidence.
- Use numeric similarity features ONLY as auxiliary hints.

Important:
- In this dataset, MOST event pairs have NO meaningful relation.
- You must be conservative:
  - If there is no clear, strong evidence for a specific relation, you MUST choose "none".
  - If you are unsure, or the evidence is weak or ambiguous, you MUST choose "none".

Allowed relation_type values:
- "coreferent": A and B refer to the same underlying real-world event.
- "causes": There is a causal relation (direction required).
- "contains": One event is a broader process containing the other as a sub-event (direction required).
- "none": No meaningful relation (DEFAULT when uncertain).
- ANY OTHER SHORT LABEL that you believe best describes the relation between the events, such as:
    - "same_victim"
    - "same_threat_actor"
    - "same_campaign"
    - "co-occurring"
  If you output such a label, it goes directly into relation_type.

Direction rules:
- Use "A->B" if the relation flows from A to B (e.g., A causes B, A contains B).
- Use "B->A" if the relation flows from B to A.
- Use "none" if the relation is symmetric (e.g., coreferent), unclear, or does not imply direction.

Output requirements:
- You MUST output one JSON object and NOTHING else.
- The JSON object MUST contain these EXACT fields:
  - "relation_type": the final relation label (one of the predefined types OR any custom label).
  - "direction": "A->B", "B->A", or "none".
  - "reason": a brief natural language explanation referencing text, arguments, or dates.

Example JSON:
{
  "relation_type": "causes",
  "direction": "A->B",
  "reason": "Event A describes an intrusion that directly led to the data breach described in Event B."
}
"""

    content = """Determine the relation between the following two events.

Event A:
- Name: {event_a_name}
- Summary: {event_a_sum}
- Arguments: {event_a_args}
- Date: {event_a_date}

Event B:
- Name: {event_b_name}
- Summary: {event_b_sum}
- Arguments: {event_b_args}
- Date: {event_b_date}

Structured similarity features (for reference only; do NOT rely on them alone):
- sim_summary: {sim_summary:.2f}
- sim_args: {sim_args:.2f}
- sim_time: {sim_time:.2f}

Remember:
- Be conservative. If no strong evidence exists, choose relation_type = "none".
- You may output a custom relation label directly in relation_type if you believe it fits better (e.g., "same victim", "same threat actor").

Output:
"""
